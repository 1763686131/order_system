"""销售/原材料退货单及客户应收核销 API。"""

import json
import threading
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Blueprint, jsonify, request

from utils.db import get_db
from utils.document_numbers import configured_document_number
from utils.sales_stock import ensure_stock_removable
from utils.system_settings import attribute_stock_merged, stock_variant_id
from utils.store_visibility import store_is_visible, store_visibility_sql
from utils.auth import current_identity, get_current_user, require_admin_permission, require_any_admin_permission
from utils.access_scope import can_access_scope, filter_records_by_scope
from utils.notifications import create_audit_notifications, complete_audit_notifications
from utils.permission_catalog import ADMIN_AUDIT_NOTIFICATION_PERMISSIONS
from utils.bank_account_helpers import (
    adjust_bank_account_balance,
    resolve_settlement_account,
)


returns_bp = Blueprint('returns', __name__, url_prefix='/api/returns')
_write_lock = threading.Lock()
_MONEY_QUANT = Decimal('0.01')


@returns_bp.before_request
def check_return_scope():
    user = get_current_user()
    if not user or not user.get('canAccessAdmin'):
        return None
    return_id = (request.view_args or {}).get('return_id')
    with get_db() as conn:
        if return_id is not None:
            row = conn.execute('SELECT store_id FROM return_orders WHERE id = ?', (return_id,)).fetchone()
            if row and not can_access_scope(user, 'store', row['store_id']):
                return jsonify({'success': False, 'message': '无权访问该退货单所属门店'}), 403
            if request.method != 'GET':
                warehouses = conn.execute('SELECT DISTINCT warehouse_id FROM return_order_items WHERE return_id = ?', (return_id,)).fetchall()
                if any(row['warehouse_id'] and not can_access_scope(user, 'warehouse', row['warehouse_id']) for row in warehouses):
                    return jsonify({'success': False, 'message': '无权操作该退货单所属仓库'}), 403
    data = request.get_json(silent=True)
    if isinstance(data, dict):
        if data.get('storeId') and not can_access_scope(user, 'store', data['storeId']):
            return jsonify({'success': False, 'message': '无权操作该门店的退货单'}), 403
        items = data.get('items') or []
        if isinstance(items, list) and any(
            isinstance(item, dict) and item.get('warehouseId', item.get('warehouse_id'))
            and not can_access_scope(user, 'warehouse', item.get('warehouseId', item.get('warehouse_id'))) for item in items
        ):
            return jsonify({'success': False, 'message': '无权操作该仓库的退货单'}), 403
    return None


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _number(value, field='数值', default=Decimal('0.00')):
    if value in (None, ''):
        return default
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f'{field}必须是有效数字')
    if not result.is_finite():
        raise ValueError(f'{field}必须是有限数字')
    return result


def _money(value, field='金额'):
    return _number(value, field).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)


def _date(value):
    text = str(value or '').strip()
    try:
        datetime.strptime(text, '%Y-%m-%d')
    except ValueError:
        raise ValueError('日期格式必须为YYYY-MM-DD')
    return text


def _int(value, field, required=False):
    if value in (None, ''):
        if required:
            raise ValueError(f'请选择{field}')
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{field}必须是整数')


def _text(value, max_length=None):
    text = '' if value is None else str(value).strip()
    return text[:max_length] if max_length else text


def _operator(conn):
    return current_identity()[:80]


def _next_return_number(conn, return_date):
    return configured_document_number(conn, 'sales_return', return_date, reserve=True)


def _serialize_item(row):
    item = dict(row)
    return {
        'id': item.get('id'),
        'lineNo': item.get('line_no'),
        'productType': item.get('product_type') or 'finished-product',
        'productId': item.get('product_id'),
        'variantId': int(item.get('variant_id') or 0),
        'variantName': item.get('variant_name') or '',
        'productCode': item.get('product_code') or '',
        'goodsName': item.get('goods_name') or '',
        'specification': item.get('specification') or '',
        'unit': item.get('unit') or '',
        'warehouseId': item.get('warehouse_id'),
        'packages': round(float(item.get('packages') or 0), 4),
        'quantity': round(float(item.get('quantity') or 0), 4),
        'conversionRate': float(item['conversion_rate']) if item.get('conversion_rate') is not None else None,
        'price': round(float(item.get('price') or 0), 2),
        'amount': round(float(item.get('amount') or 0), 2),
        'taxRate': round(float(item.get('tax_rate') or 0), 2),
        'taxIncludedPrice': round(float(item.get('tax_included_price') or 0), 2),
        'taxAmount': round(float(item.get('tax_amount') or 0), 2),
        'taxIncludedAmount': round(float(item.get('tax_included_amount') or 0), 2),
        'remark': item.get('remark') or '',
    }


