"""Stock-in documents, suppliers and inventory posting APIs."""

from collections import defaultdict
from hashlib import sha256
import json
import threading
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from math import isfinite

from flask import Blueprint, current_app, jsonify, request

from utils.access_scope import accessible_scope_ids, can_access_scope
from utils.db import get_db
from utils.document_numbers import configured_document_number
from utils.db_helper import read_products
from utils.inventory_document_workflow import record_event, workflow_events
from utils.store_visibility import active_store_sql, active_stores_only, store_is_visible, store_visibility_sql
from utils.purchase_pricing import purchase_line_amounts
from utils.notifications import create_audit_notifications, complete_audit_notifications
from utils.auth import admin_permission_granted, get_current_user, require_admin_permission, require_login, current_identity, require_any_admin_permission, require_any_permission
from utils.sales_stock import REVERSAL_SOURCE, ensure_stock_removable
from utils.system_settings import allow_negative_stock, attribute_stock_merged, stock_variant_id
from utils.supplier_ledger import (
    FinanceError, balance, business_date, check_scope, check_version, idempotent_result,
    post_inbound_payables, reverse_inbound_payables, save_operation, source_summary,
)
from utils.permission_catalog import (
    ADMIN_AUDIT_NOTIFICATION_PERMISSIONS, ADMIN_PURCHASE_ORDER_PERMISSIONS, ADMIN_ROUTE_BRANCH_PERMISSIONS,
)


stock_inbounds_bp = Blueprint(
    'stock_inbounds',
    __name__,
    url_prefix='/api',
)

_write_lock = threading.Lock()
_MONEY_QUANT = Decimal('0.01')
_STOCK_TOLERANCE = Decimal('0.0000001')
_INBOUND_ENTRY_PERMISSION = ADMIN_ROUTE_BRANCH_PERMISSIONS['inventory']['stock_in']


class NegativeStockConfirmation(FinanceError):
    def __init__(self, shortages, confirmation):
        super().__init__('冲销后原批次会出现负库存，请核对并填写冲销原因', 409)
        self.shortages = shortages
        self.confirmation = confirmation

_SUPPLIER_READ_PERMISSIONS = (
    'admin.route.purchase.suppliers', 'admin.route.purchase.orders',
    'admin.route.purchase.inbound', 'admin.route.purchase.returns',
    'admin.route.purchase.invoices', 'admin.route.inventory.stock_in',
    'admin.route.finance.payables', 'admin.route.finance.supplier_payments',
    'admin.route.finance.supplier_refunds', 'admin.route.finance.supplier_reconciliations',
)
_INBOUND_READ_PERMISSIONS = (
    'admin.route.inventory.stock_in', 'admin.route.purchase.inbound',
    'admin.route.purchase.orders', 'admin.route.purchase.returns',
    'admin.route.purchase.invoices', 'admin.route.finance.payables',
    'admin.route.finance.supplier_payments', 'admin.route.finance.supplier_reconciliations',
)
_STOCK_READ_PERMISSIONS = (
    'admin.route.inventory.products', 'admin.route.inventory.materials',
    'admin.route.inventory.material_outbounds', 'admin.route.inventory.stock_in',
    'admin.route.inventory.stock_out', 'admin.route.inventory.stocktakes',
    'admin.route.inventory.transfers', 'admin.route.sales.orders',
    'admin.route.sales.returns', 'admin.route.purchase.orders',
    'admin.route.purchase.inbound', 'admin.route.purchase.returns',
    'touch.material.read', 'touch.material.create', 'touch.order.read',
)


def _stored_variant_id(value):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _number(value, default=Decimal('0')):
    if value is None or value == '':
        return default
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError('数值格式不正确')
    if not number.is_finite():
        raise ValueError('数值必须是有限数字')
    return number


def _optional_int(value, field):
    if value is None or value == '':
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{field}必须是整数')


def _required_int(value, field):
    parsed = _optional_int(value, field)
    if parsed is None:
        raise ValueError(f'请选择{field}')
    return parsed


def _type(value):
    text = str(value or '').strip().lower()
    if text in ('finished', 'finished-product', 'product', 'goods'):
        return 'finished-product'
    if text in ('raw', 'raw-material', 'material', 'materials'):
        return 'raw-material'
    raise ValueError('入库类型无效')


def _status(value):
    text = str(value or 'draft').strip().lower()
    if text not in ('draft', 'reviewed', 'posted', 'cancelled'):
        raise ValueError('单据状态无效')
    return text


def _is_audited(status):
    """已审核单据才允许生成库存流水。posted 保留用于兼容旧数据。"""
    return str(status or '').strip().lower() in ('reviewed', 'posted')


def is_independent_purchase(row):
    return (
        not row['purchase_order_id']
        and row['document_source'] == 'other'
        and row['settlement_type'] == 'pending_supplier'
    )


def _check_purchase_execution_permission(values):
    if (values['purchase_order_id'] or is_independent_purchase(values)) and not admin_permission_granted(
        ADMIN_ROUTE_BRANCH_PERMISSIONS['purchase']['inbound']
    ):
        raise FinanceError('请由有采购执行权限的仓库人员登记收货', 403)


def _clean_text(value, max_length=None):
    text = '' if value is None else str(value).strip()
    return text[:max_length] if max_length else text


def _has_outbound_source(row):
    return 'source_material_outbound_id' in row.keys() and row['source_material_outbound_id'] is not None


def _inbound_warehouse_ids(conn, row, items=None):
    if items is None:
        items = conn.execute('SELECT warehouse_id FROM stock_inbound_items WHERE inbound_id = ?', (row['id'],))
    header = row['warehouse_id']
    warehouse_ids = {item['warehouse_id'] or header for item in items} or {header}
    if _has_outbound_source(row):
        if header is not None:
            warehouse_ids.add(header)
        elif row['status'] in ('draft', 'cancelled'):
            # A freshly generated document has not been assigned to any warehouse yet.
            warehouse_ids.discard(None)
    return warehouse_ids


def _check_inbound_scope(conn, row, items=None):
    if _has_outbound_source(row) and not admin_permission_granted(_INBOUND_ENTRY_PERMISSION):
        raise FinanceError('无权访问「库存 → 产成品入库」', 403)
    check_scope(row['store_id'], _inbound_warehouse_ids(conn, row, items))


def _require_reviewed_outbound(conn, row, *, for_post=False):
    if not _has_outbound_source(row):
        return
    outbound = conn.execute(
        '''SELECT status, store_id, finished_linked, finished_inbound_id, delete_requested_at
           FROM material_outbounds WHERE id = ?''',
        (row['source_material_outbound_id'],),
    ).fetchone()
    if (not outbound or not _is_audited(outbound['status']) or not outbound['finished_linked']
            or outbound['store_id'] != row['store_id'] or outbound['finished_inbound_id'] != row['id']):
        raise FinanceError('来源原材料出库单未审核或未选择关联成品入库，不能处理此单据', 409)
    if for_post and outbound['delete_requested_at']:
        raise FinanceError('来源原材料出库单正在删除审批中，暂不能审核入库', 409)


def _check_production_version(data, row):
    if data.get('version') is None:
        raise FinanceError('缺少单据版本，请刷新后重试', 409)
    check_version(data, row)


def _production_reason(value):
    if value is None:
        return ''
    if not isinstance(value, str):
        raise ValueError('原因必须是文本')
    return _clean_text(value, 500)


def _is_confirmed_zero_inbound(row, items):
    return bool(
        _has_outbound_source(row) and _is_audited(row['status']) and row['zero_reason']
        and items and all(item['product_id'] and item['received_qty'] == 0 for item in items)
    )


def _finish_inbound_change(conn, row, response):
    if _has_outbound_source(row):
        # Refresh the linked outbound on open touch screens only after the write is visible.
        from routes.material_outbounds import broadcast_material_outbound_event

        conn.commit()
        broadcast_material_outbound_event('finished-inbound-changed', outbound_id=row['source_material_outbound_id'])
    return jsonify(response)


def _active_warehouse_in_store(conn, warehouse_id, store_id):
    return bool(conn.execute(
        "SELECT 1 FROM warehouses WHERE id = ? AND store_id = ? AND COALESCE(status, 'active') = 'active'",
        (warehouse_id, store_id),
    ).fetchone())


def _supplier_response(row, conn):
    if not row:
        return None
    supplier = dict(row)
    supplier['supplierCode'] = supplier.pop('supplier_code', '') or ''
    supplier['supplierName'] = supplier.pop('supplier_name', '') or ''
    supplier['storeId'] = supplier.pop('store_id', None)
    supplier['contactPerson'] = supplier.pop('contact_person', '') or ''
    supplier['taxNumber'] = supplier.pop('tax_number', '') or ''
    supplier['bankName'] = supplier.pop('bank_name', '') or ''
    supplier['bankAccount'] = supplier.pop('bank_account', '') or ''
    supplier.pop('payable', None)
    supplier.update(balance(conn, row['id']))
    supplier['payable'] = supplier['payableBalance']
    supplier['createdAt'] = supplier.pop('created_at', '') or ''
    supplier['updatedAt'] = supplier.pop('updated_at', '') or ''
    return supplier


def _supplier_payload(data, existing=None):
    existing = existing or {}
    name = _clean_text(data.get('name', data.get('supplierName', existing.get('supplier_name', existing.get('supplierName', '')))), 120)
    if not name:
        raise ValueError('供应商名称不能为空')
    code = _clean_text(data.get('code', data.get('supplierCode', existing.get('supplier_code', existing.get('supplierCode', '')))), 60)
    return {
        'supplier_code': code,
        'supplier_name': name,
        'store_id': _optional_int(data.get('storeId', existing.get('store_id', existing.get('storeId'))), '门店ID'),
        'contact_person': _clean_text(data.get('contactPerson', existing.get('contact_person', existing.get('contactPerson', ''))), 80),
        'phone': _clean_text(data.get('phone', existing.get('phone', '')), 40),
        'address': _clean_text(data.get('address', existing.get('address', '')), 240),
        'tax_number': _clean_text(data.get('taxNumber', existing.get('tax_number', existing.get('taxNumber', ''))), 80),
        'bank_name': _clean_text(data.get('bankName', existing.get('bank_name', existing.get('bankName', ''))), 120),
        'bank_account': _clean_text(data.get('bankAccount', existing.get('bank_account', existing.get('bankAccount', ''))), 120),
        'remark': _clean_text(data.get('remark', existing.get('remark', '')), 500),
        'status': _clean_text(data.get('status', existing.get('status', 'active')), 20) or 'active',
    }


@stock_inbounds_bp.route('/suppliers', methods=['GET'])
@require_any_admin_permission(*_SUPPLIER_READ_PERMISSIONS)
def list_suppliers():
    store_id = request.args.get('storeId', type=int)
    status = _clean_text(request.args.get('status'))
    with get_db() as conn:
        sql = 'SELECT * FROM suppliers WHERE 1 = 1' + store_visibility_sql('store_id')
        params = []
        allowed_stores = accessible_scope_ids(get_current_user(), 'store')
        if allowed_stores is not None:
            if allowed_stores:
                sql += ' AND (store_id IS NULL OR store_id IN (' + ','.join('?' for _ in allowed_stores) + '))'
                params.extend(sorted(allowed_stores))
            else:
                sql += ' AND store_id IS NULL'
        if store_id is not None:
            sql += ' AND (store_id = ? OR store_id IS NULL)'
            params.append(store_id)
        if status:
            sql += ' AND status = ?'
            params.append(status)
        sql += ' ORDER BY supplier_name COLLATE NOCASE, id'
        rows = conn.execute(sql, params).fetchall()
        return jsonify([_supplier_response(row, conn) for row in rows])