def _serialize_return(conn, return_id, include_items=True):
    row = conn.execute(
        '''
        SELECT r.*, c.customer_code, c.customer_name, c.contact_person,
               c.phone, s.name AS store_name
        FROM return_orders r
        JOIN customers c ON c.id = r.customer_id
        LEFT JOIN stores s ON s.id = r.store_id
        WHERE r.id = ?
        ''',
        (return_id,),
    ).fetchone()
    if not row:
        return None
    item = dict(row)
    result = {
        'id': item['id'],
        'returnNumber': item['return_number'],
        'originalOrderNumber': item['original_order_number'] or '',
        'returnDate': item['return_date'],
        'storeId': item['store_id'],
        'storeName': item.get('store_name') or '',
        'customerId': item['customer_id'],
        'customerCode': item.get('customer_code') or '',
        'customerName': item.get('customer_name') or '',
        'contactPerson': item.get('contact_person') or '',
        'phone': item.get('phone') or '',
        'productType': item.get('product_type') or 'finished-product',
        'taxEnabled': bool(item.get('tax_enabled')),
        'totalQuantity': round(float(item.get('total_quantity') or 0), 4),
        'totalPackages': round(float(item.get('total_packages') or 0), 4),
        'totalAmount': round(float(item.get('total_amount') or 0), 2),
        'totalTaxAmount': round(float(item.get('total_tax_amount') or 0), 2),
        'totalTaxIncludedAmount': round(float(item.get('total_tax_included_amount') or 0), 2),
        'refundAmount': round(float(item.get('refund_amount') or 0), 2),
        'writeoffAmount': round(float(item.get('writeoff_amount') or 0), 2),
        'debtBefore': round(float(item.get('debt_before') or 0), 2),
        'debtAfter': round(float(item.get('debt_after') or 0), 2),
        'settlementAccount': item.get('settlement_account') or '',
        'salesPerson': item.get('sales_person') or '',
        'creator': item.get('creator') or '',
        'packaging': item.get('packaging') or '',
        'remark': item.get('remark') or '',
        'status': item.get('status') or 'completed',
        'accountTransactionId': item.get('account_transaction_id'),
        'createdAt': item.get('created_at') or '',
        'updatedAt': item.get('updated_at') or '',
    }
    if include_items:
        rows = conn.execute(
            'SELECT * FROM return_order_items WHERE return_id = ? ORDER BY line_no, id',
            (return_id,),
        ).fetchall()
        result['items'] = [_serialize_item(row) for row in rows]
        products = {}
        for item in result['items']:
            if not item['variantId'] or item['variantName']:
                continue
            key = (item['productType'], item['productId'])
            if key not in products:
                table = 'raw_material_products' if key[0] == 'raw-material' else 'products'
                product = conn.execute(f'SELECT attribute_combinations FROM {table} WHERE id = ?',
                                       (key[1],)).fetchone()
                try:
                    variants = json.loads(product['attribute_combinations'] or '[]') if product else []
                except (TypeError, ValueError):
                    variants = []
                products[key] = variants if isinstance(variants, list) else []
            item['variantName'] = next((str(variant.get('name') or '') for variant in products[key]
                                        if isinstance(variant, dict)
                                        and str(variant.get('id')) == str(item['variantId'])), '')
    return result


def _normalize_items(conn, data, product_type):
    raw_items = data.get('items') or []
    if not isinstance(raw_items, list):
        raise ValueError('商品明细必须是数组')

    table = 'raw_material_products' if product_type == 'raw-material' else 'products'
    normalized = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        product_id = _int(raw.get('productId', raw.get('product_id')), '商品')
        name = _text(raw.get('goodsName', raw.get('name', raw.get('productName'))), 160)
        if product_id is None and not name:
            continue
        if product_id is not None:
            exists = conn.execute(
                f'SELECT enable_attributes, attribute_combinations FROM {table} WHERE id = ?',
                (product_id,),
            ).fetchone()
            if not exists:
                raise ValueError(f'商品ID {product_id} 不存在')
        variant_id = _int(raw.get('variantId', raw.get('variant_id')), '商品规格') or 0
        variant_name = ''
        if variant_id < 0:
            raise ValueError('商品规格无效')
        if product_id is not None:
            try:
                variants = json.loads(exists['attribute_combinations'] or '[]')
            except (TypeError, ValueError):
                variants = []
            if not isinstance(variants, list):
                variants = []
            active_variants = [
                variant for variant in variants
                if isinstance(variant, dict) and variant.get('enabled', True) is not False
            ]
            if exists['enable_attributes'] and active_variants and not variant_id and not attribute_stock_merged(conn):
                raise ValueError('请选择商品规格')
            if variant_id:
                selected = next((
                    variant for variant in variants
                    if isinstance(variant, dict) and str(variant.get('id')) == str(variant_id)
                ), None)
                if not exists['enable_attributes'] or selected is None:
                    raise ValueError('商品规格不存在，请重新选择')
                variant_name = _text(selected.get('name'), 160)
        quantity = _number(raw.get('quantity'), '数量')
        packages = _number(raw.get('packages'), '件数')
        price = _money(raw.get('price'), '单价')
        amount = _money(raw.get('amount'), '总金额')
        tax_rate = _number(raw.get('taxRate', raw.get('tax_rate')), '税率')
        if quantity < 0 or packages < 0 or price < 0 or amount < 0:
            raise ValueError('数量、件数、单价和金额不能小于0')
        if tax_rate < 0 or tax_rate > 100:
            raise ValueError('税率必须在0到100之间')
        tax_included_price = _money(
            raw.get('taxIncludedPrice', raw.get('tax_included_price')),
            '含税单价',
        )
        conversion_value = raw.get('conversionRate', raw.get('conversion_rate'))
        conversion_rate = None if conversion_value in (None, '') else _number(conversion_value, '单位换算比例')
        if conversion_rate is not None and conversion_rate <= 0:
            raise ValueError('单位换算比例必须大于0')
        tax_amount = (amount * tax_rate / Decimal('100')).quantize(
            _MONEY_QUANT, rounding=ROUND_HALF_UP
        )
        tax_included_amount = (amount + tax_amount).quantize(
            _MONEY_QUANT, rounding=ROUND_HALF_UP
        )
        normalized.append({
            'product_type': product_type,
            'product_id': product_id,
            'variant_id': variant_id,
            'variant_name': variant_name,
            'conversion_rate': conversion_rate,
            'product_code': _text(raw.get('productCode', raw.get('code')), 80),
            'goods_name': name,
            'specification': _text(raw.get('specification', raw.get('spec')), 160),
            'unit': _text(raw.get('unit'), 40),
            'warehouse_id': _int(raw.get('warehouseId', raw.get('warehouse_id')), '仓库'),
            'packages': packages,
            'quantity': quantity,
            'price': price,
            'amount': amount,
            'tax_rate': tax_rate,
            'tax_included_price': tax_included_price,
            'tax_amount': tax_amount,
            'tax_included_amount': tax_included_amount,
            'remark': _text(raw.get('remark'), 500),
        })
    if not normalized:
        raise ValueError('请至少添加一条商品明细')
    return normalized


def _post_return_inventory(conn, return_id, return_number, store_id, item_id, item):
    """退货入库：写库存余额、库存流水，并同步成品旧库存接口。"""
    quantity = float(item['quantity'] or 0)
    product_id = item['product_id']
    if quantity <= 0 or product_id is None:
        return

    warehouse_id = int(item['warehouse_id'] or 0)
    if item['product_type'] == 'finished-product':
        warehouse = conn.execute('SELECT store_id FROM warehouses WHERE id = ?', (warehouse_id,)).fetchone()
        if warehouse is None or warehouse['store_id'] != int(store_id):
            raise ValueError('请选择退货门店下的成品仓库后再入库')
    now = _now()
    conn.execute(
        '''
        INSERT INTO stock_balances (
            product_type, product_id, variant_id, warehouse_id, store_id,
            bin_code, batch_no, quantity, updated_at
        ) VALUES (?, ?, ?, ?, ?, '', '', ?, ?)
        ON CONFLICT(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
        DO UPDATE SET quantity = stock_balances.quantity + excluded.quantity,
                      updated_at = excluded.updated_at
        ''',
        (
            item['product_type'], int(product_id), stock_variant_id(conn, item.get('variant_id')), warehouse_id, int(store_id),
            quantity, now,
        ),
    )
    conn.execute(
        '''
        INSERT INTO stock_movements (
            movement_type, receipt_type, source_type, source_document_id, source_document_no,
            source_item_id, product_type, product_id, variant_id, warehouse_id, store_id,
            bin_code, batch_no, quantity, unit_price, tax_rate, total_amount, created_at
        ) VALUES ('in', ?, 'sales_return', ?, ?, ?, ?, ?, ?, ?, ?, '', '', ?, ?, ?, ?, ?)
        ''',
        (
            item['product_type'], int(return_id), return_number, int(item_id),
            item['product_type'], int(product_id), stock_variant_id(conn, item.get('variant_id')), warehouse_id, int(store_id),
            quantity, float(item['price'] or 0), float(item['tax_rate'] or 0),
            float(item['amount'] or 0), now,
        ),
    )

    if item['product_type'] == 'finished-product':
        conn.execute(
            '''
            INSERT INTO inventory (product_id, stock, min_stock, max_stock, updated_at)
            VALUES (?, ?, 0, 0, ?)
            ON CONFLICT(product_id) DO UPDATE SET
                stock = COALESCE(inventory.stock, 0) + excluded.stock,
                updated_at = excluded.updated_at
            ''',
            (int(product_id), quantity, now),
        )


def _reverse_return_inventory(conn, return_id, return_number):
    """撤销退货时扣回退货入库库存，避免删除单据后库存虚增。"""
    movements = conn.execute(
        '''
        SELECT * FROM stock_movements
        WHERE movement_type = 'in'
          AND source_document_id = ?
          AND source_document_no = ?
          AND source_type IN ('sales_return', 'legacy')
        ORDER BY id
        ''',
        (int(return_id), return_number),
    ).fetchall()

    for movement in movements:
        quantity = float(movement['quantity'] or 0)
        balance = conn.execute(
            '''
            SELECT quantity FROM stock_balances
            WHERE product_type = ? AND product_id = ? AND variant_id = ? AND warehouse_id = ?
              AND store_id = ? AND bin_code = ? AND batch_no = ?
            ''',
            (
                movement['product_type'], movement['product_id'], movement['variant_id'],
                movement['warehouse_id'], movement['store_id'],
                movement['bin_code'], movement['batch_no'],
            ),
        ).fetchone()
        if not balance or float(balance['quantity'] or 0) + 0.0000001 < quantity:
            raise ValueError(
                f'商品 {movement["product_id"]} 当前库存不足，无法撤销退货入库'
            )
        ensure_stock_removable(conn, movement, quantity)

        conn.execute(
            '''
            UPDATE stock_balances
            SET quantity = quantity - ?, updated_at = ?
            WHERE product_type = ? AND product_id = ? AND variant_id = ?
              AND warehouse_id = ? AND store_id = ? AND bin_code = ? AND batch_no = ?
            ''',
            (
                quantity, _now(), movement['product_type'], movement['product_id'],
                movement['variant_id'],
                movement['warehouse_id'], movement['store_id'],
                movement['bin_code'], movement['batch_no'],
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
        '''
        DELETE FROM stock_movements
        WHERE movement_type = 'in'
          AND source_document_id = ?
          AND source_document_no = ?
          AND source_type IN ('sales_return', 'legacy')
        ''',
        (int(return_id), return_number),
    )
    conn.execute('DELETE FROM stock_balances WHERE ABS(quantity) < 0.0000001')


def _validate_store_customer(conn, store_id, customer_id):
    store = conn.execute(
        'SELECT id, name, status FROM stores WHERE id = ?', (store_id,)
    ).fetchone()
    if not store or store['status'] != 'active':
        raise ValueError('门店不存在或已停用')

    customer = conn.execute(
        '''
        SELECT id, customer_name, store_id, receivable, status, balance
        FROM customers WHERE id = ?
        ''',
        (customer_id,),
    ).fetchone()
    if not customer or customer['status'] != 'active':
        raise ValueError('客户不存在或已停用')
    if customer['store_id'] != store_id:
        raise ValueError('客户与门店不匹配')
    return store, customer


def _return_totals(items):
    return {
        'total_quantity': sum((item['quantity'] for item in items), Decimal('0')),
        'total_packages': sum((item['packages'] for item in items), Decimal('0')),
        'item_amount': sum((item['amount'] for item in items), Decimal('0')),
        'total_tax_amount': sum((item['tax_amount'] for item in items), Decimal('0')),
        'total_tax_included': sum(
            (item['tax_included_amount'] for item in items), Decimal('0')
        ),
    }


def _resolve_return_amount(data, fallback_amount):
    raw_value = (
        data.get('returnAmount')
        if 'returnAmount' in data
        else data.get('totalAmount')
    )
    if raw_value in (None, ''):
        return fallback_amount.quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)

    return_amount = _money(raw_value, '应退金额')
    if return_amount < 0:
        raise ValueError('应退金额不能小于0')
    return return_amount