@stock_inbounds_bp.route('/suppliers', methods=['POST'])
@require_admin_permission('admin.purchase.supplier.create')
def create_supplier():
    data = request.get_json(silent=True) or {}
    try:
        values = _supplier_payload(data)
        if values['store_id'] is not None:
            check_scope(values['store_id'])
        now = _now()
        with get_db() as conn:
            if values['supplier_code']:
                duplicate = conn.execute(
                    'SELECT 1 FROM suppliers WHERE supplier_code = ?',
                    (values['supplier_code'],),
                ).fetchone()
                if duplicate:
                    return jsonify({'success': False, 'message': '供应商编号已存在'}), 409
            cursor = conn.execute(
                '''
                INSERT INTO suppliers (
                    supplier_code, supplier_name, store_id, contact_person,
                    phone, address, tax_number, bank_name, bank_account,
                    remark, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    values['supplier_code'], values['supplier_name'], values['store_id'],
                    values['contact_person'], values['phone'], values['address'],
                    values['tax_number'], values['bank_name'], values['bank_account'],
                    values['remark'], values['status'], now, now,
                ),
            )
            row = conn.execute('SELECT * FROM suppliers WHERE id = ?', (cursor.lastrowid,)).fetchone()
            return jsonify({'success': True, 'supplier': _supplier_response(row, conn)}), 201
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400


@stock_inbounds_bp.route('/suppliers/<int:supplier_id>', methods=['PUT'])
@require_admin_permission('admin.purchase.supplier.edit')
def update_supplier(supplier_id):
    data = request.get_json(silent=True) or {}
    try:
        with get_db() as conn:
            existing_row = conn.execute('SELECT * FROM suppliers WHERE id = ?', (supplier_id,)).fetchone()
            if not existing_row:
                return jsonify({'success': False, 'message': '供应商不存在'}), 404
            if existing_row['store_id'] is not None:
                check_scope(existing_row['store_id'])
            values = _supplier_payload(data, dict(existing_row))
            if values['store_id'] is not None:
                check_scope(values['store_id'])
            if values['supplier_code']:
                duplicate = conn.execute(
                    'SELECT 1 FROM suppliers WHERE supplier_code = ? AND id <> ?',
                    (values['supplier_code'], supplier_id),
                ).fetchone()
                if duplicate:
                    return jsonify({'success': False, 'message': '供应商编号已存在'}), 409
            conn.execute(
                '''
                UPDATE suppliers SET supplier_code = ?, supplier_name = ?, store_id = ?,
                    contact_person = ?, phone = ?, address = ?, tax_number = ?,
                    bank_name = ?, bank_account = ?, remark = ?, status = ?, updated_at = ?
                WHERE id = ?
                ''',
                (
                    values['supplier_code'], values['supplier_name'], values['store_id'],
                    values['contact_person'], values['phone'], values['address'],
                    values['tax_number'], values['bank_name'], values['bank_account'],
                    values['remark'], values['status'], _now(), supplier_id,
                ),
            )
            row = conn.execute('SELECT * FROM suppliers WHERE id = ?', (supplier_id,)).fetchone()
            return jsonify({'success': True, 'supplier': _supplier_response(row, conn)})
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400


@stock_inbounds_bp.route('/suppliers/<int:supplier_id>', methods=['DELETE'])
@require_admin_permission('admin.purchase.supplier.delete')
def delete_supplier(supplier_id):
    with get_db() as conn:
        supplier = conn.execute('SELECT store_id FROM suppliers WHERE id = ?', (supplier_id,)).fetchone()
        if not supplier:
            return jsonify({'success': False, 'message': '供应商不存在'}), 404
        if supplier['store_id'] is not None and not can_access_scope(get_current_user(), 'store', supplier['store_id']):
            return jsonify({'success': False, 'message': '无权访问该门店数据'}), 403
        used = conn.execute(
            """SELECT 1 FROM stock_inbounds WHERE supplier_id = ?
               UNION ALL SELECT 1 FROM stock_inbound_items WHERE supplier_id = ?
               UNION ALL SELECT 1 FROM purchase_order_items WHERE supplier_id = ?
               UNION ALL SELECT 1 FROM supplier_account_transactions WHERE supplier_id = ?
               LIMIT 1""", (supplier_id,) * 4,
        ).fetchone()
        if used:
            conn.execute("UPDATE suppliers SET status = 'inactive', updated_at = ? WHERE id = ?", (_now(), supplier_id))
            return jsonify({'success': True, 'message': '供应商已停用'})
        cursor = conn.execute('DELETE FROM suppliers WHERE id = ?', (supplier_id,))
        if cursor.rowcount == 0:
            return jsonify({'success': False, 'message': '供应商不存在'}), 404
        return jsonify({'success': True, 'message': '删除成功'})


def _product_exists(conn, receipt_type, product_id):
    if product_id is None:
        return True
    table = 'raw_material_products' if receipt_type == 'raw-material' else 'products'
    return conn.execute(f'SELECT 1 FROM {table} WHERE id = ?', (product_id,)).fetchone() is not None


def _variant_details(
    conn, receipt_type, product_id, variant_value, specification='',
    require_variant=False, allow_disabled_variant_id=None,
):
    """Resolve and validate a product variant while keeping legacy rows at variant 0."""
    variant_id = _optional_int(variant_value, '规格ID')
    if variant_id is not None and variant_id < 0:
        raise ValueError('规格ID必须大于或等于 0')
    if product_id is None:
        if variant_id:
            raise ValueError('未选择商品时不能选择规格')
        return 0, ''

    table = 'raw_material_products' if receipt_type == 'raw-material' else 'products'
    row = conn.execute(
        f'SELECT attribute_combinations, enable_attributes FROM {table} WHERE id = ?', (product_id,)
    ).fetchone()
    try:
        combinations = json.loads(row['attribute_combinations'] or '[]') if row else []
    except (TypeError, ValueError):
        combinations = []
    combinations = combinations if isinstance(combinations, list) else []

    if variant_value is None and specification:
        matching = next((combo for combo in combinations
                         if isinstance(combo, dict)
                         and str(combo.get('name', '')).strip() == specification.strip()), None)
        if matching and _stored_variant_id(matching.get('id')):
            variant_id = _stored_variant_id(matching['id'])
    if variant_id in (None, 0):
        if require_variant and not attribute_stock_merged(conn) and row and row['enable_attributes'] and any(
            isinstance(combo, dict) and combo.get('enabled') is not False for combo in combinations
        ):
            raise ValueError('属性库存合并已关闭，请选择商品属性')
        return 0, ''

    if not row or not row['enable_attributes']:
        raise ValueError('该商品未启用规格')

    selected = next((combo for combo in combinations
                     if isinstance(combo, dict)
                     and _stored_variant_id(combo.get('id')) == variant_id), None)
    if selected is None or (
        selected.get('enabled') is False
        and int(allow_disabled_variant_id or 0) != variant_id
    ):
        raise ValueError('所选商品规格不存在或已停用')
    return variant_id, _clean_text(selected.get('name'), 180)


def _normalize_items(
    conn, receipt_type, raw_items, require_valid=False, default_warehouse_id=None,
    allow_mixed_types=False, purchase_order_id=None, linked_production=False,
):
    if raw_items is None:
        raw_items = []
    if not isinstance(raw_items, list):
        raise ValueError('明细必须是数组')

    normalized = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        product_id = _optional_int(raw.get('productId', raw.get('product_id')), '物料ID')
        product_type = _type(raw.get('productType', raw.get('product_type', receipt_type)))
        purchase_order_item_id = _optional_int(
            raw.get('purchaseOrderItemId', raw.get('purchase_order_item_id')), 'purchase order item id'
        )
        linked_order_item = None
        if purchase_order_item_id is not None:
            if purchase_order_id is None:
                raise ValueError('关联采购订单明细时必须选择采购订单')
            linked_order_item = conn.execute(
                'SELECT * FROM purchase_order_items WHERE id = ? AND order_id = ?',
                (purchase_order_item_id, purchase_order_id),
            ).fetchone()
            if linked_order_item:
                if 'productType' not in raw and 'product_type' not in raw:
                    product_type = _type(linked_order_item['product_type'] or receipt_type)
                if product_id is None:
                    product_id = linked_order_item['product_id']
            else:
                raise ValueError('关联的采购订单明细不存在或不属于当前订单')
        if not allow_mixed_types and product_type != receipt_type:
            raise ValueError('入库明细类型与单据类型不一致')
        name = _clean_text(raw.get('name', raw.get('productName', raw.get('product_name', ''))), 160)
        received_value = raw.get('receivedQty', raw.get('received_qty', raw.get('quantity')))
        received_blank = received_value is None or (isinstance(received_value, str) and not received_value.strip())
        received = _number(None if linked_production and received_blank else received_value, Decimal('0'))
        if linked_production and (received < 0 or not isfinite(float(received)) or (received and not float(received))):
            raise ValueError('实收数量必须是有效的非负数')
        expected = _number(raw.get('expectedQty', raw.get('expected_qty')), Decimal('0'))
        price_value = raw.get('unitPrice', raw.get('unit_price', raw.get('price')))
        price = None if price_value in (None, '') else _number(price_value)
        if price is not None and price < 0:
            raise ValueError('采购单价不能为负数')
        tax_rate = _number(raw.get('taxRate', raw.get('tax_rate', 0)), Decimal('0'))
        if tax_rate < 0 or tax_rate > 100:
            raise ValueError('税率必须在 0 到 100 之间')
        included_value = raw.get('taxIncludedPrice', raw.get('tax_included_price'))
        included_price = None if included_value in (None, '') else _number(included_value)
        if included_price is not None and included_price < 0:
            raise ValueError('含税单价不能为负数')
        pricing = purchase_line_amounts(received, price, tax_rate, included_price)
        price = pricing['unit_price']

        has_any = product_id is not None or name or received != 0 or raw.get('batchNo', raw.get('batch_no'))
        if linked_production:
            has_any = has_any or not received_blank or any(
                raw.get(key) not in (None, '') for key in (
                    'expectedQty', 'expected_qty', 'binCode', 'bin_code', 'remark',
                    'unitPrice', 'unit_price', 'taxIncludedPrice', 'tax_included_price',
                )
            ) or bool(tax_rate)
        if not has_any:
            continue
        if product_id is None and not name and not linked_production:
            raise ValueError('每条明细必须选择物料')
        if require_valid and product_id is None:
            raise ValueError('审核明细必须关联有效物料')
        if product_id is not None and not _product_exists(conn, product_type, product_id):
            raise ValueError(f'物料 ID {product_id} 不存在')
        specification = _clean_text(raw.get('specification', raw.get('spec', '')), 180)
        if not specification and linked_order_item:
            specification = _clean_text(linked_order_item['specification'], 180)
        variant_value = raw.get('variantId', raw.get('variant_id'))
        if variant_value in (None, '') and linked_order_item:
            variant_value = linked_order_item['variant_id']
        variant_id, variant_name = _variant_details(
            conn, product_type, product_id,
            variant_value, specification, require_valid,
            allow_disabled_variant_id=(linked_order_item['variant_id'] if linked_order_item else None),
        )
        if require_valid and linked_production and received_blank:
            raise ValueError('请填写实收数量；零入库需明确填写 0')
        if require_valid and not linked_production and received <= 0:
            raise ValueError('实收数量必须大于 0')
        batch_no = _clean_text(raw.get('batchNo', raw.get('batch_no', '')), 80)
        if require_valid and not batch_no and (not linked_production or received > 0):
            raise ValueError('批次号不能为空')

        warehouse_value = raw.get('warehouseId', raw.get('warehouse_id'))
        warehouse_value = default_warehouse_id if warehouse_value in (None, '') else warehouse_value
        warehouse_id = (_optional_int if linked_production and not require_valid else _required_int)(
            warehouse_value, '明细仓库',
        )
        if warehouse_id is not None and not conn.execute('SELECT 1 FROM warehouses WHERE id = ?', (warehouse_id,)).fetchone():
            raise ValueError('明细仓库不存在')

        normalized.append({
            'id': _optional_int(raw.get('id'), '入库明细ID'),
            'product_type': product_type,
            'purchase_order_item_id': purchase_order_item_id,
            'product_id': product_id,
            'variant_id': variant_id,
            'variant_name': variant_name,
            'warehouse_id': warehouse_id,
            'product_code': _clean_text(raw.get('code', raw.get('productCode', raw.get('product_code', ''))), 80),
            'product_name': name,
            'specification': specification,
            'unit': _clean_text(raw.get('unit', raw.get('unitName', '')), 40),
            'expected_qty': float(expected) if raw.get('expectedQty', raw.get('expected_qty')) not in (None, '') else None,
            'received_qty': None if linked_production and received_blank else float(received),
            'bin_code': _clean_text(raw.get('binCode', raw.get('bin_code', '')), 80),
            'batch_no': batch_no,
            'unit_price': float(price) if price is not None else None,
            'tax_rate': float(tax_rate),
            'tax_included_price': pricing['tax_included_price'],
            'tax_amount': pricing['tax_amount'],
            'total_amount': pricing['total_amount'],
            'remark': _clean_text(raw.get('remark', ''), 500),
            'supplier_id': _optional_int(raw.get('supplierId', raw.get('supplier_id')), '明细供应商'),
        })
    if require_valid and not normalized:
        raise ValueError('审核至少需要 1 条有效物料明细')
    return normalized


def inbound_needs_completion(conn, row, items=None):
    if not _has_outbound_source(row) or row['status'] != 'draft':
        return False
    if 'needs_completion' in row.keys() and row['needs_completion']:
        return True
    if row['submitted_at']:
        return False
    # Older generated drafts did not have a separate stage. Keep their contents,
    # but distinguish unfinished drafts from receipts that were already submitted.
    if not row['document_date'] or not _active_warehouse_in_store(conn, row['warehouse_id'], row['store_id']):
        return True
    if items is None:
        items = conn.execute('SELECT * FROM stock_inbound_items WHERE inbound_id = ?', (row['id'],)).fetchall()
    try:
        normalized = _normalize_items(
            conn, 'finished-product', [dict(item) for item in items], require_valid=True,
            default_warehouse_id=row['warehouse_id'], linked_production=True,
        )
    except ValueError:
        return True
    if not row['zero_reason'] and not any(item['received_qty'] > 0 for item in normalized):
        return True
    return any(not _active_warehouse_in_store(conn, warehouse_id, row['store_id'])
               for warehouse_id in {item['warehouse_id'] for item in normalized} - {row['warehouse_id']})


def _document_values(conn, data, existing=None, for_post=False, require_complete=False):
    existing = existing or {}
    receipt_type = _type(data.get('type', data.get('receiptType', existing.get('receipt_type'))))
    previous_status = existing.get('status', 'draft')
    status = _status(data.get('status', 'draft' if previous_status == 'rejected' else previous_status))
    if for_post:
        status = 'reviewed'
    require_valid = require_complete or for_post or _is_audited(status)
    drafting_linked = _has_outbound_source(existing) and not require_valid
    document_date = _clean_text(data.get('documentDate', data.get('document_date', existing.get('document_date', ''))), 20)
    if not document_date and not drafting_linked:
        raise ValueError('请选择单据日期')
    warehouse_id = (_optional_int if drafting_linked else _required_int)(
        data.get('warehouseId', data.get('warehouse_id', existing.get('warehouse_id'))), '目标仓库',
    )
    store_id = _optional_int(data.get('storeId', data.get('store_id', existing.get('store_id'))), '门店ID')
    supplier_id = _optional_int(data.get('supplierId', data.get('supplier_id', existing.get('supplier_id'))), '供应商ID')
    purchase_order_id = _optional_int(
        data.get('purchaseOrderId', data.get('purchase_order_id', existing.get('purchase_order_id'))),
        '采购订单ID',
    )
    source_material_outbound_id = _optional_int(
        data.get(
            'sourceMaterialOutboundId',
            data.get('source_material_outbound_id', existing.get('source_material_outbound_id')),
        ),
        '原材料出库来源ID',
    )
    previous_source_outbound_id = existing.get('source_material_outbound_id')
    source_key_was_sent = any(
        key in data for key in ('sourceMaterialOutboundId', 'source_material_outbound_id')
    )
    if previous_source_outbound_id is not None and source_key_was_sent and source_material_outbound_id != previous_source_outbound_id:
        raise ValueError('自动生成的成品入库来源不可修改')
    if previous_source_outbound_id is None and source_material_outbound_id is not None:
        raise ValueError('关联成品入库单只能由原材料出库审核生成')
    source_value = data.get(
        'documentSource',
        data.get('document_source', existing.get('document_source')),
    )
    if purchase_order_id is not None:
        document_source = 'purchase-order'
    elif source_value in (None, ''):
        document_source = existing.get('document_source') or (
            'other' if receipt_type == 'raw-material' else 'production'
        )
    else:
        document_source = _clean_text(source_value, 40).lower()
        if document_source not in ('other', 'production'):
            raise ValueError('独立入库的单据来源无效')
    if purchase_order_id is None and supplier_id is not None:
        raise ValueError('有供应商的原材料请通过采购订单入库')
    if source_material_outbound_id is not None:
        if receipt_type != 'finished-product' or document_source != 'production' or purchase_order_id is not None:
            raise ValueError('原材料出库来源只能用于生产成品入库')
        source = conn.execute(
            'SELECT id, store_id FROM material_outbounds WHERE id = ?',
            (source_material_outbound_id,),
        ).fetchone()
        if not source:
            raise ValueError('原材料出库来源不存在')
        if source['store_id'] != store_id:
            raise ValueError('成品入库门店必须与原材料出库一致')
    settlement_type = _clean_text(data.get('settlementType', data.get('settlement_type', existing.get('settlement_type', 'none'))))
    # Accept submissions from older clients without letting them post stock on save.
    legacy_submit = data.get('postOnSave', False)
    if not isinstance(legacy_submit, bool):
        raise ValueError('postOnSave 必须为布尔值')
    if legacy_submit:
        if purchase_order_id or document_source != 'other':
            raise ValueError('此提交方式仅用于独立采购入库')
        settlement_type = 'pending_supplier'
    if settlement_type not in ('none', 'pending_supplier'):
        raise ValueError('结算归属只能为无需结算或待补供应商')
    if purchase_order_id or document_source == 'production':
        settlement_type = 'none'
    independent_purchase = document_source == 'other' and settlement_type == 'pending_supplier'
    if independent_purchase:
        document_date = business_date(document_date)
    require_valid = require_valid or independent_purchase
    workshop = _clean_text(data.get('workshop', data.get('productionWorkshop', existing.get('workshop', ''))), 80)
    if receipt_type == 'raw-material' and require_valid:
        if supplier_id is not None and not conn.execute("SELECT 1 FROM suppliers WHERE id = ? AND status = 'active'", (supplier_id,)).fetchone():
            raise ValueError('供应商不存在或已停用')
    if warehouse_id is not None:
        warehouse = conn.execute('SELECT store_id FROM warehouses WHERE id = ?', (warehouse_id,)).fetchone()
        if not warehouse:
            raise ValueError('目标仓库不存在')
        if warehouse['store_id'] != store_id:
            raise ValueError('目标仓库必须属于单据门店')
        if source_material_outbound_id is not None and not _active_warehouse_in_store(conn, warehouse_id, store_id):
            raise ValueError('目标仓库已停用，请重新选择入库仓库')
    check_scope(store_id, [warehouse_id] if warehouse_id is not None else [])
    items = _normalize_items(
        conn,
        receipt_type,
        data.get('items', existing.get('_items', [])),
        require_valid,
        default_warehouse_id=warehouse_id,
        allow_mixed_types=purchase_order_id is not None,
        purchase_order_id=purchase_order_id,
        linked_production=source_material_outbound_id is not None,
    )
    if purchase_order_id is not None:
        order_store = conn.execute('SELECT store_id FROM purchase_orders WHERE id = ?', (purchase_order_id,)).fetchone()
        if order_store and order_store['store_id'] != store_id:
            raise ValueError('入库门店必须与采购订单一致')
        _validate_purchase_link(conn, purchase_order_id, supplier_id, items, receipt_type, require_valid=require_valid)
    else:
        if any(item.get('supplier_id') for item in items):
            raise ValueError('请在采购订单审核时为独立入库补充供应商')
        for item in items:
            item['supplier_assignment_status'] = 'pending' if settlement_type == 'pending_supplier' else 'not_required'
            if independent_purchase:
                item['expected_qty'] = None
    for item in items:
        if drafting_linked and item['warehouse_id'] is None:
            continue
        warehouse = conn.execute('SELECT store_id FROM warehouses WHERE id = ?', (item['warehouse_id'],)).fetchone()
        if not warehouse or warehouse['store_id'] != store_id:
            raise ValueError('明细仓库必须属于单据门店')
        if (source_material_outbound_id is not None and item['warehouse_id'] != warehouse_id
                and not _active_warehouse_in_store(conn, item['warehouse_id'], store_id)):
            raise ValueError('明细仓库已停用，请重新选择入库仓库')
    check_scope(store_id, [item['warehouse_id'] for item in items if item['warehouse_id'] is not None])
    zero_reason = ''
    has_stock = any((item['received_qty'] or 0) > 0 for item in items)
    attachments = data.get('attachments', existing.get('attachments', [])) or []
    if source_material_outbound_id is not None:
        zero_reason = _production_reason(data.get('zeroReason', data.get('zero_reason', existing.get('zero_reason'))))
        if require_valid and not has_stock and not zero_reason:
            raise ValueError('整单实收为 0 时，请填写零入库原因')
        if require_valid and has_stock:
            zero_reason = ''
        if isinstance(attachments, str):
            try:
                attachments = json.loads(attachments)
            except ValueError:
                attachments = []
        if not isinstance(attachments, list):
            raise ValueError('附件格式不正确')
    elif require_valid and not has_stock:
        raise ValueError('审核至少需要 1 条有效物料明细')
    total_quantity = sum(Decimal(str(item['received_qty'] or 0)) for item in items)
    total_tax = sum(
        (Decimal(str(item['tax_amount'])) for item in items),
        Decimal('0'),
    ).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)
    total_amount = sum(
        (Decimal(str(item['total_amount'])) for item in items),
        Decimal('0'),
    ).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)
    return {
        'document_no': _clean_text(data.get('documentNo', data.get('document_no', existing.get('document_no', ''))), 80),
        'document_date': document_date,
        'receipt_type': receipt_type,
        'store_id': store_id,
        'warehouse_id': warehouse_id,
        'supplier_id': supplier_id if receipt_type == 'raw-material' else None,
        'purchase_order_id': purchase_order_id,
        'source_material_outbound_id': source_material_outbound_id,
        'document_source': document_source,
        'settlement_type': settlement_type,
        'settlement_remark': _clean_text(data.get('settlementRemark', data.get('settlement_remark', existing.get('settlement_remark', ''))), 500),
        'workshop': workshop if receipt_type == 'finished-product' else '',
        'inspector': _clean_text(data.get('inspector', existing.get('inspector', '')), 80),
        'quality_no': _clean_text(data.get('qualityNo', data.get('quality_no', existing.get('quality_no', ''))), 80),
        'remark': _clean_text(
            data.get('remark', existing.get('remark', '')),
            500 if source_material_outbound_id is not None else 200,
        ),
        'attachments': attachments,
        'zero_reason': zero_reason,
        'status': status,
        'items': items,
        'total_quantity': float(total_quantity),
        'total_tax': float(total_tax),
        'total_amount': float(total_amount),
    }


def _validate_purchase_link(conn, purchase_order_id, supplier_id, items, receipt_type, require_valid=False):
    """Read current quantities and pricing before checking the submitted batch."""
    order = conn.execute(
        'SELECT * FROM purchase_orders WHERE id = ?', (purchase_order_id,)
    ).fetchone()
    if not order:
        raise ValueError('关联的采购订单不存在')
    if order['status'] not in ('approved', 'partial', 'completed'):
        raise ValueError('只有已审核或部分入库的采购订单可以入库')
    check_scope(order['store_id'])
    if supplier_id is not None and order['supplier_id'] is not None and order['supplier_id'] != supplier_id:
        raise ValueError('入库供应商必须与采购订单一致')
    order_items = {
        int(row['id']): row
        for row in conn.execute(
            'SELECT * FROM purchase_order_items WHERE order_id = ?', (purchase_order_id,)
        ).fetchall()
    }
    linked = 0
    for item in items:
        link_id = item.get('purchase_order_item_id')
        if link_id is None:
            if require_valid:
                raise ValueError('采购入库明细必须关联采购订单明细')
            continue
        linked += 1
        order_item = order_items.get(int(link_id))
        if not order_item:
            raise ValueError('关联的采购订单明细不存在')
        item['supplier_id'] = order_item['supplier_id']
        item['supplier_assignment_status'] = 'confirmed'
        if order_item['product_type'] != item['product_type']:
            raise ValueError('入库类型与采购订单明细类型不一致')
        if item.get('product_id') is not None and order_item['product_id'] != item['product_id']:
            raise ValueError('入库物料与采购订单明细不一致')
        if int(order_item['variant_id'] or 0) and int(order_item['variant_id'] or 0) != int(item.get('variant_id') or 0):
            raise ValueError('入库规格与采购订单明细不一致')
        for item_field, order_field in (
            ('product_code', 'product_code'),
            ('product_name', 'product_name'),
            ('specification', 'specification'),
            ('unit', 'unit'),
        ):
            if not item.get(item_field) and order_item[order_field]:
                item[item_field] = order_item[order_field]
        ordered = order_item['actual_purchase_qty']
        if ordered is None:
            ordered = order_item['ordered_qty']
        remaining = float(ordered) - float(order_item['received_qty'] or 0)
        item['expected_qty'] = max(remaining, 0)
        item['tax_rate'] = order_item['tax_rate'] if order['invoice_required'] else 0
        # Source the price from procurement approval and calculate amounts for this batch.
        received = Decimal(str(item.get('received_qty') or 0))
        tax_rate = Decimal(str(item.get('tax_rate') or 0))
        included_price = order_item['tax_included_price'] if order['invoice_required'] else None
        pricing = purchase_line_amounts(received, order_item['unit_price'], tax_rate, included_price)
        for field in ('unit_price', 'tax_included_price', 'tax_amount', 'total_amount'):
            item[field] = pricing[field]
    if require_valid and linked == 0:
        raise ValueError('采购入库必须关联采购订单明细')


def _check_receipt_difference(conn, values, data):
    """Run inside the write transaction after checking for a replay."""
    order = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (values['purchase_order_id'],)).fetchone()
    if order['status'] not in ('approved', 'partial'):
        raise FinanceError('采购订单已完成或不可收货，请刷新列表', 409)
    if json.loads(order['short_closure'] or '{}').get('status') == 'pending':
        raise FinanceError('短收结案待采购确认，暂不能继续收货', 409)
    check_version({'version': data.get('purchaseOrderVersion')}, order)
    totals = {}
    for item in values['items']:
        key = item['purchase_order_item_id']
        if not key or item['received_qty'] <= 0:
            raise FinanceError('请选择订单明细并填写正数实收数量')
        if item['expected_qty'] <= 1e-7:
            raise FinanceError('该明细已经收齐，请刷新后重试', 409)
        totals[key] = totals.get(key, 0) + item['received_qty']
    excess = [item['product_name'] for item in values['items']
              if totals[item['purchase_order_item_id']] - item['expected_qty'] > 1e-7]
    if not excess:
        return None
    reason = data.get('overReceiptReason')
    if (data.get('confirmOverReceipt') is not True or not isinstance(reason, str)
            or not 1 <= len(reason.strip()) <= 300 or data.get('purchaseOrderVersion') is None):
        raise FinanceError(f"{excess[0]} 超过待收数量，请核对最新余量、填写超收原因并确认", 409)
    return reason.strip()


def _serialize_item(row, default_warehouse_id=None, default_product_type=None):
    item = dict(row)
    item['productType'] = item.pop('product_type', None) or default_product_type
    item['purchaseOrderItemId'] = item.pop('purchase_order_item_id', None)
    item['productId'] = item.pop('product_id', None)
    item['variantId'] = item.pop('variant_id', 0) or 0
    item['variantName'] = item.pop('variant_name', '') or (item.get('specification') if item['variantId'] else '') or ''
    item['warehouseId'] = item.pop('warehouse_id', None) or default_warehouse_id
    item['productCode'] = item.pop('product_code', '') or ''
    item['productName'] = item.pop('product_name', '') or ''
    item['expectedQty'] = item.pop('expected_qty', None)
    item['receivedQty'] = item.pop('received_qty', 0)
    item['binCode'] = item.pop('bin_code', '') or ''
    item['batchNo'] = item.pop('batch_no', '') or ''
    item['unitPrice'] = item.pop('unit_price', None)
    item['taxRate'] = item.pop('tax_rate', 0)
    included_price = item.pop('tax_included_price', None)
    item['priceBasis'] = 'included' if included_price is not None else 'exclusive'
    item['taxIncludedPrice'] = included_price if included_price is not None else (
        float((_number(item['unitPrice']) * (1 + _number(item['taxRate']) / 100)).quantize(
            Decimal('0.0001'), rounding=ROUND_HALF_UP
        )) if item['unitPrice'] is not None else None
    )
    item['taxAmount'] = item.pop('tax_amount', 0)
    item['totalAmount'] = item.pop('total_amount', 0)
    item['supplierId'] = item.pop('supplier_id', None)
    item['supplierAssignmentStatus'] = item.pop('supplier_assignment_status', 'not_required')
    item['supplierAssignedBy'] = item.pop('supplier_assigned_by', None)
    item['supplierAssignedAt'] = item.pop('supplier_assigned_at', None)
    item['payableTransactionId'] = item.pop('payable_transaction_id', None)
    return item


def _source_material_sheet(conn, receipt, source):
    """Read-only source sheet for this already-authorized receipt, not raw inventory access."""
    if not source or source['store_id'] != receipt['store_id'] or source['finished_inbound_id'] != receipt['id']:
        return None
    return {
        'id': source['id'], 'documentNo': source['document_no'], 'documentDate': source['document_date'],
        'storeId': source['store_id'], 'warehouseId': source['warehouse_id'], 'warehouseName': source['warehouse_name'],
        'finishedInboundId': source['finished_inbound_id'], 'voidedAt': source['voided_at'],
        'deleteRequestedAt': source['delete_requested_at'],
        'remark': source['remark'] or '', 'createdBy': source['created_by'] or '', 'auditedBy': source['audited_by'] or '',
        'items': [dict(item) for item in conn.execute('''
            SELECT id, product_id AS productId, product_code AS productCode, product_name AS productName,
                   specification, variant_name AS variantName, unit, quantity, remark
            FROM material_outbound_items WHERE outbound_id = ? ORDER BY line_no, id
        ''', (source['id'],))],
    }


def _serialize_document(conn, row, include_items=True, *, include_source_sheet=False):
    document = dict(row)
    document['reviewHistory'] = json.loads(document.pop('purchase_review', None) or '[]')
    document['overReceiptReason'] = document.pop('over_receipt_reason', None) or ''
    supplier = conn.execute(
        'SELECT supplier_name FROM suppliers WHERE id = ?',
        (row['supplier_id'],),
    ).fetchone() if row['supplier_id'] is not None else None
    warehouse = conn.execute(
        'SELECT name FROM warehouses WHERE id = ?',
        (row['warehouse_id'],),
    ).fetchone() if row['warehouse_id'] is not None else None
    store = conn.execute(
        'SELECT name FROM stores WHERE id = ?',
        (row['store_id'],),
    ).fetchone() if row['store_id'] is not None else None
    document['documentNo'] = document.pop('document_no', '')
    document['documentDate'] = document.pop('document_date', '')
    document['type'] = document.pop('receipt_type', '')
    document['storeId'] = document.pop('store_id', None)
    document['warehouseId'] = document.pop('warehouse_id', None)
    document['supplierId'] = document.pop('supplier_id', None)
    document['purchaseOrderId'] = document.pop('purchase_order_id', None)
    source_outbound_id = document.pop('source_material_outbound_id', None)
    document['sourceMaterialOutboundId'] = source_outbound_id
    source_outbound_no = document.pop('source_material_outbound_no', '')
    source_outbound = conn.execute(
        '''SELECT id, document_no, document_date, store_id, warehouse_id, warehouse_name,
                  finished_inbound_id, delete_requested_at, voided_at, remark, created_by, audited_by
           FROM material_outbounds WHERE id = ?''',
        (source_outbound_id,),
    ).fetchone() if source_outbound_id is not None else None
    document['sourceMaterialOutboundNo'] = source_outbound_no or (source_outbound['document_no'] if source_outbound else '')
    document.pop('needs_completion', None)
    zero_reason = document.pop('zero_reason', '') or ''
    draft_saved_by = document.pop('draft_saved_by', None)
    draft_saved_at = document.pop('draft_saved_at', None)
    submitted_by = document.pop('submitted_by', None)
    submitted_at = document.pop('submitted_at', None)
    document['documentSource'] = document.pop('document_source', 'other')
    document['settlementType'] = document.pop('settlement_type', 'none')
    document['settlementRemark'] = document.pop('settlement_remark', '')
    document['procurementAuditedBy'] = document.pop('procurement_audited_by', None)
    document['procurementAuditedAt'] = document.pop('procurement_audited_at', None)
    document['auditedBy'] = document.pop('audited_by', '')
    document['reversedAt'] = document.pop('reversed_at', None)
    document.update(source_summary(conn, 'source_id', row['id']))
    document['supplierName'] = supplier['supplier_name'] if supplier else ''
    document['warehouseName'] = warehouse['name'] if warehouse else ''
    document['storeName'] = store['name'] if store else ''
    document['qualityNo'] = document.pop('quality_no', '') or ''
    document['totalQuantity'] = document.pop('total_quantity', 0)
    document['totalTax'] = document.pop('total_tax', 0)
    document['totalAmount'] = document.pop('total_amount', 0)
    document['postedAt'] = document.pop('posted_at', None)
    document['createdAt'] = document.pop('created_at', '')
    document['updatedAt'] = document.pop('updated_at', '')
    try:
        document['attachments'] = json.loads(document.get('attachments') or '[]')
    except (TypeError, ValueError):
        document['attachments'] = []
    items = None
    if include_items:
        items = conn.execute(
            'SELECT * FROM stock_inbound_items WHERE inbound_id = ? ORDER BY line_no, id',
            (row['id'],),
        ).fetchall()
        document['items'] = [
            _serialize_item(item, document['warehouseId'], document['type'])
            for item in items
        ]
        linked_suppliers = {
            item['id']: item
            for item in conn.execute(
                '''
                SELECT inbound_item.id, order_item.supplier_id, supplier.supplier_name
                FROM stock_inbound_items AS inbound_item
                JOIN purchase_order_items AS order_item
                  ON order_item.id = inbound_item.purchase_order_item_id
                LEFT JOIN suppliers AS supplier ON supplier.id = order_item.supplier_id
                WHERE inbound_item.inbound_id = ?
                ''',
                (row['id'],),
            ).fetchall()
        } if document['purchaseOrderId'] else {}
        for item in document['items']:
            linked_supplier = linked_suppliers.get(item['id'])
            if item['supplierId'] is None and linked_supplier:
                item['supplierId'] = linked_supplier['supplier_id']
            supplier_row = conn.execute(
                'SELECT supplier_name FROM suppliers WHERE id = ?', (item['supplierId'],)
            ).fetchone()
            item['supplierName'] = supplier_row['supplier_name'] if supplier_row else ''
        if not document['supplierName']:
            document['supplierName'] = '、'.join(dict.fromkeys(
                item['supplierName'] for item in document['items'] if item['supplierName']
            ))
    document['needsCompletion'] = inbound_needs_completion(conn, row, items)
    if source_outbound_id is not None:
        if include_source_sheet:
            document['sourceMaterialOutbound'] = _source_material_sheet(conn, row, source_outbound)
        history = workflow_events(conn, 'stock_inbound', row['id'])
        user = get_current_user() or {}
        zero_items = items if items is not None else (
            conn.execute('SELECT product_id, received_qty FROM stock_inbound_items WHERE inbound_id = ?',
                         (row['id'],)).fetchall() if zero_reason and _is_audited(row['status']) else []
        )
        document.update({
            'sourceDeletionPending': bool(source_outbound and source_outbound['delete_requested_at']),
            'sourceVoided': bool(source_outbound and source_outbound['voided_at']),
            'draftSavedBy': draft_saved_by,
            'draftSavedAt': draft_saved_at,
            'submittedAt': submitted_at,
            'canWithdrawSubmission': bool(
                submitted_by is not None and submitted_by == user.get('id') and row['status'] == 'draft'
                and not document['needsCompletion'] and admin_permission_granted('admin.inventory.stock_inbound.edit')
            ),
            'returnReason': history[-1]['reason'] if document['needsCompletion'] and history
                and history[-1]['action'] == 'returned' else '',
            'zeroReason': zero_reason,
            'zeroProduction': _is_confirmed_zero_inbound(row, zero_items),
            'workflowHistory': history,
        })
    document['financialStatus'] = (
        'payable_confirmed' if document['payableCount'] else
        'not_required' if document['procurementAuditedAt'] and document['settlementType'] == 'none' else
        'pending_inbound' if document['purchaseOrderId'] else
        'supplier_assigned' if document['settlementType'] == 'pending_supplier' and
            document.get('items') and all(item['supplierId'] and item['unitPrice'] is not None for item in document['items']) else
        'pending_supplier' if document['settlementType'] == 'pending_supplier' else 'not_required'
    )
    return document


def _post_saved_inbound(conn, row, values):
    """Post a saved draft in the caller's transaction, without a second request."""
    inbound_id = row['id']
    if row['status'] != 'draft':
        raise FinanceError('只有待审核单据可以审核', 409)
    if is_independent_purchase(row):
        raise FinanceError('请在采购订单中审核独立入库单', 409)
    _require_reviewed_outbound(conn, row, for_post=True)
    if inbound_needs_completion(conn, row, values['_items']):
        raise FinanceError('请先在「库存 → 产成品入库」补齐成品入库单并提交审核', 409)
    if _inbound_has_stock_movements(conn, row):
        raise FinanceError('该单据已有库存流水，请先检查数据状态', 409)
    checked = _document_values(conn, values, existing=values, for_post=True)
    for item in checked['items']:
        conn.execute(
            """UPDATE stock_inbound_items SET supplier_id = ?, supplier_assignment_status = ?,
               unit_price = ?, tax_included_price = ?, tax_rate = ?, tax_amount = ?, total_amount = ? WHERE id = ? AND inbound_id = ?""",
            (item['supplier_id'], item['supplier_assignment_status'], item['unit_price'],
             item.get('tax_included_price'), item['tax_rate'], item['tax_amount'], item['total_amount'], item['id'], inbound_id),
        )
    items = [dict(item) for item in conn.execute(
        'SELECT * FROM stock_inbound_items WHERE inbound_id = ? ORDER BY line_no, id', (inbound_id,),
    ).fetchall()]
    now = _now()
    conn.execute(
        """UPDATE stock_inbounds SET status = 'reviewed', posted_at = ?, updated_at = ?,
           audited_by = ?, version = version + 1, total_tax = ?, total_amount = ? WHERE id = ?""",
        (now, now, current_identity(), checked['total_tax'], checked['total_amount'], inbound_id),
    )
    audited = conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()
    _post_items(conn, audited, items)
    if _has_outbound_source(audited):
        record_event(
            conn, 'stock_inbound', inbound_id, 'reviewed', version=audited['version'], reason=audited['zero_reason'],
            snapshot={'document': dict(audited), 'items': items},
        )
    if audited['purchase_order_id']:
        post_inbound_payables(conn, audited, items)
    _update_purchase_receipts(conn, audited['purchase_order_id'], items, direction=1)
    complete_audit_notifications(conn, 'stock_inbound', inbound_id)
    if audited['receipt_type'] == 'finished-product' and audited['document_source'] == 'production':
        complete_audit_notifications(conn, 'production_inbound', inbound_id)
    return audited


def _inbound_has_stock_movements(conn, document_row):
    """Ignore same-ID movements written by returns or other document types."""
    active_only = '''
        AND NOT EXISTS (SELECT 1 FROM stock_movements AS reversal WHERE reversal.reversal_of_movement_id = stock_movements.id)
    ''' if _has_outbound_source(document_row) else ''
    return conn.execute(
        f"""
        SELECT 1 FROM stock_movements
        WHERE movement_type = 'in'
          AND source_document_id = ?
          AND (
              source_type = 'stock_inbound'
              OR (source_type = 'legacy' AND source_document_no = ?)
          )
          {active_only}
        LIMIT 1
        """,
        (document_row['id'], document_row['document_no']),
    ).fetchone()


def _notify_inbound_audit(conn, row, warehouse_ids, event_version='submitted'):
    procurement = is_independent_purchase(row)
    production = row['receipt_type'] == 'finished-product' and row['document_source'] == 'production'
    recipient_scope = [('store', row['store_id'])]
    if production and row['warehouse_id'] is not None:
        warehouse_ids = set(warehouse_ids) | {row['warehouse_id']}
    recipient_scope.extend(('warehouse', warehouse_id) for warehouse_id in warehouse_ids)
    create_audit_notifications(
        conn,
        'purchase_inbound' if procurement else ('production_inbound' if production else 'stock_inbound'),
        row['id'], row['document_no'],
        event_version=event_version,
        recipient_scope=recipient_scope if procurement or production else None,
    )


def _notify_production_completion(conn, row):
    create_audit_notifications(
        conn, 'production_inbound_completion', row['id'], row['document_no'],
        f"生产完工入库单 {row['document_no']} 待补齐，来源原材料出库单 {row['source_material_outbound_no']}",
        event_version=f"completion:{row['version']}",
        recipient_scope=[('store', row['store_id']), *(
            ('warehouse', warehouse_id) for warehouse_id in sorted(_inbound_warehouse_ids(conn, row))
        )],
    )


def _complete_inbound_audit_notifications(conn, inbound_id):
    complete_audit_notifications(conn, 'purchase_inbound_correction', inbound_id)
    complete_audit_notifications(conn, 'stock_inbound', inbound_id)
    complete_audit_notifications(conn, 'production_inbound', inbound_id)
    complete_audit_notifications(conn, 'production_inbound_completion', inbound_id)
    complete_audit_notifications(conn, 'purchase_inbound', inbound_id)


def _post_items(conn, document_row, item_rows):
    """Apply an audited document in the caller's transaction."""
    default_type = document_row['receipt_type']
    now = _now()
    for item in item_rows:
        receipt_type = item.get('product_type') or default_type
        qty = float(item['received_qty'] or 0)
        if qty <= 0 or item['product_id'] is None:
            continue
        product_id = int(item['product_id'])
        variant_id = stock_variant_id(conn, item.get('variant_id'))
        warehouse_id = int(item.get('warehouse_id') or document_row['warehouse_id'] or 0)
        store_id = int(document_row['store_id'] or 0)
        bin_code = item['bin_code'] or ''
        batch_no = item['batch_no'] or ''
        inventory_price = float(item['unit_price'] or 0)
        conn.execute(
            '''
            INSERT INTO stock_balances (
                product_type, product_id, variant_id, warehouse_id, store_id,
                bin_code, batch_no, quantity, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
            DO UPDATE SET quantity = stock_balances.quantity + excluded.quantity,
                          updated_at = excluded.updated_at
            ''',
            (receipt_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no, qty, now),
        )
        conn.execute(
            '''
            INSERT INTO stock_movements (
                movement_type, receipt_type, source_type, source_document_id, source_document_no,
                source_item_id, product_type, product_id, variant_id, warehouse_id, store_id,
                bin_code, batch_no, quantity, unit_price, tax_rate, total_amount, created_at
            ) VALUES ('in', ?, 'stock_inbound', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                receipt_type, document_row['id'], document_row['document_no'], item['id'],
                receipt_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no,
                qty, inventory_price, item['tax_rate'], float(item['total_amount']), now,
            ),
        )
        if receipt_type == 'finished-product':
            # Keep the legacy product inventory endpoint/data in sync.
            conn.execute(
                '''
                INSERT INTO inventory (product_id, stock, min_stock, max_stock, updated_at)
                VALUES (?, ?, 0, 0, ?)
                ON CONFLICT(product_id) DO UPDATE SET
                    stock = COALESCE(inventory.stock, 0) + excluded.stock,
                    updated_at = excluded.updated_at
                ''',
                (product_id, qty, now),
            )


def _reverse_posted_items(conn, document_row):
    """Reverse inventory movements written by one inbound document."""
    movements = conn.execute(
        '''
        SELECT * FROM stock_movements
        WHERE movement_type = 'in'
          AND source_document_id = ?
          AND (
              source_type = 'stock_inbound'
              OR (source_type = 'legacy' AND source_document_no = ?)
          )
        ORDER BY id
        ''',
        (document_row['id'], document_row['document_no']),
    ).fetchall()
    if not movements:
        raise ValueError('该入库单没有对应的库存流水，无法反审核')
    for movement in movements:
        quantity = float(movement['quantity'] or 0)
        balance = conn.execute(
            '''
            SELECT quantity FROM stock_balances
            WHERE product_type = ? AND product_id = ? AND variant_id = ? AND warehouse_id = ?
              AND store_id = ? AND bin_code = ? AND batch_no = ?
            ''',
            (
                movement['product_type'], movement['product_id'], movement['variant_id'] or 0,
                movement['warehouse_id'],
                movement['store_id'], movement['bin_code'], movement['batch_no'],
            ),
        ).fetchone()
        if not balance or float(balance['quantity'] or 0) + 0.0000001 < quantity:
            raise ValueError('当前库存不足，无法反审核该入库单')
        ensure_stock_removable(conn, movement, quantity)
        conn.execute(
            '''
            UPDATE stock_balances
            SET quantity = quantity - ?, updated_at = ?
            WHERE product_type = ? AND product_id = ? AND variant_id = ? AND warehouse_id = ?
              AND store_id = ? AND bin_code = ? AND batch_no = ?
            ''',
            (
                quantity, _now(), movement['product_type'], movement['product_id'],
                movement['variant_id'] or 0,
                movement['warehouse_id'], movement['store_id'], movement['bin_code'],
                movement['batch_no'],
            ),
        )
        if movement['product_type'] == 'finished-product':
            conn.execute(
                '''
                UPDATE inventory
                SET stock = COALESCE(stock, 0) - ?, updated_at = ?
                WHERE product_id = ?
                ''',
                (quantity, _now(), movement['product_id']),
            )
    conn.execute(
        """
        DELETE FROM stock_movements
        WHERE movement_type = 'in'
          AND source_document_id = ?
          AND (
              source_type = 'stock_inbound'
              OR (source_type = 'legacy' AND source_document_no = ?)
          )
        """,
        (document_row['id'], document_row['document_no']),
    )
    conn.execute('DELETE FROM stock_balances WHERE ABS(quantity) < 0.0000001')


def _reverse_production_items(conn, row, items, data):
    """Compensate one active production receipt; never reuse other batches or reservations."""
    movements = conn.execute('''
        SELECT movement.*, products.name AS product_name, warehouses.name AS warehouse_name,
               warehouses.store_id AS warehouse_store_id, stores.name AS store_name
        FROM stock_movements AS movement
        LEFT JOIN products ON products.id = movement.product_id
        LEFT JOIN warehouses ON warehouses.id = movement.warehouse_id
        LEFT JOIN stores ON stores.id = movement.store_id
        WHERE movement.movement_type = 'in' AND movement.source_type IN ('stock_inbound', 'legacy')
          AND movement.source_document_id = ? AND movement.source_document_no = ?
          AND movement.product_type = 'finished-product' AND movement.receipt_type = 'finished-product'
          AND NOT EXISTS (SELECT 1 FROM stock_movements AS reversal WHERE reversal.reversal_of_movement_id = movement.id)
        ORDER BY movement.id
    ''', (row['id'], row['document_no'])).fetchall()
    if not movements:
        if _is_confirmed_zero_inbound(row, items):
            return True, ''
        raise ValueError('该入库单没有对应的库存流水，无法反审核')

    # Aggregate repeated lines before checking lot stock and warehouse-level sales commitments.
    lot_totals = defaultdict(lambda: Decimal('0'))
    reserved_totals = defaultdict(lambda: Decimal('0'))
    lot_labels = {}
    reserved_locations = {}
    merged = attribute_stock_merged(conn)
    for movement in movements:
        quantity = _number(movement['quantity'])
        if quantity <= 0 or not movement['product_id'] or movement['warehouse_store_id'] != row['store_id'] \
                or movement['store_id'] != row['store_id']:
            raise ValueError('原入库流水的数量或仓库归属异常，请先核对库存记录')
        lot = (movement['product_id'], movement['variant_id'] or 0, movement['warehouse_id'], movement['store_id'],
               movement['bin_code'] or '', movement['batch_no'] or '')
        reservation_location = (lot[0], 0 if merged else lot[1], lot[2], lot[3])
        lot_totals[lot] += quantity
        reserved_totals[reservation_location] += quantity
        lot_labels[lot] = movement
        reserved_locations[reservation_location] = movement

    expected = sum((_number(item['received_qty']) for item in items), Decimal('0'))
    if not items or any(item['received_qty'] is None or not item['product_id'] or item['received_qty'] < 0 for item in items) \
            or abs(expected - sum(lot_totals.values())) >= _STOCK_TOLERANCE:
        raise ValueError('原入库流水和已审核明细不一致，无法冲销')
    check_scope(row['store_id'], {lot[2] for lot in lot_totals})
    for location, quantity in reserved_totals.items():
        ensure_stock_removable(conn, reserved_locations[location], quantity)

    shortages = []
    for lot, quantity in sorted(lot_totals.items()):
        stock = conn.execute('''
            SELECT quantity FROM stock_balances WHERE product_type = 'finished-product' AND product_id = ?
              AND variant_id = ? AND warehouse_id = ? AND store_id = ? AND bin_code = ? AND batch_no = ?
        ''', lot).fetchone()
        on_hand = _number(stock['quantity']) if stock else Decimal('0')
        if on_hand + _STOCK_TOLERANCE < quantity:
            label = lot_labels[lot]
            shortages.append({
                'productId': lot[0], 'productName': label['product_name'] or '', 'variantId': lot[1],
                'warehouseId': lot[2], 'warehouseName': label['warehouse_name'] or '',
                'storeId': lot[3], 'storeName': label['store_name'] or '', 'binCode': lot[4], 'batchNo': lot[5],
                'availableQuantity': float(on_hand), 'quantity': float(quantity),
                'resultingQuantity': float(on_hand - quantity),
            })

    force = data.get('forceNegativeStock', False)
    if not isinstance(force, bool):
        raise ValueError('forceNegativeStock 必须为布尔值')
    reason = _production_reason(data.get('reason'))
    if shortages:
        if not allow_negative_stock(conn):
            raise ValueError('原批次库存不足，且未开启「允许成品负库存」，无法冲销')
        fingerprint = (row['id'], row['version'], [movement['id'] for movement in movements], shortages)
        confirmation = sha256(json.dumps(fingerprint, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if not force or data.get('confirmation') != confirmation:
            raise NegativeStockConfirmation(shortages, confirmation)
        if not reason:
            raise ValueError('请填写强制冲销原因')
    elif force:
        raise ValueError('原批次库存已变化，请重新发起反审核并核对库存')

    now = _now()
    for lot, quantity in lot_totals.items():
        conn.execute('''
            INSERT INTO stock_balances (
                product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no, quantity, updated_at
            ) VALUES ('finished-product', ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
            DO UPDATE SET quantity = stock_balances.quantity + excluded.quantity, updated_at = excluded.updated_at
        ''', (*lot, -float(quantity), now))
        conn.execute('''
            DELETE FROM stock_balances WHERE product_type = 'finished-product' AND product_id = ?
              AND variant_id = ? AND warehouse_id = ? AND store_id = ? AND bin_code = ? AND batch_no = ?
              AND ABS(quantity) < 0.0000001
        ''', lot)
        conn.execute('''
            INSERT INTO inventory (product_id, stock, min_stock, max_stock, updated_at) VALUES (?, ?, 0, 0, ?)
            ON CONFLICT(product_id) DO UPDATE SET stock = COALESCE(inventory.stock, 0) + excluded.stock,
                updated_at = excluded.updated_at
        ''', (lot[0], -float(quantity), now))
    conn.executemany('''
        INSERT INTO stock_movements (
            movement_type, receipt_type, source_type, source_document_id, source_document_no, source_item_id,
            product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no,
            quantity, unit_price, tax_rate, total_amount, created_at, reversal_of_movement_id
        ) VALUES ('out', 'finished-product', 'stock_inbound_reversal', ?, ?, ?, 'finished-product',
                   ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', [(row['id'], row['document_no'], movement['source_item_id'], movement['product_id'],
           movement['variant_id'] or 0, movement['warehouse_id'], movement['store_id'], movement['bin_code'] or '',
           movement['batch_no'] or '', movement['quantity'], movement['unit_price'], movement['tax_rate'],
           movement['total_amount'], now, movement['id']) for movement in movements])
    return False, reason


def _update_purchase_receipts(conn, purchase_order_id, item_rows, direction=1):
    if not purchase_order_id:
        return
    for item in item_rows:
        link_id = item.get('purchase_order_item_id')
        if link_id is None:
            continue
        quantity = float(item.get('received_qty') or 0) * direction
        if abs(quantity) < 0.0000001:
            continue
        conn.execute(
            'UPDATE purchase_order_items SET received_qty = received_qty + ? WHERE id = ? AND order_id = ?',
            (quantity, link_id, purchase_order_id),
        )
    remaining = conn.execute(
        '''
        SELECT COALESCE(SUM(MAX(COALESCE(actual_purchase_qty, ordered_qty) - received_qty, 0)), 0) AS quantity
        FROM purchase_order_items WHERE order_id = ?
        ''',
        (purchase_order_id,),
    ).fetchone()['quantity']
    received = conn.execute(
        'SELECT COALESCE(SUM(received_qty), 0) AS quantity FROM purchase_order_items WHERE order_id = ?',
        (purchase_order_id,),
    ).fetchone()['quantity']
    new_status = 'completed' if float(remaining or 0) <= 0.0000001 else 'partial' if float(received or 0) > 0.0000001 else 'approved'
    conn.execute(
        'UPDATE purchase_orders SET status = ?, updated_at = ?, version = version + 1 WHERE id = ? AND status <> \'cancelled\'',
        (new_status, _now(), purchase_order_id),
    )


def _insert_items(conn, inbound_id, receipt_type, items):
    for line_no, item in enumerate(items, start=1):
        cursor = conn.execute(
            '''
            INSERT INTO stock_inbound_items (
                inbound_id, line_no, product_type, product_id, variant_id, purchase_order_item_id, warehouse_id, product_code,
                product_name, specification, unit, expected_qty, received_qty,
                bin_code, batch_no, unit_price, tax_included_price, tax_rate, tax_amount,
                total_amount, remark
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                inbound_id, line_no, item.get('product_type') or receipt_type, item['product_id'], item.get('variant_id', 0), item.get('purchase_order_item_id'), item['warehouse_id'], item['product_code'],
                item['product_name'], item['specification'], item['unit'], item['expected_qty'],
                item['received_qty'], item['bin_code'], item['batch_no'], item['unit_price'],
                item.get('tax_included_price'), item['tax_rate'], item['tax_amount'], item['total_amount'], item['remark'],
            ),
        )
        item['id'] = cursor.lastrowid
        conn.execute(
            "UPDATE stock_inbound_items SET supplier_id = ?, supplier_assignment_status = ?, variant_name = ? WHERE id = ?",
            (item.get('supplier_id'), item.get('supplier_assignment_status', 'not_required'), item.get('variant_name', ''), item['id']),
        )


def _document_insert(conn, values):
    now = _now()
    purchase_order_id = values.get('purchase_order_id')
    if purchase_order_id:
        order = conn.execute('SELECT status, store_id FROM purchase_orders WHERE id = ?', (purchase_order_id,)).fetchone()
        if order['status'] == 'completed':
            raise FinanceError('采购订单已完成入库，请新建采购订单或独立入库', 409)
        if order['store_id'] != values['store_id']:
            raise ValueError('入库门店必须与采购订单一致')
        for item in values['items']:
            order_item = conn.execute(
                """SELECT COALESCE(actual_purchase_qty, ordered_qty) AS planned_qty, received_qty
                   FROM purchase_order_items WHERE id = ?""",
                (item['purchase_order_item_id'],),
            ).fetchone()
            if order_item and order_item['received_qty'] >= order_item['planned_qty']:
                raise FinanceError('已完成的采购明细不能补充入库', 409)
        previous = conn.execute(
            'SELECT document_no FROM stock_inbounds WHERE purchase_order_id = ? ORDER BY id LIMIT 1',
            (purchase_order_id,),
        ).fetchone()
        if previous:
            values['document_no'] = previous['document_no']
        draft = conn.execute(
            "SELECT 1 FROM stock_inbounds WHERE purchase_order_id = ? AND status = 'draft'",
            (purchase_order_id,),
        ).fetchone()
        if draft:
            raise ValueError('该采购订单已有待审核入库批次，请先处理')
    _validate_document_number(conn, values['document_no'], purchase_order_id)
    cursor = conn.execute(
        '''
        INSERT INTO stock_inbounds (
            document_no, document_date, receipt_type, store_id, warehouse_id,
            supplier_id, purchase_order_id, document_source, source_material_outbound_id,
            workshop, inspector, quality_no, remark, attachments,
            status, total_quantity, total_tax, total_amount, posted_at, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            values['document_no'] or f'TEMP-{now.replace(" ", "").replace(":", "").replace("-", "")}-{threading.get_ident()}',
            values['document_date'], values['receipt_type'], values['store_id'], values['warehouse_id'],
            values['supplier_id'], values.get('purchase_order_id'), values['document_source'], values.get('source_material_outbound_id'), values['workshop'], values['inspector'], values['quality_no'],
            values['remark'], json.dumps(values['attachments'], ensure_ascii=False), values['status'],
            values['total_quantity'], values['total_tax'], values['total_amount'],
            now if _is_audited(values['status']) else None, now, now,
        ),
    )
    inbound_id = cursor.lastrowid
    conn.execute(
        "UPDATE stock_inbounds SET settlement_type = ?, settlement_remark = ? WHERE id = ?",
        (values['settlement_type'], values['settlement_remark'], inbound_id),
    )
    if not values['document_no']:
        generated = configured_document_number(
            conn, "stock_inbound", values['document_date'],
            sequence_value=inbound_id, exclude_id=inbound_id, reserve=True,
        )
        _validate_document_number(conn, generated, purchase_order_id, inbound_id)
        conn.execute('UPDATE stock_inbounds SET document_no = ? WHERE id = ?', (generated, inbound_id))
    _insert_items(conn, inbound_id, values['receipt_type'], values['items'])
    if purchase_order_id:
        conn.execute(
            'UPDATE purchase_orders SET inbound_deleted_at = NULL WHERE id = ?',
            (purchase_order_id,),
        )
    return conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()


def _validate_document_number(conn, document_no, purchase_order_id, exclude_id=0):
    if not document_no:
        return
    duplicate = conn.execute(
        'SELECT 1 FROM stock_inbounds WHERE document_no = ? AND id <> ? '
        'AND (? IS NULL OR purchase_order_id IS NOT ?) LIMIT 1',
        (document_no, exclude_id, purchase_order_id, purchase_order_id),
    ).fetchone()
    if duplicate:
        raise ValueError('入库单号已被其他单据使用')


def _existing_values(conn, inbound_id):
    row = conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()
    if not row:
        return None, None
    items = conn.execute('SELECT * FROM stock_inbound_items WHERE inbound_id = ? ORDER BY line_no', (inbound_id,)).fetchall()
    values = dict(row)
    values['_items'] = [dict(item) for item in items]
    return row, values


@stock_inbounds_bp.route('/stock-inbounds', methods=['GET'])
@require_any_admin_permission(*_INBOUND_READ_PERMISSIONS)
def list_stock_inbounds():
    receipt_type = request.args.get('type')
    status = request.args.get('status')
    business_type = _clean_text(request.args.get('businessType')).lower()
    settlement_type = request.args.get('settlementType')
    if business_type not in ('', 'purchase', 'production'):
        return jsonify({'success': False, 'message': '入库业务类型无效'}), 400
    with get_db() as conn:
        sql = 'SELECT * FROM stock_inbounds WHERE 1 = 1'
        params = []
        from utils.supplier_ledger import scope_sql
        scoped, scoped_params = scope_sql(alias='stock_inbounds')
        sql += scoped
        params.extend(scoped_params)
        if settlement_type:
            if settlement_type not in ('none', 'pending_supplier'):
                return jsonify({'success': False, 'message': '结算归属无效'}), 400
            sql += ' AND settlement_type = ? AND purchase_order_id IS NULL'
            params.append(settlement_type)
        if business_type == 'purchase':
            sql += """ AND (document_source = 'purchase-order'
                OR (document_source = 'other'
                    AND (settlement_type = 'pending_supplier' OR procurement_audited_at IS NOT NULL)))"""
        elif business_type == 'production':
            sql += " AND receipt_type = 'finished-product' AND document_source = 'production'"
        if receipt_type:
            sql += ' AND receipt_type = ?'
            params.append(_type(receipt_type))
        if status:
            sql += ' AND status = ?'
            params.append('rejected' if status == 'rejected' else _status(status))
        if not admin_permission_granted(_INBOUND_ENTRY_PERMISSION):
            sql += ' AND source_material_outbound_id IS NULL'
        sql += ' ORDER BY id DESC'
        rows = conn.execute(sql, params).fetchall()
        user = get_current_user()
        return jsonify([
            _serialize_document(conn, row) for row in rows if not _has_outbound_source(row)
            or all(can_access_scope(user, 'warehouse', warehouse_id) for warehouse_id in _inbound_warehouse_ids(conn, row))
        ])


@stock_inbounds_bp.route('/stock-inbounds/<int:inbound_id>', methods=['GET'])
@require_any_admin_permission(*_INBOUND_READ_PERMISSIONS)
def get_stock_inbound(inbound_id):
    with get_db() as conn:
        row = conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()
        if not row:
            return jsonify({'success': False, 'message': '入库单不存在'}), 404
        if not store_is_visible(conn, row['store_id']):
            return jsonify({'success': False, 'message': '所属门店已停用'}), 404
        try:
            _check_inbound_scope(conn, row)
        except FinanceError as exc:
            return jsonify({'success': False, 'message': str(exc)}), exc.status
        return jsonify(_serialize_document(conn, row, include_source_sheet=True))


@stock_inbounds_bp.route('/stock-inbounds', methods=['POST'])
@require_admin_permission('admin.inventory.stock_inbound.create')
def create_stock_inbound():
    data = request.get_json(silent=True) or {}
    requested_status = str(data.get('status') or 'draft').lower()
    try:
        if _is_audited(requested_status):
            return jsonify({'success': False, 'message': '请先保存待审核单据，再调用审核接口'}), 400
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                values = _document_values(conn, data)
                _check_purchase_execution_permission(values)
                should_post = values['status'] == 'draft' and bool(values['purchase_order_id'])
                replay, token = idempotent_result(conn, 'inbound:create', data)
                if replay:
                    check_scope(replay['stockIn']['storeId'], [
                        item['warehouseId'] for item in replay['stockIn']['items']
                    ])
                    return jsonify(replay)
                reason = _check_receipt_difference(conn, values, data) if should_post else None
                row = _document_insert(conn, values)
                if should_post:
                    if reason:
                        conn.execute('UPDATE stock_inbounds SET over_receipt_reason = ? WHERE id = ?', (reason, row['id']))
                    row, saved_values = _existing_values(conn, row['id'])
                    row = _post_saved_inbound(conn, row, saved_values)
                elif row['status'] == 'draft':
                    _notify_inbound_audit(conn, row, {item['warehouse_id'] for item in values['items']})
                message = '进货单保存成功，实收数量已入库' if should_post else '入库单保存成功'
                if is_independent_purchase(row) and row['status'] == 'draft':
                    message = '已提交采购审核'
                return jsonify(save_operation(conn, token, {
                    'success': True,
                    'message': message,
                    'stockIn': _serialize_document(conn, row), 'id': row['id'],
                })), 201
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        return jsonify({'success': False, 'message': '入库单保存失败', 'detail': str(exc)}), 500


@stock_inbounds_bp.route('/stock-inbounds/<int:inbound_id>', methods=['PUT'])
@require_admin_permission('admin.inventory.stock_inbound.edit')
def update_stock_inbound(inbound_id):
    data = request.get_json(silent=True) or {}
    requested_status = str(data.get('status') or '').lower()
    try:
        if _is_audited(requested_status):
            return jsonify({'success': False, 'message': '请通过审核接口变更审核状态'}), 400
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                old_row, old_values = _existing_values(conn, inbound_id)
                if not old_row:
                    return jsonify({'success': False, 'message': '入库单不存在'}), 404
                linked_production = _has_outbound_source(old_row)
                save_draft = False
                if linked_production:
                    _check_inbound_scope(conn, old_row, old_values['_items'])
                    save_draft = data.get('saveDraft', False)
                    if not isinstance(save_draft, bool):
                        raise ValueError('saveDraft 必须为布尔值')
                else:
                    check_scope(old_row['store_id'], [item['warehouse_id'] for item in old_values['_items']])
                _check_purchase_execution_permission(old_row)
                user_id = (get_current_user() or {}).get('id')
                operation = f'inbound:{inbound_id}:update' + (f':{user_id}' if linked_production else '')
                replay, token = idempotent_result(conn, operation, data)
                if replay:
                    return jsonify(replay)
                if linked_production:
                    _require_reviewed_outbound(conn, old_row)
                    _check_production_version(data, old_row)
                    if requested_status and requested_status != 'draft':
                        raise FinanceError('关联成品入库状态须通过流转操作变更', 409)
                    if not inbound_needs_completion(conn, old_row, old_values['_items']):
                        raise FinanceError('只有待补齐的成品入库单可以修改；待审核单据请先撤回或退回补齐', 409)
                payable_count = source_summary(conn, 'source_id', inbound_id)['payableCount']
                if old_row['procurement_audited_at'] or payable_count:
                    raise FinanceError('采购已审核或已确认应付的单据不可修改', 409)
                if _is_audited(old_row['status']):
                    return jsonify({'success': False, 'message': '已审核单据不可修改'}), 409
                if not linked_production:
                    check_version(data, old_row)
                values = _document_values(conn, data, existing=old_values,
                                          require_complete=linked_production and not save_draft)
                _check_purchase_execution_permission(values)
                if values.get('purchase_order_id') != old_row['purchase_order_id']:
                    raise ValueError('不能修改入库批次关联的采购订单')
                if is_independent_purchase(old_row) and not is_independent_purchase(values):
                    raise ValueError('独立采购入库须由采购人员审核，不能变更审核流程')
                should_post = values['status'] == 'draft' and bool(values['purchase_order_id'])
                reason = _check_receipt_difference(conn, values, data) if should_post else None
                now = _now()
                if linked_production and values['document_no'] != old_row['document_no']:
                    raise ValueError('关联成品入库单编号不可修改')
                document_no = old_row['document_no'] if old_row['purchase_order_id'] or old_row['purchase_review'] else values['document_no'] or old_row['document_no']
                _validate_document_number(conn, document_no, values.get('purchase_order_id'), inbound_id)
                conn.execute(
                    '''
                    UPDATE stock_inbounds SET document_no = ?, document_date = ?, receipt_type = ?,
                        store_id = ?, warehouse_id = ?, supplier_id = ?, purchase_order_id = ?, document_source = ?,
                        source_material_outbound_id = ?, workshop = ?, inspector = ?,
                        quality_no = ?, remark = ?, attachments = ?, status = ?, total_quantity = ?,
                        total_tax = ?, total_amount = ?, posted_at = NULL, updated_at = ?
                    WHERE id = ?
                    ''',
                    (
                        document_no, values['document_date'], values['receipt_type'], values['store_id'],
                        values['warehouse_id'], values['supplier_id'], values.get('purchase_order_id'), values['document_source'],
                        values.get('source_material_outbound_id'), values['workshop'], values['inspector'],
                        values['quality_no'], values['remark'], json.dumps(values['attachments'], ensure_ascii=False),
                        values['status'], values['total_quantity'], values['total_tax'], values['total_amount'],
                        now, inbound_id,
                    ),
                )
                conn.execute('DELETE FROM stock_inbound_items WHERE inbound_id = ?', (inbound_id,))
                conn.execute(
                    "UPDATE stock_inbounds SET settlement_type = ?, settlement_remark = ?, over_receipt_reason = ?, version = version + 1 WHERE id = ?",
                    (values['settlement_type'], values['settlement_remark'], reason, inbound_id),
                )
                if linked_production:
                    conn.execute('''
                        UPDATE stock_inbounds SET needs_completion = ?, zero_reason = ?,
                            draft_saved_by = ?, draft_saved_at = ?, submitted_by = ?, submitted_at = ?
                        WHERE id = ?
                    ''', (int(save_draft), values['zero_reason'], current_identity(), now,
                          None if save_draft else user_id, None if save_draft else now, inbound_id))
                _insert_items(conn, inbound_id, values['receipt_type'], values['items'])
                row = conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()
                if should_post:
                    row, saved_values = _existing_values(conn, inbound_id)
                    row = _post_saved_inbound(conn, row, saved_values)
                elif linked_production:
                    if save_draft:
                        if _inbound_warehouse_ids(conn, old_row, old_values['_items']) != _inbound_warehouse_ids(conn, row):
                            _complete_inbound_audit_notifications(conn, inbound_id)
                            _notify_production_completion(conn, row)
                    else:
                        record_event(conn, 'stock_inbound', inbound_id, 'submitted', version=row['version'])
                        _complete_inbound_audit_notifications(conn, inbound_id)
                        _notify_inbound_audit(conn, row, {item['warehouse_id'] for item in values['items']},
                                              event_version=f"submitted:{row['version']}")
                elif is_independent_purchase(row):
                    _complete_inbound_audit_notifications(conn, inbound_id)
                    if row['status'] == 'draft':
                        _notify_inbound_audit(conn, row, {item['warehouse_id'] for item in values['items']},
                                              event_version=f"edit:{row['version']}")
                return _finish_inbound_change(conn, row, save_operation(conn, token, {
                    'success': True,
                    'message': ('进货单保存成功，实收数量已入库' if should_post else
                                '共享草稿已暂存' if save_draft else '成品入库单已提交审核' if linked_production
                                else '入库单更新成功'),
                    'stockIn': _serialize_document(conn, row, include_source_sheet=linked_production),
                }))
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        return jsonify({'success': False, 'message': '入库单更新失败', 'detail': str(exc)}), 500


def _reopen_production_submission(inbound_id, *, returned):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'success': False, 'message': '请提交单据版本和操作参数'}), 400
    action = 'returned' if returned else 'submission-withdrawn'
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                row, values = _existing_values(conn, inbound_id)
                if not row:
                    raise FinanceError('入库单不存在', 404)
                _check_inbound_scope(conn, row, values['_items'])
                user_id = (get_current_user() or {}).get('id')
                replay, token = idempotent_result(conn, f'inbound:{inbound_id}:{action}:{user_id}', data)
                if replay:
                    return jsonify(replay)
                if not _has_outbound_source(row) or row['status'] != 'draft' or inbound_needs_completion(conn, row, values['_items']):
                    raise FinanceError('只有待审核的关联成品入库单可以撤回或退回', 409)
                _require_reviewed_outbound(conn, row)
                if not returned and (row['submitted_by'] is None or row['submitted_by'] != user_id):
                    raise FinanceError('只有提交人可以撤回，其他人员请联系审核人退回', 403)
                _check_production_version(data, row)
                reason = _production_reason(data.get('reason')) if returned else ''
                if returned and not reason:
                    raise ValueError('请填写退回原因')
                conn.execute('''
                    UPDATE stock_inbounds SET needs_completion = 1, submitted_by = NULL, submitted_at = NULL,
                           updated_at = ?, version = version + 1 WHERE id = ?
                ''', (_now(), inbound_id))
                updated, _ = _existing_values(conn, inbound_id)
                record_event(conn, 'stock_inbound', inbound_id, action, reason=reason, version=updated['version'])
                _complete_inbound_audit_notifications(conn, inbound_id)
                _notify_production_completion(conn, updated)
                return _finish_inbound_change(conn, updated, save_operation(conn, token, {
                    'success': True, 'message': '已退回补齐' if returned else '已撤回提交',
                    'stockIn': _serialize_document(conn, updated, include_source_sheet=True),
                }))
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception:
        current_app.logger.exception('Failed to reopen production receipt %s', inbound_id)
        return jsonify({'success': False, 'message': '恢复待补齐失败，请稍后重试'}), 500


@stock_inbounds_bp.route('/stock-inbounds/<int:inbound_id>/withdraw-submission', methods=['POST'])
@require_admin_permission('admin.inventory.stock_inbound.edit')
def withdraw_stock_inbound_submission(inbound_id):
    return _reopen_production_submission(inbound_id, returned=False)


@stock_inbounds_bp.route('/stock-inbounds/<int:inbound_id>/return-for-completion', methods=['POST'])
@require_admin_permission(ADMIN_AUDIT_NOTIFICATION_PERMISSIONS['stock_inbound'])
def return_stock_inbound_for_completion(inbound_id):
    return _reopen_production_submission(inbound_id, returned=True)


@stock_inbounds_bp.route('/stock-inbounds/<int:inbound_id>', methods=['DELETE'])
@require_any_admin_permission('admin.inventory.stock_inbound.cancel', 'admin.inventory.stock_inbound.delete')
def cancel_stock_inbound(inbound_id):
    data = request.get_json(silent=True) or {}
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                row = conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()
                if not row:
                    return jsonify({'success': False, 'message': '入库单不存在'}), 404
                _check_inbound_scope(conn, row)
                if _has_outbound_source(row):
                    raise FinanceError('关联成品入库单不能单独作废或删除；请在原材料出库反审核后重审调整', 409)
                check_version(data, row)
                if _is_audited(row['status']):
                    return jsonify({'success': False, 'message': '已审核单据不能直接删除，请先反审核'}), 409
                if row['status'] == 'cancelled':
                    if not admin_permission_granted('admin.inventory.stock_inbound.delete'):
                        return jsonify({'success': False, 'message': '没有删除入库单的权限'}), 403
                    _complete_inbound_audit_notifications(conn, inbound_id)
                    conn.execute('DELETE FROM stock_inbound_items WHERE inbound_id = ?', (inbound_id,))
                    conn.execute('DELETE FROM stock_inbounds WHERE id = ?', (inbound_id,))
                    return jsonify({'success': True, 'message': '已红冲入库单已删除', 'deleted': True})
                if not admin_permission_granted('admin.inventory.stock_inbound.cancel'):
                    return jsonify({'success': False, 'message': '没有作废入库单的权限'}), 403
                conn.execute(
                    "UPDATE stock_inbounds SET status = 'cancelled', version = version + 1, updated_at = ? WHERE id = ?",
                    (_now(), inbound_id),
                )
                _complete_inbound_audit_notifications(conn, inbound_id)
                return jsonify({'success': True, 'message': '入库单已作废'})
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        return jsonify({'success': False, 'message': '入库单作废失败', 'detail': str(exc)}), 500


@stock_inbounds_bp.route('/purchase-inbounds/bulk-delete', methods=['POST'])
@require_any_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS['delete'], 'admin.inventory.stock_inbound.delete')
def delete_purchase_inbounds():
    data = request.get_json(silent=True) or {}
    try:
        selections = {}
        for field in ('purchaseApplicationIds', 'purchaseOrderIds', 'inboundIds'):
            raw_ids = data.get(field, [])
            if not isinstance(raw_ids, list) or len(raw_ids) > 500:
                raise ValueError('删除 ID 必须是最多 500 项的数组')
            ids = {_required_int(value, '删除 ID') for value in raw_ids}
            if any(value <= 0 for value in ids):
                raise ValueError('删除 ID 必须为正整数')
            selections[field] = ids
        application_ids = selections['purchaseApplicationIds']
        order_ids = selections['purchaseOrderIds']
        inbound_ids = selections['inboundIds']
        if (application_ids or order_ids) and not admin_permission_granted(ADMIN_PURCHASE_ORDER_PERMISSIONS['delete']):
            return jsonify({'success': False, 'message': '没有删除采购申请的权限'}), 403
        if inbound_ids and not admin_permission_granted('admin.inventory.stock_inbound.delete'):
            return jsonify({'success': False, 'message': '没有删除入库单的权限'}), 403
        if not application_ids and not order_ids and not inbound_ids:
            raise ValueError('请先勾选需要删除的入库记录')
        if application_ids.intersection(order_ids):
            raise ValueError('采购申请不能重复提交删除')
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                applications = []
                if application_ids:
                    placeholders = ','.join('?' for _ in application_ids)
                    applications = conn.execute(
                        f"SELECT * FROM purchase_orders WHERE id IN ({placeholders})",
                        tuple(application_ids),
                    ).fetchall()
                    if len(applications) != len(application_ids):
                        raise ValueError('部分采购申请不存在，请刷新列表')
                    if any(
                        row['source_type'] != 'inbound-application'
                        or row['status'] not in ('draft', 'pending')
                        for row in applications
                    ):
                        raise FinanceError('只有草稿或待审核采购申请可以删除', 409)
                    for row in applications:
                        check_scope(row['store_id'])
                    for order_id in application_ids:
                        from utils.purchase_invoice_orders import order_has_invoices
                        if order_has_invoices(conn, order_id):
                            raise FinanceError('采购申请有发票记录，不能删除', 409)
                        if conn.execute(
                            'SELECT 1 FROM stock_inbounds WHERE purchase_order_id = ? LIMIT 1',
                            (order_id,),
                        ).fetchone():
                            raise FinanceError('采购申请已关联入库，不能删除', 409)
                orders = []
                if order_ids:
                    placeholders = ','.join('?' for _ in order_ids)
                    orders = conn.execute(
                        f'SELECT * FROM purchase_orders WHERE id IN ({placeholders})',
                        tuple(order_ids),
                    ).fetchall()
                    if len(orders) != len(order_ids):
                        raise ValueError('部分采购订单不存在，请刷新列表')
                    if any(order['status'] in ('confirmed', 'approved', 'partial', 'completed') for order in orders):
                        raise FinanceError('采购审核通过的采购订单入库不能删除', 409)
                    for order in orders:
                        check_scope(order['store_id'])
                    inbound_ids.update(row['id'] for row in conn.execute(
                        f'SELECT id FROM stock_inbounds WHERE purchase_order_id IN ({placeholders})',
                        tuple(order_ids),
                    ).fetchall())
                rows = []
                if inbound_ids:
                    if not admin_permission_granted('admin.inventory.stock_inbound.delete'):
                        return jsonify({'success': False, 'message': '没有删除入库单的权限'}), 403
                    placeholders = ','.join('?' for _ in inbound_ids)
                    rows = conn.execute(
                        f'SELECT * FROM stock_inbounds WHERE id IN ({placeholders}) ORDER BY id DESC',
                        tuple(inbound_ids),
                    ).fetchall()
                    if len(rows) != len(inbound_ids):
                        raise ValueError('部分入库记录不存在，请刷新列表')
                    if any(row['document_source'] == 'production' for row in rows):
                        raise ValueError('不能通过采购页面删除生产入库记录')
                    if any(row['procurement_audited_at'] for row in rows):
                        raise FinanceError('采购审核通过的入库单不能删除', 409)
                    if any(row['purchase_order_id'] and row['purchase_order_id'] not in order_ids for row in rows):
                        raise ValueError('关联采购订单的入库记录必须按采购单整组删除')
                    if any(_is_audited(row['status']) for row in rows) and not admin_permission_granted('admin.inventory.stock_inbound.reverse_audit'):
                        return jsonify({'success': False, 'message': '删除已审核入库需要入库反审核权限'}), 403
                for row in rows:
                    _check_inbound_scope(conn, row)
                    if _is_audited(row['status']):
                        items = [dict(item) for item in conn.execute(
                            'SELECT * FROM stock_inbound_items WHERE inbound_id = ?', (row['id'],)
                        ).fetchall()]
                        reverse_inbound_payables(conn, row)
                        _reverse_posted_items(conn, row)
                        _update_purchase_receipts(conn, row['purchase_order_id'], items, direction=-1)
                    _complete_inbound_audit_notifications(conn, row['id'])
                    conn.execute('DELETE FROM stock_inbound_items WHERE inbound_id = ?', (row['id'],))
                    conn.execute('DELETE FROM stock_inbounds WHERE id = ?', (row['id'],))
                for order in applications:
                    complete_audit_notifications(conn, 'purchase_order', order['id'])
                    conn.execute('DELETE FROM purchase_order_items WHERE order_id = ?', (order['id'],))
                    conn.execute('DELETE FROM purchase_orders WHERE id = ?', (order['id'],))
                for order in orders:
                    conn.execute(
                        'UPDATE purchase_orders SET inbound_deleted_at = ?, updated_at = ? WHERE id = ?',
                        (_now(), _now(), order['id']),
                    )
                return jsonify({
                    'success': True, 'message': '所选采购入库记录已删除',
                    'deletedCount': len(rows) + len(applications),
                })
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 409
    except Exception as exc:
        return jsonify({'success': False, 'message': '删除失败', 'detail': str(exc)}), 500


@stock_inbounds_bp.route('/stock-inbounds/<int:inbound_id>/restart', methods=['POST'])
@require_admin_permission('admin.inventory.stock_inbound.restart')
def restart_stock_inbound(inbound_id):
    """将已红冲且未写库存的单据重新置为待审核。"""
    data = request.get_json(silent=True) or {}
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                row = conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()
                if not row:
                    return jsonify({'success': False, 'message': '入库单不存在'}), 404
                _check_inbound_scope(conn, row)
                if _has_outbound_source(row):
                    raise FinanceError('关联成品入库单不能单独重新启用；请重新审核来源原材料出库单', 409)
                check_version(data, row)
                if row['status'] != 'cancelled':
                    return jsonify({'success': False, 'message': '只有已红冲单据可以重新启用'}), 409
                now = _now()
                conn.execute(
                    "UPDATE stock_inbounds SET status = 'draft', version = version + 1, updated_at = ? WHERE id = ?",
                    (now, inbound_id),
                )
                updated = conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()
                _notify_inbound_audit(
                    conn, updated,
                    {item['warehouse_id'] or updated['warehouse_id'] for item in conn.execute(
                        'SELECT warehouse_id FROM stock_inbound_items WHERE inbound_id = ?', (inbound_id,),
                    )},
                    event_version=f"restart:{now}",
                )
                return jsonify({
                    'success': True,
                    'message': '入库单已重新启用',
                    'stockIn': _serialize_document(conn, updated),
                })
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        return jsonify({'success': False, 'message': '入库单重新启用失败', 'detail': str(exc)}), 500


@stock_inbounds_bp.route('/stock-inbounds/<int:inbound_id>/audit', methods=['POST'])
@require_admin_permission(ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["stock_inbound"])
def audit_stock_inbound(inbound_id):
    """审核待审核入库单，并在同一事务内写入库存余额和流水。"""
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                row, values = _existing_values(conn, inbound_id)
                if not row:
                    return jsonify({'success': False, 'message': '入库单不存在'}), 404
                _check_inbound_scope(conn, row)
                data = request.get_json(silent=True) or {}
                if row['purchase_order_id']:
                    raise FinanceError('关联采购订单的入库已在保存时自动入账，无需重复审核', 409)
                if is_independent_purchase(row):
                    raise FinanceError('请在采购订单中审核独立入库单', 409)
                if _has_outbound_source(row) and not _is_audited(row['status']):
                    _require_reviewed_outbound(conn, row, for_post=True)
                    if inbound_needs_completion(conn, row, values['_items']):
                        raise FinanceError('请先在「库存 → 产成品入库」补齐成品入库单并提交审核', 409)
                replay, token = idempotent_result(conn, f'inbound:{inbound_id}:audit', data)
                if replay:
                    return jsonify(replay)
                if _is_audited(row['status']):
                    return jsonify(save_operation(conn, token, {'success': True, 'stockIn': _serialize_document(conn, row)}))
                (_check_production_version if _has_outbound_source(row) else check_version)(data, row)
                audited_row = _post_saved_inbound(conn, row, values)
                return _finish_inbound_change(conn, audited_row, save_operation(conn, token, {
                    'success': True,
                    'message': ('零入库单审核成功，库存未变动'
                                if _is_confirmed_zero_inbound(audited_row, values['_items'])
                                else '入库单审核成功，库存已更新'),
                    'stockIn': _serialize_document(conn, audited_row, include_source_sheet=_has_outbound_source(audited_row)),
                }))
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        return jsonify({'success': False, 'message': '入库单审核失败', 'detail': str(exc)}), 500


@stock_inbounds_bp.route('/stock-inbounds/<int:inbound_id>/audit', methods=['DELETE'])
@require_admin_permission('admin.inventory.stock_inbound.reverse_audit')
def reverse_audit_stock_inbound(inbound_id):
    """反审核入库单，并回退该单据此前写入的库存流水。"""
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                row = conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()
                if not row:
                    return jsonify({'success': False, 'message': '入库单不存在'}), 404
                _check_inbound_scope(conn, row)
                data = request.get_json(silent=True) or {}
                if row['purchase_order_id']:
                    raise FinanceError('关联采购订单的入库不使用库存记录反审核', 409)
                if row['procurement_audited_at']:
                    raise FinanceError('采购已审核的入库不使用库存记录反审核', 409)
                replay, token = idempotent_result(conn, f'inbound:{inbound_id}:reverse', data)
                if replay:
                    return jsonify(replay)
                if not _is_audited(row['status']):
                    if row['status'] == 'draft' and row['reversed_at']:
                        return jsonify(save_operation(conn, token, {'success': True, 'stockIn': _serialize_document(conn, row)}))
                    return jsonify({'success': False, 'message': '当前单据未审核'}), 409
                linked_production = _has_outbound_source(row)
                (_check_production_version if linked_production else check_version)(data, row)
                item_rows = conn.execute(
                    'SELECT * FROM stock_inbound_items WHERE inbound_id = ? ORDER BY line_no, id',
                    (inbound_id,),
                ).fetchall()
                zero_production = False
                reason = ''
                if linked_production:
                    _require_reviewed_outbound(conn, row)
                    zero_production, reason = _reverse_production_items(conn, row, item_rows, data)
                else:
                    _reverse_posted_items(conn, row)
                reverse_inbound_payables(conn, row)
                if not row['purchase_order_id']:
                    conn.execute(
                        """UPDATE stock_inbound_items SET supplier_id = NULL,
                           supplier_assignment_status = CASE WHEN ? = 'pending_supplier' THEN 'pending' ELSE 'not_required' END,
                           supplier_assigned_by = NULL, supplier_assigned_at = NULL WHERE inbound_id = ?""",
                        (row['settlement_type'], inbound_id),
                    )
                _update_purchase_receipts(conn, row['purchase_order_id'], [dict(item) for item in item_rows], direction=-1)
                now = _now()
                conn.execute(
                    "UPDATE stock_inbounds SET status = 'draft', posted_at = NULL, updated_at = ?, reversed_at = ?, version = version + 1 WHERE id = ?",
                    (now, now, inbound_id),
                )
                if linked_production:
                    conn.execute('''
                        UPDATE stock_inbounds SET needs_completion = 1, submitted_by = NULL, submitted_at = NULL,
                            audited_by = '' WHERE id = ?
                    ''', (inbound_id,))
                    record_event(
                        conn, 'stock_inbound', inbound_id, 'reversed', version=row['version'] + 1,
                        reason=reason or (row['zero_reason'] if zero_production else ''),
                        snapshot={'document': dict(row), 'items': [dict(item) for item in item_rows],
                                  'forcedNegativeStock': bool(data.get('forceNegativeStock')), 'zeroProduction': zero_production},
                    )
                updated = conn.execute('SELECT * FROM stock_inbounds WHERE id = ?', (inbound_id,)).fetchone()
                _complete_inbound_audit_notifications(conn, inbound_id)
                if linked_production:
                    _notify_production_completion(conn, updated)
                else:
                    _notify_inbound_audit(
                        conn, updated, {item['warehouse_id'] or row['warehouse_id'] for item in item_rows},
                        event_version=f"reverse:{now}",
                    )
                return _finish_inbound_change(conn, updated, save_operation(conn, token, {
                    'success': True,
                    'message': '零入库单已反审核，库存未变动' if zero_production else '入库单已反审核，库存已回退',
                    'stockIn': _serialize_document(conn, updated, include_source_sheet=linked_production),
                }))
    except NegativeStockConfirmation as exc:
        return jsonify({'success': False, 'message': str(exc), 'code': 'NEGATIVE_STOCK_CONFIRMATION_REQUIRED',
                        'shortages': exc.shortages, 'confirmation': exc.confirmation}), exc.status
    except FinanceError as exc:
        return jsonify({'success': False, 'message': str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 409
    except Exception as exc:
        return jsonify({'success': False, 'message': '入库单反审核失败', 'detail': str(exc)}), 500


@stock_inbounds_bp.route('/stock-balances', methods=['GET'])
@require_any_permission(*_STOCK_READ_PERMISSIONS)
def list_stock_balances():
    try:
        return jsonify(read_stock_balances(request.args.get('type'), **stock_read_filters()))
    except ValueError as exc:
        return jsonify(success=False, message=str(exc)), 400


def stock_read_filters(*, active_only=None):
    return {
        'user': get_current_user(),
        'store_id': request.args.get('storeId', type=int),
        'warehouse_id': request.args.get('warehouseId', type=int),
        'active_only': active_stores_only() if active_only is None else active_only,
    }


def read_stock_balances(receipt_type=None, *, active_only=False, user=None, store_id=None, warehouse_id=None):
    """Aggregate posted and reserved quantities using one inventory snapshot."""
    with get_db() as conn:
        merged = attribute_stock_merged(conn)
        sql = '''
            WITH inbound_costs AS (
                SELECT product_type, product_id, COALESCE(variant_id, 0) AS variant_id,
                       warehouse_id, store_id, bin_code, batch_no,
                       SUM(
                           COALESCE(unit_price, 0) * CASE movement_type WHEN 'in' THEN quantity ELSE -quantity END
                       ) AS priced_amount,
                       SUM(CASE movement_type WHEN 'in' THEN quantity ELSE -quantity END) AS inbound_quantity
                FROM stock_movements AS movement
                WHERE ((movement_type = 'in' AND source_type NOT IN (
                            ?, 'warehouse_transfer_reversal', 'stocktake_reversal', 'material_outbound_reversal'))
                    OR (movement_type = 'out' AND source_type IN ('warehouse_transfer_reversal', 'stocktake_reversal')))
                    AND NOT EXISTS (SELECT 1 FROM stock_movements AS reversal WHERE reversal.reversal_of_movement_id = movement.id)
                GROUP BY product_type, product_id, COALESCE(variant_id, 0),
                         warehouse_id, store_id, bin_code, batch_no
            ),
            valued_balances AS (
                SELECT balance.product_type, balance.product_id, COALESCE(balance.variant_id, 0) AS variant_id,
                       balance.warehouse_id, balance.store_id,
                       balance.quantity, balance.updated_at,
                       COALESCE(
                           costs.priced_amount / NULLIF(costs.inbound_quantity, 0),
                           0
                       ) AS average_unit_cost
                FROM stock_balances AS balance
                LEFT JOIN inbound_costs AS costs
                  ON costs.product_type = balance.product_type
                 AND costs.product_id = balance.product_id
                 AND costs.variant_id = COALESCE(balance.variant_id, 0)
                 AND costs.warehouse_id = balance.warehouse_id
                 AND costs.store_id = balance.store_id
                 AND costs.bin_code = balance.bin_code
                 AND costs.batch_no = balance.batch_no
            ),
            warehouse_totals AS (
                SELECT product_type, product_id, variant_id, warehouse_id, store_id, SUM(quantity) AS quantity,
                       CASE WHEN ABS(SUM(quantity)) > 0.0000001
                            THEN SUM(quantity * average_unit_cost) / SUM(quantity)
                            ELSE 0 END AS average_unit_cost,
                       SUM(quantity * average_unit_cost) AS inventory_amount, MAX(updated_at) AS updated_at
                FROM valued_balances
                GROUP BY product_type, product_id, variant_id, warehouse_id, store_id
            ),
            reservations AS (
                SELECT product_id, COALESCE(variant_id, 0) AS variant_id, store_id, warehouse_id,
                       SUM(quantity) AS reserved_quantity
                FROM sales_stock_reservations
                GROUP BY product_id, COALESCE(variant_id, 0), store_id, warehouse_id
            ),
            stock_locations AS (
                SELECT product_type, product_id, variant_id, warehouse_id, store_id FROM warehouse_totals
                UNION
                SELECT 'finished-product', product_id, variant_id, warehouse_id, store_id FROM reservations
            )
            SELECT l.*, COALESCE(b.quantity, 0) AS quantity, b.average_unit_cost,
                   b.inventory_amount, b.updated_at, COALESCE(r.reserved_quantity, 0) AS reserved_quantity,
                   COALESCE(b.quantity, 0) - COALESCE(r.reserved_quantity, 0) AS available_quantity
            FROM stock_locations l
            LEFT JOIN warehouse_totals b ON b.product_type = l.product_type
                AND b.product_id = l.product_id AND b.variant_id = l.variant_id
                AND b.store_id = l.store_id AND b.warehouse_id = l.warehouse_id
            LEFT JOIN reservations r ON l.product_type = 'finished-product'
                AND r.product_id = l.product_id AND r.variant_id = l.variant_id
                AND r.store_id = l.store_id AND r.warehouse_id = l.warehouse_id
            LEFT JOIN warehouses w ON w.id = l.warehouse_id
            LEFT JOIN stores s ON s.id = w.store_id
            WHERE (l.product_type <> 'finished-product' OR (s.id > 0 AND w.id > 0 AND s.id = l.store_id))
        '''
        if merged:
            sql = sql.replace(
                'balance.product_id, COALESCE(balance.variant_id, 0) AS variant_id',
                'balance.product_id, 0 AS variant_id',
            ).replace(
                'SELECT product_id, COALESCE(variant_id, 0) AS variant_id, store_id, warehouse_id,',
                'SELECT product_id, 0 AS variant_id, store_id, warehouse_id,',
            ).replace(
                'GROUP BY product_id, COALESCE(variant_id, 0), store_id, warehouse_id',
                'GROUP BY product_id, store_id, warehouse_id',
            )
        params = [REVERSAL_SOURCE]
        if active_only:
            sql += active_store_sql('COALESCE(NULLIF(l.store_id, 0), w.store_id)')
        if receipt_type:
            sql += ' AND l.product_type = ?'
            params.append(_type(receipt_type))
        if store_id is not None:
            sql += ' AND l.store_id = ?'
            params.append(store_id)
        if warehouse_id is not None:
            sql += ' AND l.warehouse_id = ?'
            params.append(warehouse_id)
        sql += ' ORDER BY l.product_id, l.store_id, l.warehouse_id'
        rows = conn.execute(sql, params).fetchall()
        product_variants = {}
        for table, product_type_name in (('products', 'finished-product'), ('raw_material_products', 'raw-material')):
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                continue
            for product in conn.execute(f'SELECT id, attribute_combinations FROM {table}'):
                try:
                    combinations = json.loads(product['attribute_combinations'] or '[]')
                except (TypeError, ValueError):
                    combinations = []
                if isinstance(combinations, list):
                    product_variants[(product_type_name, product['id'])] = {
                        _stored_variant_id(combo.get('id')): combo.get('name') or ''
                        for combo in combinations
                        if isinstance(combo, dict) and _stored_variant_id(combo.get('id'))
                    }
        result = [
            {
                'productType': row['product_type'],
                'productId': row['product_id'],
                'variantId': row['variant_id'] or 0,
                'attributeStockMerged': merged,
                'variantName': product_variants.get((row['product_type'], row['product_id']), {}).get(row['variant_id'] or 0, ''),
                'warehouseId': row['warehouse_id'],
                'storeId': row['store_id'],
                'quantity': round(row['quantity'], 7),
                'reservedQuantity': round(row['reserved_quantity'], 7),
                'availableQuantity': round(row['available_quantity'], 7),
                'averageUnitCost': round(row['average_unit_cost'] or 0, 6),
                'inventoryAmount': round(row['inventory_amount'] or 0, 2),
                'updatedAt': row['updated_at'],
            }
            for row in rows if user is None or (
                can_access_scope(user, 'store', row['store_id'])
                and can_access_scope(user, 'warehouse', row['warehouse_id'])
            )
        ]
        return result


def read_finished_inventory(*, user, active_only=False, store_id=None, warehouse_id=None, balances=None):
    """Product catalog with scoped stock and thresholds for forms and alerts."""
    if balances is None:
        balances = read_stock_balances('finished-product', user=user, active_only=active_only,
                                       store_id=store_id, warehouse_id=warehouse_id)
    by_product = defaultdict(list)
    by_variant = defaultdict(list)
    for balance in balances:
        if balance['productType'] == 'finished-product':
            by_product[balance['productId']].append(balance)
            by_variant[(balance['productId'], balance.get('variantId') or 0)].append(balance)

    with get_db() as conn:
        merged = attribute_stock_merged(conn)
        stores = {row['id'] for row in conn.execute(
            'SELECT id FROM stores' + (" WHERE status = 'active'" if active_only else '')
        ) if can_access_scope(user, 'store', row['id'])}
        warehouse_stores = {row['id']: row['store_id'] for row in conn.execute('SELECT id, store_id FROM warehouses')}

    all_stores = can_access_scope(user, 'store', None)
    data = read_products()
    result = []
    for product in data['products']:
        warehouse = product['warehouseId']
        default_store = warehouse_stores.get(warehouse)
        assigned_stores = {str(value) for value in (product['storeIds'] or [])}
        if default_store is not None:
            assigned_stores.add(str(default_store))
        store_matches = any(str(value) in assigned_stores for value in stores)
        if store_id is not None:
            store_matches = store_id in stores and str(store_id) in assigned_stores
        elif not assigned_stores:
            store_matches = all_stores or bool(stores)
        warehouse_matches = can_access_scope(user, 'warehouse', warehouse) or warehouse is None
        if warehouse_id is not None:
            warehouse_matches = warehouse_matches and warehouse == warehouse_id
        rows = by_product[product['id']]
        if not rows and not (store_matches and warehouse_matches):
            continue

        thresholds = data['inventory'].get(str(product['id']), {})
        on_hand = round(sum(row['quantity'] for row in rows), 7)
        reserved = round(sum(row['reservedQuantity'] for row in rows), 7)
        available = round(sum(row['availableQuantity'] for row in rows), 7)
        combinations = []
        for combination in product.get('attributeCombinations') or []:
            if not isinstance(combination, dict):
                continue
            variant_id = _stored_variant_id(combination.get('id'))
            variant_rows = rows if merged else by_variant[(product['id'], variant_id)]
            combinations.append({
                **combination,
                'stock': round(sum(row['quantity'] for row in variant_rows), 7),
                'onHandQuantity': round(sum(row['quantity'] for row in variant_rows), 7),
                'reservedQuantity': round(sum(row['reservedQuantity'] for row in variant_rows), 7),
                'availableQuantity': round(sum(row['availableQuantity'] for row in variant_rows), 7),
                'stockByWarehouse': variant_rows,
            })
        result.append({
            **product,
            'attributeStockMerged': merged,
            'attributeCombinations': combinations,
            'stock': on_hand,   # Legacy response field stays a physical stock number.
            'onHandQuantity': on_hand,
            'reservedQuantity': reserved,
            'availableQuantity': available,
            'stockByWarehouse': rows,
            'stockByVariant': combinations,
            'minStock': thresholds.get('minStock') or 0,
            'maxStock': thresholds.get('maxStock') or 0,
            'inventoryUpdatedAt': max((row['updatedAt'] or '' for row in rows), default=''),
        })
    return result


@stock_inbounds_bp.route('/stock-movements', methods=['GET'])
@require_any_permission(*_STOCK_READ_PERMISSIONS)
def list_stock_movements():
    """Page documents and reconstruct balances in business-date order."""
    try:
        product_type = _type(request.args.get('type') or 'raw-material')
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400

    product_id = request.args.get('productId', type=int)
    variant_id = request.args.get('variantId', type=int)
    warehouse_id = request.args.get('warehouseId', type=int)
    store_id = request.args.get('storeId', type=int)
    limit = request.args.get('limit', default=200, type=int)
    limit = min(max(limit or 200, 1), 500)
    paginated = 'page' in request.args or 'pageSize' in request.args
    page = request.args.get('page', type=int) if 'page' in request.args else 1
    page_size = request.args.get('pageSize', type=int) if 'pageSize' in request.args else 20
    movement_type = request.args.get('movementType', 'all')
    sort_direction = request.args.get('sortDirection', 'desc')
    keyword = request.args.get('keyword', '').strip().lower()

    if (page is None or not 1 <= page <= 1000000000
            or page_size not in (20, 30, 50)
            or movement_type not in ('all', 'in', 'out', 'produced')
            or sort_direction not in ('asc', 'desc')):
        return jsonify({'success': False, 'message': '库存流水分页或筛选参数无效'}), 400

    if product_id is None:
        return jsonify({'success': False, 'message': '请提供商品或物料 ID'}), 400

    with get_db() as conn:
        # Reconcile with current stock, including any opening stock without a
        # movement. Calculate balances on grouped documents in business order
        # before search/pagination; posting IDs only break ties within a source.
        # Orders default to UTC CURRENT_TIMESTAMP; other documents store local
        # creation times, so normalize orders before comparing same-day sources.
        merged = attribute_stock_merged(conn)
        outbound_columns = {column['name'] for column in conn.execute('PRAGMA table_info(material_outbounds)')}
        inbound_item_columns = {column['name'] for column in conn.execute('PRAGMA table_info(stock_inbound_items)')}
        movement_columns = {column['name'] for column in conn.execute('PRAGMA table_info(stock_movements)')}
        active_movement = ('''NOT EXISTS (SELECT 1 FROM stock_movements AS reversal
                                  WHERE reversal.reversal_of_movement_id = movement.id)'''
                           if 'reversal_of_movement_id' in movement_columns else '1')
        if {'status', 'finished_inbound_id', 'finished_linked'}.issubset(outbound_columns) and {'status'}.issubset(
            {column['name'] for column in conn.execute('PRAGMA table_info(stock_inbounds)')}
        ) and {'received_qty', 'inbound_id'}.issubset(inbound_item_columns):
            produced_quantity_expression = f"""CASE WHEN movement.movement_type = 'out' AND {active_movement}
                AND outbound.status = 'reviewed'
                AND outbound.finished_linked = 1
                AND production_inbound.status IN ('reviewed', 'posted')
                THEN COALESCE(production_quantity.quantity, 0) ELSE 0 END"""
            production_quantity_join = """
                LEFT JOIN stock_inbounds AS production_inbound
                  ON production_inbound.id = outbound.finished_inbound_id
                LEFT JOIN (
                    SELECT inbound_id, SUM(COALESCE(received_qty, 0)) AS quantity
                    FROM stock_inbound_items GROUP BY inbound_id
                ) AS production_quantity
                  ON production_quantity.inbound_id = production_inbound.id"""
        else:
            # Tiny legacy/test schemas do not always contain inbound status;
            # retain their old declared quantity behavior in that environment.
            produced_quantity_expression = f"CASE WHEN movement.movement_type = 'out' AND {active_movement} THEN outbound.produced_quantity END"
            production_quantity_join = ''
        transfer_columns = {column['name'] for column in conn.execute('PRAGMA table_info(warehouse_transfers)')}
        stocktake_columns = {column['name'] for column in conn.execute('PRAGMA table_info(inventory_stocktakes)')}
        transfer_document_date = (
            "CASE WHEN movement.source_type = 'warehouse_transfer' THEN NULLIF(warehouse_transfer.document_date, '') END"
            if transfer_columns else "NULL"
        )
        transfer_created_at = (
            "CASE WHEN movement.source_type = 'warehouse_transfer' THEN NULLIF(warehouse_transfer.created_at, '') END"
            if transfer_columns else "NULL"
        )
        transfer_remark = "warehouse_transfer.remark" if transfer_columns else "NULL"
        transfer_deleted = (
            "CASE WHEN warehouse_transfer.deleted_at IS NOT NULL THEN 1 ELSE 0 END"
            if 'deleted_at' in transfer_columns else "0"
        )
        transfer_join = """LEFT JOIN warehouse_transfers AS warehouse_transfer
                  ON movement.source_type IN ('warehouse_transfer', 'warehouse_transfer_reversal')
                 AND warehouse_transfer.id = movement.source_document_id
                 AND warehouse_transfer.document_no = movement.source_document_no""" if transfer_columns else ""
        stocktake_document_date = (
            "CASE WHEN movement.source_type = 'stocktake' THEN NULLIF(inventory_stocktake.document_date, '') END"
            if stocktake_columns else "NULL"
        )
        stocktake_created_at = (
            "CASE WHEN movement.source_type = 'stocktake' THEN NULLIF(inventory_stocktake.created_at, '') END"
            if stocktake_columns else "NULL"
        )
        stocktake_remark = "inventory_stocktake.remark" if stocktake_columns else "NULL"
        stocktake_deleted = (
            "CASE WHEN inventory_stocktake.deleted_at IS NOT NULL THEN 1 ELSE 0 END"
            if 'deleted_at' in stocktake_columns else "0"
        )
        stocktake_join = """LEFT JOIN inventory_stocktakes AS inventory_stocktake
                  ON movement.source_type IN ('stocktake', 'stocktake_reversal')
                 AND inventory_stocktake.id = movement.source_document_id
                 AND inventory_stocktake.document_no = movement.source_document_no""" if stocktake_columns else ""
        sql = f'''
            WITH movement_history AS (
                SELECT movement.*,
                       CASE
                           WHEN movement.source_type = 'legacy' AND outbound.id IS NOT NULL THEN 'material_outbound'
                           WHEN movement.source_type = 'legacy' AND inbound.id IS NOT NULL THEN 'stock_inbound'
                           ELSE movement.source_type
                       END AS lifecycle_source,
                       COALESCE({transfer_document_date}, {stocktake_document_date},
                                NULLIF(inbound.document_date, ''), NULLIF(outbound.document_date, ''),
                                NULLIF(sales_order.date, ''), NULLIF(sales_return.return_date, ''),
                                NULLIF(purchase_return.business_date, ''),
                                {transfer_created_at}, {stocktake_created_at},
                                NULLIF(inbound.created_at, ''), NULLIF(outbound.created_at, ''),
                                datetime(NULLIF(sales_order.created_at, ''), 'localtime'),
                                NULLIF(sales_return.created_at, ''),
                                NULLIF(purchase_return.created_at, ''), movement.created_at) AS document_date,
                       COALESCE({transfer_created_at}, {stocktake_created_at},
                                NULLIF(inbound.created_at, ''), NULLIF(outbound.created_at, ''),
                                datetime(NULLIF(sales_order.created_at, ''), 'localtime'),
                                NULLIF(sales_return.created_at, ''),
                                NULLIF(purchase_return.created_at, ''), movement.created_at) AS document_created_at,
                       store.name AS store_name,
                       warehouse.name AS warehouse_name,
                       COALESCE({transfer_remark}, {stocktake_remark}, outbound.remark, inbound.remark, sales_order.remark,
                                sales_return.remark, purchase_return.remark, '') AS remark,
                       MAX({transfer_deleted}, {stocktake_deleted}) AS source_document_deleted,
                       {produced_quantity_expression} AS produced_quantity
                FROM stock_movements AS movement
                LEFT JOIN stores AS store ON store.id = movement.store_id
                LEFT JOIN warehouses AS warehouse ON warehouse.id = movement.warehouse_id
                LEFT JOIN stock_inbounds AS inbound
                  ON ((movement.movement_type = 'in' AND movement.source_type IN ('stock_inbound', 'legacy'))
                      OR movement.source_type = 'stock_inbound_reversal')
                 AND inbound.id = movement.source_document_id
                 AND inbound.document_no = movement.source_document_no
                LEFT JOIN material_outbounds AS outbound
                  ON movement.receipt_type = 'raw-material'
                 AND ((movement.movement_type = 'out' AND movement.source_type IN ('material_outbound', 'legacy'))
                      OR movement.source_type = 'material_outbound_reversal')
                 AND outbound.id = movement.source_document_id
                 AND outbound.document_no = movement.source_document_no
                {production_quantity_join}
                LEFT JOIN orders AS sales_order
                  ON (movement.source_type IN ('sales_shipment', 'sales_shipment_reversal')
                      OR (movement.source_type = 'legacy' AND movement.movement_type = 'out'))
                 AND sales_order.id = movement.source_document_id
                 AND sales_order.order_number = movement.source_document_no
                LEFT JOIN return_orders AS sales_return
                  ON (movement.source_type = 'sales_return'
                      OR (movement.source_type = 'legacy' AND movement.movement_type = 'in'))
                 AND sales_return.id = movement.source_document_id
                 AND sales_return.return_number = movement.source_document_no
                LEFT JOIN purchase_returns AS purchase_return
                  ON (movement.source_type = 'purchase_return'
                      OR (movement.source_type = 'legacy'
                          AND movement.receipt_type IN ('purchase-return', 'purchase-return-reversal')))
                 AND purchase_return.id = movement.source_document_id
                 AND purchase_return.document_no = movement.source_document_no
                {transfer_join}
                {stocktake_join}
                WHERE movement.product_type = ?
                  AND movement.product_id = ?
                  AND movement.movement_type IN ('in', 'out')
        '''
        params = [product_type, product_id]
        if variant_id is not None and not merged:
            sql += ' AND COALESCE(movement.variant_id, 0) = ?'
            params.append(variant_id)
        for dimension in ('store', 'warehouse'):
            allowed = accessible_scope_ids(get_current_user(), dimension)
            if allowed is not None:
                sql += f' AND movement.{dimension}_id IN ({",".join("?" for _ in allowed) or "NULL"})'
                params.extend(sorted(allowed))
        sql += store_visibility_sql(
            'COALESCE(NULLIF(movement.store_id, 0), inbound.store_id, outbound.store_id, warehouse.store_id)'
        )
        if warehouse_id is not None:
            sql += ' AND movement.warehouse_id = ?'
            params.append(warehouse_id)
        if store_id is not None:
            sql += ' AND movement.store_id = ?'
            params.append(store_id)
        chronology = ('business_date', 'document_created_at', 'source_document_id',
                      'source_document_no', 'last_movement_id')
        balance_order = ', '.join(f'{field} DESC' for field in chronology)
        order = ', '.join(f'{field} {sort_direction}' for field in chronology)
        sql += f'''
            ), movement_events AS (
                -- Keep each audit and reversal distinct even when posted in the same second.
                SELECT movement_history.*,
                       CASE
                         WHEN lifecycle_source IN ('warehouse_transfer', 'stocktake', 'material_outbound', 'stock_inbound')
                         THEN MAX(CASE WHEN lifecycle_source IN ('warehouse_transfer_reversal', 'stocktake_reversal',
                                                                 'material_outbound_reversal', 'stock_inbound_reversal')
                                       THEN id END) OVER lifecycle
                         WHEN lifecycle_source IN ('warehouse_transfer_reversal', 'stocktake_reversal',
                                                   'material_outbound_reversal', 'stock_inbound_reversal')
                         THEN MAX(CASE WHEN lifecycle_source IN ('warehouse_transfer', 'stocktake', 'material_outbound', 'stock_inbound')
                                       THEN id END) OVER lifecycle
                       END AS opposite_event_id
                FROM movement_history
                WINDOW lifecycle AS (
                    PARTITION BY source_document_id, source_document_no,
                        CASE lifecycle_source
                            WHEN 'warehouse_transfer_reversal' THEN 'warehouse_transfer'
                            WHEN 'stocktake_reversal' THEN 'stocktake'
                            WHEN 'material_outbound_reversal' THEN 'material_outbound'
                            WHEN 'stock_inbound_reversal' THEN 'stock_inbound'
                            ELSE lifecycle_source
                        END
                    ORDER BY id ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                )
            ), document_totals AS (
                SELECT
                    movement.movement_type,
                    movement.receipt_type,
                    movement.source_type,
                    movement.source_document_id,
                    CASE WHEN movement.source_type IN ('sales_shipment', 'sales_shipment_reversal')
                         THEN movement.source_item_id END AS shipment_cycle,
                    movement.source_document_no,
                    movement.product_type,
                    movement.product_id,
                    COALESCE(movement.variant_id, 0) AS variant_id,
                    movement.warehouse_id,
                    movement.store_id,
                    SUM(movement.quantity) AS quantity,
                    CASE
                        WHEN movement.movement_type = 'in' AND movement.source_type <> 'material_outbound_reversal'
                        THEN SUM(
                            movement.quantity * COALESCE(movement.unit_price, 0)
                        ) / NULLIF(SUM(movement.quantity), 0)
                        ELSE NULL
                    END AS unit_price,
                    CASE
                        WHEN movement.movement_type = 'in' AND movement.source_type <> 'material_outbound_reversal'
                        THEN SUM(COALESCE(movement.total_amount, 0))
                        ELSE NULL
                    END AS total_amount,
                    MAX(movement.created_at) AS created_at,
                    MAX(CASE WHEN movement.opposite_event_id IS NOT NULL THEN movement.created_at
                             ELSE movement.document_date END) AS document_date,
                    SUBSTR(MAX(CASE WHEN movement.opposite_event_id IS NOT NULL THEN movement.created_at
                                    ELSE movement.document_date END), 1, 10) AS business_date,
                    MAX(CASE WHEN movement.opposite_event_id IS NOT NULL THEN movement.created_at
                             ELSE movement.document_created_at END) AS document_created_at,
                    MAX(movement.store_name) AS store_name,
                    MAX(movement.warehouse_name) AS warehouse_name,
                    MAX(movement.remark) AS remark,
                    MAX(movement.source_document_deleted) AS source_document_deleted,
                    MAX(movement.produced_quantity) AS produced_quantity,
                    MAX(movement.id) AS last_movement_id,
                    GROUP_CONCAT(
                        DISTINCT CASE
                            WHEN trim(COALESCE(movement.batch_no, '')) <> ''
                            THEN movement.batch_no
                        END
                    ) AS batch_nos
                FROM movement_events AS movement
                GROUP BY
                    movement.movement_type,
                    movement.receipt_type,
                    movement.source_type,
                    movement.source_document_id,
                    shipment_cycle,
                    movement.opposite_event_id,
                    movement.source_document_no,
                    movement.product_type,
                    movement.product_id,
                    COALESCE(movement.variant_id, 0),
                    movement.warehouse_id,
                    movement.store_id
            ), documents AS (
                SELECT document_totals.*,
                       SUM(CASE movement_type WHEN 'in' THEN quantity ELSE -quantity END)
                           OVER (
                               PARTITION BY variant_id, warehouse_id, store_id ORDER BY {balance_order}
                               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                           ) AS later_change
                FROM document_totals
            ), filtered_documents AS (
                SELECT * FROM documents WHERE 1 = 1
        '''
        if movement_type in ('in', 'out'):
            sql += ' AND movement_type = ?'
            params.append(movement_type)
        elif movement_type == 'produced':
            sql += " AND movement_type = 'out' AND produced_quantity > 0"
        if keyword:
            # instr treats % and _ literally, matching the UI substring search.
            sql += ''' AND instr(lower(
                COALESCE(source_document_no, '') || ' ' || COALESCE(remark, '') || ' ' ||
                COALESCE(document_date, '') || ' ' || COALESCE(warehouse_name, '') || ' ' ||
                CASE movement_type WHEN 'in' THEN '入库' ELSE '出库' END || ' ' ||
                CASE source_type WHEN 'sales_shipment' THEN '销售发货'
                    WHEN 'sales_shipment_reversal' THEN '撤销发货'
                    WHEN 'warehouse_transfer' THEN '仓库调拨'
                    WHEN 'warehouse_transfer_reversal' THEN '调拨反审核'
                    WHEN 'material_outbound_reversal' THEN '原料出库冲销'
                    WHEN 'stock_inbound_reversal' THEN '成品入库冲销'
                    WHEN 'stocktake' THEN '库存盘点'
                    WHEN 'stocktake_reversal' THEN '盘点反审核'
                    WHEN 'sales_return' THEN '销售退货' ELSE '' END
            ), ?) > 0'''
            params.append(keyword)
        # Legacy callers retain their array response; all callers share the
        # same chronology for display, filtering and running balances.
        sql += f'''
            ), summary AS (
                SELECT COUNT(*) AS total_count,
                       COUNT(CASE WHEN movement_type = 'in' THEN 1 END) AS in_count,
                       COALESCE(SUM(CASE WHEN movement_type = 'in' THEN quantity ELSE 0 END), 0) AS in_quantity,
                       COUNT(CASE WHEN movement_type = 'out' THEN 1 END) AS out_count,
                       COALESCE(SUM(CASE WHEN movement_type = 'out' THEN quantity ELSE 0 END), 0) AS out_quantity,
                       COUNT(CASE WHEN movement_type = 'out' AND produced_quantity > 0 THEN 1 END) AS produced_count,
                       COALESCE(SUM(CASE WHEN movement_type = 'out' AND produced_quantity > 0
                                         THEN produced_quantity ELSE 0 END), 0) AS produced_quantity_sum
                FROM documents
            ), filtered_stats AS (
                SELECT COUNT(*) AS filtered_count FROM filtered_documents
            ), page_documents AS (
                SELECT * FROM filtered_documents ORDER BY {order} LIMIT ? OFFSET ?
            )
            SELECT documents.*, summary.*, filtered_stats.filtered_count,
                   COALESCE((
                       SELECT SUM(balance.quantity) FROM stock_balances AS balance
                       WHERE balance.product_type = documents.product_type
                         AND balance.product_id = documents.product_id
                         AND COALESCE(balance.variant_id, 0) = documents.variant_id
                         AND balance.warehouse_id = documents.warehouse_id
                         AND balance.store_id = documents.store_id
                   ), 0) - COALESCE(documents.later_change, 0) AS balance_after
            FROM summary CROSS JOIN filtered_stats
            LEFT JOIN page_documents AS documents ON 1 = 1
            ORDER BY {', '.join('documents.' + field.strip() for field in order.split(','))}
        '''
        if merged:
            sql = sql.replace(
                'COALESCE(movement.variant_id, 0) AS variant_id', '0 AS variant_id',
            ).replace(
                'COALESCE(movement.variant_id, 0),', '(0 + 0),',
            ).replace(
                'AND COALESCE(balance.variant_id, 0) = documents.variant_id', '',
            )
        params.extend([page_size if paginated else limit, (page - 1) * page_size if paginated else 0])
        rows = conn.execute(sql, params).fetchall()
        product_table = 'raw_material_products' if product_type == 'raw-material' else 'products'
        variant_names = {}
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (product_table,)
        ).fetchone():
            product_row = conn.execute(
                f'SELECT attribute_combinations FROM {product_table} WHERE id = ?', (product_id,)
            ).fetchone()
            if product_row:
                try:
                    combinations = json.loads(product_row['attribute_combinations'] or '[]')
                except (TypeError, ValueError):
                    combinations = []
                if isinstance(combinations, list):
                    variant_names = {
                        _stored_variant_id(combo.get('id')): combo.get('name') or ''
                        for combo in combinations
                        if isinstance(combo, dict) and _stored_variant_id(combo.get('id'))
                    }
        shipment_attribute_names = {}
        shipment_attribute_names_by_warehouse = {}
        shipment_order_ids = {
            row['source_document_id'] for row in rows
            if product_type == 'finished-product'
            and row['source_type'] in ('sales_shipment', 'sales_shipment_reversal')
            and row['source_document_id'] is not None
        }
        if shipment_order_ids:
            placeholders = ','.join('?' for _ in shipment_order_ids)
            order_rows = conn.execute(
                f'SELECT id, order_goods FROM orders WHERE id IN ({placeholders})',
                sorted(shipment_order_ids),
            ).fetchall()
            for order_row in order_rows:
                try:
                    goods = json.loads(order_row['order_goods'] or '[]')
                except (TypeError, ValueError):
                    goods = []
                if not isinstance(goods, list):
                    continue
                order_id = order_row['id']
                for good in goods:
                    if not isinstance(good, dict):
                        continue
                    try:
                        good_product_id = int(good.get('product_id', good.get('productId')) or 0)
                        good_warehouse_id = int(good.get('warehouse_id', good.get('warehouseId')) or 0)
                    except (TypeError, ValueError):
                        continue
                    variant_id = _stored_variant_id(good.get('variant_id', good.get('variantId')))
                    if good_product_id != product_id or not variant_id:
                        continue
                    variant_name = str(good.get('variant_name', good.get('variantName')) or '').strip()
                    if not variant_name:
                        variant_name = str(variant_names.get(variant_id) or '').strip()
                    if not variant_name:
                        continue
                    shipment_attribute_names.setdefault(order_id, {})[variant_id] = variant_name
                    if good_warehouse_id:
                        shipment_attribute_names_by_warehouse.setdefault(
                            (order_id, good_warehouse_id), {}
                        )[variant_id] = variant_name

        def movement_variant_name(row):
            variant_id = _stored_variant_id(row['variant_id'])
            variant_name = str(variant_names.get(variant_id) or '').strip()
            if row['source_type'] not in ('sales_shipment', 'sales_shipment_reversal'):
                return variant_name
            order_id = row['source_document_id']
            order_variants = shipment_attribute_names_by_warehouse.get(
                (order_id, row['warehouse_id']), shipment_attribute_names.get(order_id, {})
            )
            if variant_id:
                return order_variants.get(variant_id, variant_name)
            merged_names = dict.fromkeys(order_variants.values())
            return '、'.join(merged_names) or variant_name

        records = [
            {
                'movementType': row['movement_type'],
                'receiptType': row['receipt_type'],
                'sourceType': row['source_type'],
                'movementId': row['last_movement_id'],
                'sourceDocumentId': row['source_document_id'],
                'sourceDocumentDeleted': bool(row['source_document_deleted']),
                'documentNo': row['source_document_no'],
                'productType': row['product_type'],
                'productId': row['product_id'],
                'variantId': row['variant_id'] or 0,
                'attributeStockMerged': merged,
                'variantName': movement_variant_name(row),
                'warehouseId': row['warehouse_id'],
                'storeId': row['store_id'],
                'quantity': float(row['quantity'] or 0),
                'balanceAfter': round(float(row['balance_after']), 6),
                'unitPrice': (
                    round(float(row['unit_price']), 6)
                    if row['unit_price'] is not None else None
                ),
                'totalAmount': (
                    round(float(row['total_amount']), 2)
                    if row['total_amount'] is not None else None
                ),
                'createdAt': row['created_at'] or '',
                'documentDate': row['document_date'] or '',
                'storeName': row['store_name'] or '',
                'warehouseName': row['warehouse_name'] or '',
                'remark': row['remark'] or '',
                'producedQuantity': (
                    float(row['produced_quantity'])
                    if row['produced_quantity'] is not None else None
                ),
                'batchNos': row['batch_nos'] or '',
            }
            for row in rows if row['last_movement_id'] is not None
        ]
        if not paginated:
            return jsonify(records)
        meta = rows[0]
        total = meta['filtered_count']
        return jsonify({
            'records': records,
            'pagination': {'page': page, 'pageSize': page_size, 'total': total,
                           'totalPages': max(1, (total + page_size - 1) // page_size)},
            'summary': {
                'totalCount': meta['total_count'],
                'inCount': meta['in_count'], 'inQuantity': meta['in_quantity'],
                'outCount': meta['out_count'], 'outQuantity': meta['out_quantity'],
                'producedCount': meta['produced_count'], 'producedQuantity': meta['produced_quantity_sum'],
            },
        })