def _insert_return_items(conn, return_id, items, post_inventory=False,
                         return_number=None, store_id=None):
    for line_no, item in enumerate(items, start=1):
        cursor = conn.execute(
            '''
            INSERT INTO return_order_items (
                return_id, line_no, product_type, product_id, variant_id, variant_name,
                product_code, goods_name, specification, unit,
                warehouse_id, packages, quantity, conversion_rate, price, amount,
                tax_rate, tax_included_price, tax_amount,
                tax_included_amount, remark
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                return_id, line_no, item['product_type'],
                item['product_id'], int(item.get('variant_id') or 0), item.get('variant_name') or '', item['product_code'],
                item['goods_name'], item['specification'], item['unit'],
                item['warehouse_id'], float(item['packages']),
                float(item['quantity']), float(item['conversion_rate']) if item.get('conversion_rate') is not None else None,
                float(item['price']),
                float(item['amount']), float(item['tax_rate']),
                float(item['tax_included_price']),
                float(item['tax_amount']),
                float(item['tax_included_amount']), item['remark'],
            ),
        )
        if post_inventory:
            _post_return_inventory(
                conn, return_id, return_number, store_id,
                cursor.lastrowid, item,
            )


def _create_return_transaction(conn, return_row, customer, return_amount,
                               refund_amount, now):
    debt_before = max(
        _money(customer['receivable'], '客户欠款'),
        Decimal('0.00'),
    )
    if refund_amount > return_amount:
        raise ValueError('本次退款不能超过应退金额')
    writeoff_amount = (return_amount - refund_amount).quantize(
        _MONEY_QUANT, rounding=ROUND_HALF_UP
    )
    if writeoff_amount > debt_before:
        raise ValueError(
            f'核销金额不能超过客户当前欠款（{debt_before:.2f}元）'
        )

    debt_after = (debt_before - writeoff_amount).quantize(
        _MONEY_QUANT, rounding=ROUND_HALF_UP
    )
    transaction_cursor = conn.execute(
        '''
        INSERT INTO customer_account_transactions (
            customer_id, order_number, transaction_type,
            order_receivable, discount_amount, balance_change,
            receivable_change, balance_after, receivable_after,
            status, operator, created_at
        ) VALUES (?, ?, 'customer_return', ?, ?, 0, ?, ?, ?,
                  'active', ?, ?)
        ''',
        (
            customer['id'], return_row['return_number'], float(return_amount),
            float(writeoff_amount), float(-writeoff_amount),
            float(customer['balance'] or 0), float(debt_after),
            _operator(conn), now,
        ),
    )
    conn.execute(
        '''
        UPDATE customers
        SET receivable = ?, updated_at = ?
        WHERE id = ?
        ''',
        (float(debt_after), now, customer['id']),
    )
    conn.execute(
        '''
        UPDATE return_orders
        SET refund_amount = ?, writeoff_amount = ?, debt_before = ?,
            debt_after = ?, account_transaction_id = ?, status = 'audited',
            updated_at = ?
        WHERE id = ?
        ''',
        (
            float(refund_amount), float(writeoff_amount),
            float(debt_before), float(debt_after),
            transaction_cursor.lastrowid, now, return_row['id'],
        ),
    )
    return debt_before, debt_after, writeoff_amount


@returns_bp.route('', methods=['GET'])
@require_admin_permission('admin.route.sales.returns')
def list_returns():
    store_id = request.args.get('storeId', type=int)
    customer_id = request.args.get('customerId', type=int)
    status = _text(request.args.get('status'), 30)
    with get_db() as conn:
        sql = '''
            SELECT r.*, c.customer_code, c.customer_name, c.contact_person,
                   c.phone, s.name AS store_name,
                   GROUP_CONCAT(i.goods_name, '、') AS goods_name,
                   GROUP_CONCAT(i.unit, '、') AS units
            FROM return_orders r
            JOIN customers c ON c.id = r.customer_id
            LEFT JOIN stores s ON s.id = r.store_id
            LEFT JOIN return_order_items i ON i.return_id = r.id
            WHERE 1 = 1
        '''
        params = []
        sql += store_visibility_sql('r.store_id')
        if store_id is not None:
            sql += ' AND r.store_id = ?'
            params.append(store_id)
        if customer_id is not None:
            sql += ' AND r.customer_id = ?'
            params.append(customer_id)
        if status:
            sql += ' AND r.status = ?'
            params.append(status)
        sql += ' GROUP BY r.id ORDER BY r.return_date DESC, r.id DESC'
        rows = conn.execute(sql, params).fetchall()
        items = []
        for row in filter_records_by_scope(rows, get_current_user(), 'store', lambda row: row['store_id']):
            item = _serialize_return(conn, row['id'], include_items=False)
            item['goodsName'] = row['goods_name'] or ''
            item['units'] = row['units'] or ''
            items.append(item)
        return jsonify(items)


@returns_bp.route('/<int:return_id>', methods=['GET'])
@require_any_admin_permission('admin.route.sales.returns', 'admin.sales.return.edit', 'admin.sales.return.print')
def get_return(return_id):
    with get_db() as conn:
        item = _serialize_return(conn, return_id)
        if not item:
            return jsonify({'success': False, 'message': '退货单不存在'}), 404
        if not store_is_visible(conn, item['storeId']):
            return jsonify({'success': False, 'message': '所属门店已停用'}), 404
        return jsonify(item)


@returns_bp.route('/legacy-create', methods=['POST'])
@require_admin_permission('admin.sales.return.create')
@require_admin_permission('admin.sales.return.audit')
def create_return():
    data = request.get_json(silent=True) or {}
    try:
        product_type = _text(data.get('productType'), 30) or 'finished-product'
        if product_type not in ('finished-product', 'raw-material'):
            raise ValueError('商品类型无效')
        store_id = _int(data.get('storeId'), '门店', required=True)
        customer_id = _int(data.get('customerId'), '客户', required=True)
        return_date = _date(data.get('returnDate'))
        original_order_number = _text(data.get('originalOrderNumber'), 80)
        if not original_order_number:
            raise ValueError('原订单号不能为空')
        refund_amount = _money(data.get('refundAmount'), '本次退款')
        if refund_amount < 0:
            raise ValueError('本次退款不能小于0')

        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                store = conn.execute(
                    'SELECT id, name, status FROM stores WHERE id = ?', (store_id,)
                ).fetchone()
                if not store or store['status'] != 'active':
                    raise ValueError('门店不存在或已停用')
                customer = conn.execute(
                    '''
                    SELECT id, customer_name, store_id, receivable, status, balance
                    FROM customers WHERE id = ?
                    ''',
                    (customer_id,),
                ).fetchone()
                if not customer or customer['status'] != 'active':
                    raise ValueError('客户不存在或已停用')
                if customer['store_id'] != store_id:
                    raise ValueError('客户与门店不匹配')

                items = _normalize_items(conn, data, product_type)
                return_amount = _resolve_return_amount(
                    data,
                    sum((item['amount'] for item in items), Decimal('0.00')),
                )
                debt_before = max(
                    _money(customer['receivable'], '客户欠款'),
                    Decimal('0.00'),
                )
                if refund_amount > return_amount:
                    raise ValueError('本次退款不能超过应退金额')

                writeoff_amount = (return_amount - refund_amount).quantize(
                    _MONEY_QUANT, rounding=ROUND_HALF_UP
                )
                if writeoff_amount > debt_before:
                    raise ValueError(
                        f'核销金额不能超过客户当前欠款（{debt_before:.2f}元）'
                    )
                debt_after = (debt_before - writeoff_amount).quantize(
                    _MONEY_QUANT, rounding=ROUND_HALF_UP
                )
                now = _now()
                return_number = _text(data.get('returnNumber'), 60)
                if not return_number:
                    return_number = _next_return_number(conn, return_date)
                duplicate = conn.execute(
                    'SELECT 1 FROM return_orders WHERE return_number = ?',
                    (return_number,),
                ).fetchone()
                if duplicate:
                    raise ValueError('退货单号已存在')

                total_quantity = sum((i['quantity'] for i in items), Decimal('0'))
                total_packages = sum((i['packages'] for i in items), Decimal('0'))
                total_amount = sum((i['amount'] for i in items), Decimal('0'))
                total_tax_amount = sum((i['tax_amount'] for i in items), Decimal('0'))
                total_tax_included = sum(
                    (i['tax_included_amount'] for i in items), Decimal('0')
                )
                cursor = conn.execute(
                    '''
                    INSERT INTO return_orders (
                        return_number, original_order_number, return_date,
                        store_id, customer_id, product_type, tax_enabled,
                        total_quantity, total_packages, total_amount,
                        total_tax_amount, total_tax_included_amount, refund_amount,
                        writeoff_amount, debt_before, debt_after,
                        settlement_account, sales_person, creator, packaging,
                        remark, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                              ?, ?, ?, ?, ?, 'completed', ?, ?)
                    ''',
                    (
                        return_number, original_order_number, return_date,
                        store_id, customer_id, product_type,
                        int(bool(data.get('taxEnabled'))),
                        float(total_quantity), float(total_packages),
                        float(return_amount), float(total_tax_amount),
                        float(total_tax_included), float(refund_amount),
                        float(writeoff_amount), float(debt_before),
                        float(debt_after),
                        _text(
                            resolve_settlement_account(
                                conn,
                                store['id'],
                                data.get('settlementAccount'),
                                f"{store['name']}结算账户",
                            ),
                            120,
                        ),
                        _text(data.get('salesPerson'), 80),
                        _text(data.get('creator'), 80),
                        _text(data.get('packaging'), 80),
                        _text(data.get('remark'), 1000),
                        now, now,
                    ),
                )
                return_id = cursor.lastrowid
                for line_no, item in enumerate(items, start=1):
                    item_cursor = conn.execute(
                        '''
                        INSERT INTO return_order_items (
                            return_id, line_no, product_type, product_id, variant_id,
                            product_code, goods_name, specification, unit,
                            warehouse_id, packages, quantity, conversion_rate, price, amount,
                            tax_rate, tax_included_price, tax_amount,
                            tax_included_amount, remark
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''',
                        (
                            return_id, line_no, item['product_type'],
                            item['product_id'], int(item.get('variant_id') or 0), item['product_code'],
                            item['goods_name'], item['specification'], item['unit'],
                            item['warehouse_id'], float(item['packages']),
                            float(item['quantity']), float(item['conversion_rate']) if item.get('conversion_rate') is not None else None,
                            float(item['price']),
                            float(item['amount']), float(item['tax_rate']),
                            float(item['tax_included_price']),
                            float(item['tax_amount']),
                            float(item['tax_included_amount']), item['remark'],
                        ),
                    )
                    _post_return_inventory(
                        conn, return_id, return_number, store_id,
                        item_cursor.lastrowid, item,
                    )

                conn.execute(
                    '''
                    UPDATE customers
                    SET receivable = ?, updated_at = ?
                    WHERE id = ?
                    ''',
                    (float(debt_after), now, customer_id),
                )
                transaction_cursor = conn.execute(
                    '''
                    INSERT INTO customer_account_transactions (
                        customer_id, order_number, transaction_type,
                        order_receivable, discount_amount, balance_change,
                        receivable_change, balance_after, receivable_after,
                        status, operator, created_at
                    ) VALUES (?, ?, 'customer_return', ?, ?, 0, ?, ?, ?,
                              'active', ?, ?)
                    ''',
                    (
                        customer_id, return_number, float(return_amount),
                        float(writeoff_amount), float(-writeoff_amount),
                        float(customer['balance'] or 0), float(debt_after),
                        _operator(conn), now,
                    ),
                )
                conn.execute(
                    '''
                    UPDATE return_orders
                    SET account_transaction_id = ?
                    WHERE id = ?
                    ''',
                    (transaction_cursor.lastrowid, return_id),
                )
                adjust_bank_account_balance(
                    conn,
                    store_id,
                    resolve_settlement_account(
                        conn,
                        store_id,
                        data.get('settlementAccount'),
                        f"{store['name']}结算账户",
                    ),
                    -refund_amount,
                )
                result = _serialize_return(conn, return_id)

        return jsonify({
            'success': True,
            'message': (
                f'退货单保存成功，应退金额{return_amount:.2f}元，'
                f'核销客户应收{writeoff_amount:.2f}元，'
                f'本次退款{refund_amount:.2f}元；库存已返还'
            ),
            'returnNumber': result['returnNumber'],
            'returnId': result['id'],
            'returnOrder': result,
        }), 201
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        return jsonify({'success': False, 'message': f'保存退货单失败：{exc}'}), 500


@returns_bp.route('', methods=['POST'])
@require_admin_permission('admin.sales.return.create')
def create_return_draft():
    data = request.get_json(silent=True) or {}
    try:
        product_type = _text(data.get('productType'), 30) or 'finished-product'
        if product_type not in ('finished-product', 'raw-material'):
            raise ValueError('商品类型无效')
        store_id = _int(data.get('storeId'), '门店', required=True)
        customer_id = _int(data.get('customerId'), '客户', required=True)
        return_date = _date(data.get('returnDate'))
        original_order_number = _text(data.get('originalOrderNumber'), 80)
        if not original_order_number:
            raise ValueError('原订单号不能为空')
        refund_amount = _money(data.get('refundAmount'), '本次退款')
        if refund_amount < 0:
            raise ValueError('本次退款不能小于0')
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                store, _customer = _validate_store_customer(conn, store_id, customer_id)
                items = _normalize_items(conn, data, product_type)
                totals = _return_totals(items)
                return_amount = _resolve_return_amount(
                    data,
                    totals['item_amount'],
                )
                if refund_amount > return_amount:
                    raise ValueError('本次退款不能超过应退金额')
                now = _now()
                return_number = _text(data.get('returnNumber'), 60) or _next_return_number(conn, return_date)
                if conn.execute('SELECT 1 FROM return_orders WHERE return_number = ?', (return_number,)).fetchone():
                    raise ValueError('退货单号已存在')
                writeoff_amount = return_amount - refund_amount
                cursor = conn.execute(
                    '''INSERT INTO return_orders (
                        return_number, original_order_number, return_date, store_id, customer_id,
                        product_type, tax_enabled, total_quantity, total_packages, total_amount,
                        total_tax_amount, total_tax_included_amount, refund_amount, writeoff_amount,
                        debt_before, debt_after, settlement_account, sales_person, creator, packaging,
                        remark, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, ?, 'draft', ?, ?)''',
                    (return_number, original_order_number, return_date, store_id, customer_id,
                     product_type, int(bool(data.get('taxEnabled'))), float(totals['total_quantity']),
                     float(totals['total_packages']), float(return_amount), float(totals['total_tax_amount']),
                     float(totals['total_tax_included']), float(refund_amount), float(writeoff_amount),
                     _text(
                         resolve_settlement_account(
                             conn,
                             store['id'],
                             data.get('settlementAccount'),
                             f"{store['name']}结算账户",
                         ),
                         120,
                     ),
                     _text(data.get('salesPerson'), 80), _text(data.get('creator'), 80),
                     _text(data.get('packaging'), 80), _text(data.get('remark'), 1000), now, now),
                )
                return_id = cursor.lastrowid
                _insert_return_items(conn, return_id, items)
                result = _serialize_return(conn, return_id)
                create_audit_notifications(
                    conn,
                    "return_order",
                    return_id,
                    return_number,
                    f"退货单 {return_number} 已提交，请及时审核。",
                )
        return jsonify({'success': True, 'message': '退货单草稿保存成功，请审核后计入客户流水和库存',
                        'returnNumber': result['returnNumber'], 'returnId': result['id'], 'returnOrder': result}), 201
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        return jsonify({'success': False, 'message': f'保存退货单失败：{exc}'}), 500


@returns_bp.route('/<int:return_id>', methods=['PUT'])
@require_admin_permission('admin.sales.return.edit')
def update_return_draft(return_id):
    data = request.get_json(silent=True) or {}
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                current = conn.execute('SELECT * FROM return_orders WHERE id = ?', (return_id,)).fetchone()
                if not current:
                    return jsonify({'success': False, 'message': '退货单不存在'}), 404
                if current['status'] in ('audited', 'completed') or current['account_transaction_id']:
                    return jsonify({'success': False, 'message': '已审核单据不能修改，请先反审核'}), 409
                product_type = _text(data.get('productType'), 30) or current['product_type'] or 'finished-product'
                if product_type not in ('finished-product', 'raw-material'):
                    raise ValueError('商品类型无效')
                store_id = _int(data.get('storeId'), '门店', required=True)
                customer_id = _int(data.get('customerId'), '客户', required=True)
                return_date = _date(data.get('returnDate'))
                original_order_number = _text(data.get('originalOrderNumber'), 80)
                if not original_order_number:
                    raise ValueError('原订单号不能为空')
                store, _customer = _validate_store_customer(conn, store_id, customer_id)
                items = _normalize_items(conn, data, product_type)
                totals = _return_totals(items)
                return_amount = _resolve_return_amount(
                    data,
                    totals['item_amount'],
                )
                refund_amount = _money(data.get('refundAmount'), '本次退款')
                if refund_amount < 0 or refund_amount > return_amount:
                    raise ValueError('本次退款不能超过应退金额')
                now = _now()
                writeoff_amount = return_amount - refund_amount
                conn.execute(
                    '''UPDATE return_orders SET original_order_number=?, return_date=?, store_id=?, customer_id=?,
                       product_type=?, tax_enabled=?, total_quantity=?, total_packages=?, total_amount=?,
                       total_tax_amount=?, total_tax_included_amount=?, refund_amount=?, writeoff_amount=?,
                       debt_before=0, debt_after=0, settlement_account=?, sales_person=?, creator=?, packaging=?,
                       remark=?, status='draft', account_transaction_id=NULL, updated_at=? WHERE id=?''',
                    (original_order_number, return_date, store_id, customer_id, product_type,
                     int(bool(data.get('taxEnabled'))), float(totals['total_quantity']), float(totals['total_packages']),
                     float(return_amount), float(totals['total_tax_amount']), float(totals['total_tax_included']),
                     float(refund_amount), float(writeoff_amount),
                     _text(
                         resolve_settlement_account(
                             conn,
                             store['id'],
                             data.get('settlementAccount'),
                             f"{store['name']}结算账户",
                         ),
                         120,
                     ),
                     _text(data.get('salesPerson'), 80), _text(data.get('creator'), 80), _text(data.get('packaging'), 80),
                     _text(data.get('remark'), 1000), now, return_id),
                )
                conn.execute('DELETE FROM return_order_items WHERE return_id = ?', (return_id,))
                _insert_return_items(conn, return_id, items)
                result = _serialize_return(conn, return_id)
        return jsonify({'success': True, 'message': '退货单草稿已更新', 'returnOrder': result})
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        return jsonify({'success': False, 'message': f'更新退货单失败：{exc}'}), 500


@returns_bp.route('/<int:return_id>/audit', methods=['POST'])
@require_admin_permission(ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["return_order"])
def audit_return(return_id):
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                row = conn.execute('SELECT * FROM return_orders WHERE id = ?', (return_id,)).fetchone()
                if not row:
                    return jsonify({'success': False, 'message': '退货单不存在'}), 404
                if row['status'] in ('audited', 'completed') or row['account_transaction_id']:
                    return jsonify({'success': False, 'message': '退货单已审核'}), 409
                store, customer = _validate_store_customer(conn, row['store_id'], row['customer_id'])
                return_amount = _money(row['total_amount'], '应退金额')
                refund_amount = _money(row['refund_amount'], '本次退款')
                if return_amount < 0:
                    raise ValueError('应退金额不能小于0')
                if refund_amount < 0:
                    raise ValueError('本次退款不能小于0')
                items = conn.execute('SELECT * FROM return_order_items WHERE return_id = ? ORDER BY line_no, id', (return_id,)).fetchall()
                if not items:
                    raise ValueError('退货单没有商品明细')
                for item_row in items:
                    item = dict(item_row)
                    item['quantity'] = Decimal(str(item.get('quantity') or 0))
                    item['price'] = Decimal(str(item.get('price') or 0))
                    item['amount'] = Decimal(str(item.get('amount') or 0))
                    item['tax_rate'] = Decimal(str(item.get('tax_rate') or 0))
                    _post_return_inventory(conn, return_id, row['return_number'], store['id'], item_row['id'], item)
                debt_before, debt_after, _writeoff = _create_return_transaction(
                    conn, row, customer, return_amount, refund_amount, _now()
                )
                adjust_bank_account_balance(
                    conn,
                    row['store_id'],
                    row['settlement_account'],
                    -refund_amount,
                )
                complete_audit_notifications(conn, "return_order", return_id)
                result = _serialize_return(conn, return_id)
        return jsonify({'success': True, 'message': f'退货单已审核，应退金额 {return_amount:.2f} 元，核销客户应收 {_writeoff:.2f} 元，本次退款 {refund_amount:.2f} 元并返还库存',
                        'debtBefore': float(debt_before), 'debtAfter': float(debt_after), 'returnOrder': result})
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 409
    except Exception as exc:
        return jsonify({'success': False, 'message': f'审核退货单失败：{exc}'}), 500


@returns_bp.route('/<int:return_id>/reverse-audit', methods=['POST'])
@require_admin_permission('admin.sales.return.reverse_audit')
def reverse_audit_return(return_id):
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                row = conn.execute('SELECT * FROM return_orders WHERE id = ?', (return_id,)).fetchone()
                if not row:
                    return jsonify({'success': False, 'message': '退货单不存在'}), 404
                if row['status'] not in ('audited', 'completed') or not row['account_transaction_id']:
                    return jsonify({'success': False, 'message': '退货单尚未审核'}), 409
                tx = conn.execute("SELECT * FROM customer_account_transactions WHERE id = ? AND status = 'active'", (row['account_transaction_id'],)).fetchone()
                customer = conn.execute('SELECT * FROM customers WHERE id = ?', (row['customer_id'],)).fetchone()
                if not tx or not customer:
                    return jsonify({'success': False, 'message': '审核流水不存在，无法反审核'}), 409
                _reverse_return_inventory(conn, return_id, row['return_number'])
                receivable_reversal = -_money(tx['receivable_change'])
                debt_after = (_money(customer['receivable']) + receivable_reversal).quantize(
                    _MONEY_QUANT, rounding=ROUND_HALF_UP
                )
                now = _now()
                adjust_bank_account_balance(
                    conn,
                    row['store_id'],
                    row['settlement_account'],
                    _money(row['refund_amount']),
                )
                conn.execute('UPDATE customers SET receivable = ?, updated_at = ? WHERE id = ?', (float(debt_after), now, customer['id']))
                conn.execute("UPDATE customer_account_transactions SET status = 'reversed', reversed_at = ? WHERE id = ?", (now, tx['id']))
                conn.execute("UPDATE return_orders SET status='draft', account_transaction_id=NULL, debt_before=0, debt_after=0, updated_at=? WHERE id=?", (now, return_id))
                create_audit_notifications(
                    conn,
                    "return_order",
                    return_id,
                    row["return_number"],
                    f"退货单 {row['return_number']} 已反审核，请重新审核。",
                    event_version=f"reverse:{now}",
                )
                result = _serialize_return(conn, return_id)
        return jsonify({'success': True, 'message': '退货单已反审核，客户流水和库存已恢复', 'returnOrder': result})
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 409
    except Exception as exc:
        return jsonify({'success': False, 'message': f'反审核退货单失败：{exc}'}), 500


@returns_bp.route('/<int:return_id>', methods=['DELETE'])
@require_admin_permission('admin.sales.return.delete')
def delete_return_draft(return_id):
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                item = conn.execute('SELECT * FROM return_orders WHERE id = ?', (return_id,)).fetchone()
                if not item:
                    return jsonify({'success': False, 'message': '退货单不存在'}), 404
                if item['status'] in ('audited', 'completed') or item['account_transaction_id']:
                    return jsonify({'success': False, 'message': '已审核单据不能删除，请先反审核'}), 409
                complete_audit_notifications(conn, "return_order", return_id)
                conn.execute('DELETE FROM return_order_items WHERE return_id = ?', (return_id,))
                conn.execute('DELETE FROM return_orders WHERE id = ?', (return_id,))
        return jsonify({'success': True, 'message': '退货单草稿已删除'})
    except Exception as exc:
        return jsonify({'success': False, 'message': f'删除退货单失败：{exc}'}), 500


@returns_bp.route('/legacy-delete/<int:return_id>', methods=['DELETE'])
@require_admin_permission('admin.sales.return.delete')
@require_admin_permission('admin.sales.return.reverse_audit')
def delete_return(return_id):
    """删除退货单并反向恢复客户应收，仅允许撤销最近的账户流水。"""
    now = _now()
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                item = conn.execute(
                    'SELECT * FROM return_orders WHERE id = ?', (return_id,)
                ).fetchone()
                if not item:
                    return jsonify({'success': False, 'message': '退货单不存在'}), 404
                transaction = conn.execute(
                    '''
                    SELECT * FROM customer_account_transactions
                    WHERE id = ? AND transaction_type = 'customer_return'
                      AND status = 'active'
                    ''',
                    (item['account_transaction_id'],),
                ).fetchone()
                customer = conn.execute(
                    'SELECT * FROM customers WHERE id = ?', (item['customer_id'],)
                ).fetchone()
                if not transaction or not customer:
                    return jsonify({'success': False, 'message': '退货单账户流水不存在'}), 409
                current_debt = _money(customer['receivable'])
                receivable_reversal = -_money(transaction['receivable_change'])
                if current_debt + receivable_reversal < 0:
                    return jsonify({'success': False, 'message': '客户应收状态异常，无法撤销'}), 409
                debt_after = current_debt + receivable_reversal
                _reverse_return_inventory(conn, return_id, item['return_number'])
                conn.execute(
                    'UPDATE customers SET receivable = ?, updated_at = ? WHERE id = ?',
                    (float(debt_after), now, customer['id']),
                )
                conn.execute(
                    '''
                    UPDATE customer_account_transactions
                    SET status = 'reversed', reversed_at = ?
                    WHERE id = ?
                    ''',
                    (now, transaction['id']),
                )
                conn.execute('DELETE FROM return_orders WHERE id = ?', (return_id,))
        return jsonify({'success': True, 'message': '退货单已删除，客户应收和库存已恢复'})
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 409
    except Exception as exc:
        return jsonify({'success': False, 'message': f'删除退货单失败：{exc}'}), 500
