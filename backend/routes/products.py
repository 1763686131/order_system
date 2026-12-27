"""
商品和单位管理 API 路由
"""
from flask import Blueprint, request, jsonify
from datetime import datetime
from math import isfinite

from routes.stock_inbounds import read_finished_inventory, stock_read_filters
from utils.access_scope import can_access_scope
from utils.auth import get_current_user, require_admin_permission, require_any_permission
from utils.db import get_db
from utils.db_helper import read_products, write_products
from utils.sales_stock import positive_id

products_bp = Blueprint('products', __name__, url_prefix='/api/products')

_PRODUCT_READ_PERMISSIONS = (
    'admin.route.inventory.products', 'admin.route.inventory.materials',
    'admin.route.inventory.stock_in', 'admin.route.inventory.stock_out',
    'admin.route.inventory.stocktakes', 'admin.route.inventory.transfers',
    'admin.route.inventory.material_outbounds', 'admin.route.sales.orders',
    'admin.route.sales.returns', 'admin.route.sales.logistics',
    'admin.route.purchase.orders', 'admin.route.purchase.inbound',
    'admin.route.purchase.returns', 'admin.route.purchase.invoices',
    'touch.order.read', 'touch.material.read', 'touch.material.create',
)

# ==================== 单位管理 ====================

@products_bp.route('/units', methods=['GET'])
@require_any_permission(*_PRODUCT_READ_PERMISSIONS)
def get_units():
    """获取计量单位和包装，两个列表保持分离。"""
    data = read_products()
    return jsonify(data.get('units', []))


def _get_unit_groups():
    data = read_products()
    groups = data.get('units') or {}
    if isinstance(groups, list):
        return {
            'measurements': groups,
            'packagings': []
        }
    return groups


@products_bp.route('/units/measurements', methods=['GET'])
@require_any_permission(*_PRODUCT_READ_PERMISSIONS)
def get_measurement_units():
    """只获取商品计量单位。"""
    return jsonify(_get_unit_groups().get('measurements', []))


@products_bp.route('/units/packagings', methods=['GET'])
@require_any_permission(*_PRODUCT_READ_PERMISSIONS)
def get_packaging_units():
    """只获取订单包装。"""
    return jsonify(_get_unit_groups().get('packagings', []))


@products_bp.route('/units', methods=['POST'])
@require_admin_permission('admin.inventory.unit.create')
def add_unit():
    """添加计量单位或包装。"""
    req_data = request.json or {}
    data = read_products()
    unit_groups = data.get('units') or {}
    if isinstance(unit_groups, list):
        unit_groups = {'measurements': unit_groups, 'packagings': []}

    measurements = unit_groups.get('measurements', [])
    packagings = unit_groups.get('packagings', [])
    unit_type = req_data.get('type') or req_data.get('unitType') or 'measurement'
    target_units = packagings if unit_type == 'packaging' else measurements

    unit_name = req_data.get('name', '').strip()
    if not unit_name:
        return jsonify({'success': False, 'message': '名称不能为空'}), 400

    # 检查是否已存在
    if any(u['name'] == unit_name for u in target_units):
        return jsonify({'success': False, 'message': '该名称已存在'}), 400

    all_units = measurements + packagings
    new_unit = {
        'id': max([u['id'] for u in all_units], default=0) + 1,
        'name': unit_name,
        'unit_type': 'packaging' if unit_type == 'packaging' else 'measurement',
        'createdAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

    target_units.append(new_unit)
    data['units'] = {
        'measurements': measurements,
        'packagings': packagings
    }
    write_products({'units': data['units']})

    return jsonify({'success': True, 'unit': new_unit})

@products_bp.route('/units/<int:unit_id>', methods=['DELETE'])
@require_admin_permission('admin.inventory.unit.delete')
def delete_unit(unit_id):
    """删除计量单位或包装。"""
    data = read_products()
    unit_groups = data.get('units') or {}
    if isinstance(unit_groups, list):
        unit_groups = {'measurements': unit_groups, 'packagings': []}

    measurements = unit_groups.get('measurements', [])
    packagings = unit_groups.get('packagings', [])
    all_units = measurements + packagings

    if not any(unit.get('id') == unit_id for unit in all_units):
        return jsonify({'success': False, 'message': '记录不存在'}), 404

    data['units'] = {
        'measurements': [
            unit for unit in measurements if unit['id'] != unit_id
        ],
        'packagings': [
            unit for unit in packagings if unit['id'] != unit_id
        ]
    }
    write_products({'units': data['units']})

    return jsonify({'success': True, 'message': '删除成功'})

# ==================== 属性管理 ====================

@products_bp.route('/attributes', methods=['GET'])
@require_any_permission(*_PRODUCT_READ_PERMISSIONS)
def get_attributes():
    """获取所有属性"""
    data = read_products()
    return jsonify(data.get('attributes', []))

@products_bp.route('/attributes', methods=['POST'])
@require_admin_permission('admin.inventory.attribute.create')
def add_attribute():
    """添加属性"""
    req_data = request.json
    data = read_products()
    attributes = data.get('attributes', [])

    attr_name = req_data.get('name', '').strip()
    if not attr_name:
        return jsonify({'success': False, 'message': '属性名称不能为空'}), 400

    # 检查是否已存在
    if any(a['name'] == attr_name for a in attributes):
        return jsonify({'success': False, 'message': '该属性已存在'}), 400

    new_attr = {
        'id': max([a['id'] for a in attributes], default=0) + 1,
        'name': attr_name,
        'options': [],
        'createdAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

    attributes.append(new_attr)
    data['attributes'] = attributes
    write_products({'attributes': data['attributes']})

    return jsonify({'success': True, 'attribute': new_attr})

@products_bp.route('/attributes/<int:attr_id>', methods=['PUT'])
@require_admin_permission('admin.inventory.attribute.edit')
def update_attribute(attr_id):
    """更新属性"""
    req_data = request.json
    data = read_products()
    attributes = data.get('attributes', [])
    found = False

    for attr in attributes:
        if attr['id'] == attr_id:
            found = True
            if 'name' in req_data:
                attr['name'] = req_data['name']
            if 'options' in req_data:
                attr['options'] = req_data['options']
            attr['updatedAt'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            break

    if not found:
        return jsonify({'success': False, 'message': '属性不存在'}), 404

    data['attributes'] = attributes
    write_products({'attributes': data['attributes']})

    return jsonify({'success': True})

@products_bp.route('/attributes/<int:attr_id>', methods=['DELETE'])
@require_admin_permission('admin.inventory.attribute.delete')
def delete_attribute(attr_id):
    """删除属性"""
    data = read_products()
    attributes = data.get('attributes', [])

    if not any(attr.get('id') == attr_id for attr in attributes):
        return jsonify({'success': False, 'message': '属性不存在'}), 404

    data['attributes'] = [a for a in attributes if a['id'] != attr_id]
    write_products({'attributes': data['attributes']})

    return jsonify({'success': True, 'message': '删除成功'})

@products_bp.route('/attributes/<int:attr_id>/options', methods=['POST'])
@require_admin_permission('admin.inventory.attribute.create')
def add_attribute_option(attr_id):
    """添加属性选项"""
    req_data = request.json
    data = read_products()
    attributes = data.get('attributes', [])

    option_name = req_data.get('name', '').strip()
    if not option_name:
        return jsonify({'success': False, 'message': '选项名称不能为空'}), 400

    new_option = None
    for attr in attributes:
        if attr['id'] == attr_id:
            # 检查选项是否已存在
            if any(opt['name'] == option_name for opt in attr['options']):
                return jsonify({'success': False, 'message': '该选项已存在'}), 400

            new_option = {
                'id': max([opt['id'] for opt in attr['options']], default=attr_id * 100) + 1,
                'name': option_name
            }
            attr['options'].append(new_option)
            break

    if new_option is None:
        return jsonify({'success': False, 'message': '属性不存在'}), 404

    data['attributes'] = attributes
    write_products({'attributes': data['attributes']})

    return jsonify({'success': True, 'option': new_option})

@products_bp.route('/attributes/<int:attr_id>/options/<int:option_id>', methods=['DELETE'])
@require_admin_permission('admin.inventory.attribute.delete')
def delete_attribute_option(attr_id, option_id):
    """删除属性选项"""
    data = read_products()
    attributes = data.get('attributes', [])

    found_attribute = False
    found_option = False
    for attr in attributes:
        if attr['id'] == attr_id:
            found_attribute = True
            found_option = any(opt.get('id') == option_id for opt in attr['options'])
            attr['options'] = [opt for opt in attr['options'] if opt['id'] != option_id]
            break

    if not found_attribute:
        return jsonify({'success': False, 'message': '属性不存在'}), 404
    if not found_option:
        return jsonify({'success': False, 'message': '属性选项不存在'}), 404

    data['attributes'] = attributes
    write_products({'attributes': data['attributes']})

    return jsonify({'success': True, 'message': '删除成功'})

# ==================== 商品管理 ====================

@products_bp.route('', methods=['GET'])
@require_any_permission(*_PRODUCT_READ_PERMISSIONS)
def get_products():
    """获取所有商品"""
    data = read_products()
    return jsonify(data.get('products', []))


def _normalize_attribute_combinations(combinations, previous=None):
    """Keep stable, product-local IDs and valid unit conversions on variants."""
    if not isinstance(combinations, list):
        return []

    previous_by_name = {
        str(combo.get('name') or '').strip(): combo
        for combo in (previous or [])
        if isinstance(combo, dict) and str(combo.get('name') or '').strip()
    }
    known_ids = []
    for combo in [*(previous or []), *combinations]:
        if not isinstance(combo, dict):
            continue
        try:
            value = int(combo.get('id'))
        except (TypeError, ValueError):
            continue
        if value > 0:
            known_ids.append(value)
    next_id = max(known_ids, default=0) + 1
    used_ids = set()
    normalized = []

    for raw_combo in combinations:
        if not isinstance(raw_combo, dict):
            continue
        combo = dict(raw_combo)
        name = str(combo.get('name') or '').strip()
        try:
            variant_id = int(combo.get('id'))
        except (TypeError, ValueError):
            variant_id = 0
        if variant_id <= 0:
            try:
                variant_id = int(previous_by_name.get(name, {}).get('id'))
            except (TypeError, ValueError):
                variant_id = 0
        if variant_id <= 0 or variant_id in used_ids:
            while next_id in used_ids:
                next_id += 1
            variant_id = next_id
            next_id += 1
        used_ids.add(variant_id)
        combo['id'] = variant_id

        raw_conversions = combo.get('unitConversions')
        conversions = []
        if isinstance(raw_conversions, list):
            for conversion in raw_conversions:
                if not isinstance(conversion, dict):
                    continue
                try:
                    from_unit_id = int(conversion.get('fromUnitId'))
                    value = float(conversion.get('value'))
                except (TypeError, ValueError):
                    continue
                if from_unit_id > 0 and isfinite(value) and value > 0:
                    conversions.append({'fromUnitId': from_unit_id, 'value': value})
        combo['unitConversions'] = conversions
        normalized.append(combo)

    return normalized


def _variant_has_references(conn, product_id, variant_id):
    checks = (
        "SELECT 1 FROM stock_balances WHERE product_type = 'finished-product' AND product_id = ? AND variant_id = ? AND quantity <> 0 LIMIT 1",
        "SELECT 1 FROM stock_movements WHERE product_type = 'finished-product' AND product_id = ? AND variant_id = ? LIMIT 1",
        "SELECT 1 FROM stock_inbound_items WHERE product_type = 'finished-product' AND product_id = ? AND variant_id = ? LIMIT 1",
        "SELECT 1 FROM purchase_order_items WHERE product_type = 'finished-product' AND product_id = ? AND variant_id = ? LIMIT 1",
        "SELECT 1 FROM return_order_items WHERE product_type = 'finished-product' AND product_id = ? AND variant_id = ? LIMIT 1",
        "SELECT 1 FROM sales_stock_reservations WHERE product_id = ? AND variant_id = ? LIMIT 1",
    )
    return any(conn.execute(sql, (product_id, variant_id)).fetchone() for sql in checks)

@products_bp.route('', methods=['POST'])
@require_admin_permission('admin.inventory.product.create')
def add_product():
    """添加商品"""
    req_data = request.json
    data = read_products()
    products = data.get('products', [])

    new_product = {
        'id': max([p['id'] for p in products], default=0) + 1,
        'code': req_data.get('code', ''),
        'name': req_data.get('name', ''),
        'specification': req_data.get('specification', ''),
        'category': req_data.get('categoryId', ''),
        'unitId': req_data.get('unitId'),
        'enableMultiUnit': req_data.get('enableMultiUnit', False),
        'notes': req_data.get('notes', ''),
        'enabled': req_data.get('enabled', True),
        'warehouseId': req_data.get('warehouseId'),
        'storeIds': req_data.get('storeIds', []),
        'warehouseCategories': req_data.get('warehouseCategories', {}),
        'unitConversions': req_data.get('unitConversions', []),
        'enableAttributes': req_data.get('enableAttributes', False),
        'attributeCombinations': _normalize_attribute_combinations(
            req_data.get('attributeCombinations', [])
        ),
        'createdAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

    write_products({'products': [new_product]})

    return jsonify({'success': True, 'product': new_product})

@products_bp.route('/<int:product_id>', methods=['PUT'])
@require_admin_permission('admin.inventory.product.edit')
def update_product(product_id):
    """更新商品"""
    req_data = request.json
    data = read_products()
    products = data.get('products', [])
    found = False
    with get_db() as conn:
        for product in products:
            if product['id'] != product_id:
                continue
            previous_combinations = product.get('attributeCombinations') or []
            next_combinations = _normalize_attribute_combinations(
                req_data.get('attributeCombinations', []), previous_combinations,
            )
            if product.get('enableAttributes') and not req_data.get('enableAttributes', False):
                has_referenced_variant = False
                for combo in previous_combinations:
                    if not isinstance(combo, dict):
                        continue
                    try:
                        variant_id = int(combo.get('id') or 0)
                    except (TypeError, ValueError):
                        continue
                    if variant_id > 0 and _variant_has_references(conn, product_id, variant_id):
                        has_referenced_variant = True
                        break
                if has_referenced_variant:
                    return jsonify({
                        'success': False,
                        'message': '该商品的规格已有库存或单据记录，不能停用属性。请先处理各规格库存。',
                    }), 409
            next_by_id = {
                int(combo['id']): combo for combo in next_combinations
                if isinstance(combo, dict) and int(combo.get('id') or 0) > 0
            }
            for previous in previous_combinations:
                if not isinstance(previous, dict):
                    continue
                try:
                    variant_id = int(previous.get('id') or 0)
                except (TypeError, ValueError):
                    continue
                if variant_id <= 0 or not _variant_has_references(conn, product_id, variant_id):
                    continue
                updated = next_by_id.get(variant_id)
                if updated is None:
                    return jsonify({
                        'success': False,
                        'message': f'规格“{previous.get("name") or variant_id}”已有库存或单据记录，不能删除。请停用该规格。',
                    }), 409
                if str(updated.get('name') or '').strip() != str(previous.get('name') or '').strip():
                    return jsonify({
                        'success': False,
                        'message': f'规格“{previous.get("name") or variant_id}”已有库存或单据记录，名称不能修改。请停用旧规格并新增规格。',
                    }), 409
            break

    for product in products:
        if product['id'] == product_id:
            found = True
            product['code'] = req_data.get('code', '')
            product['name'] = req_data.get('name', '')
            product['specification'] = req_data.get('specification', '')
            product['category'] = req_data.get('categoryId', '')
            product['unitId'] = req_data.get('unitId')
            product['enableMultiUnit'] = req_data.get('enableMultiUnit', False)
            product['notes'] = req_data.get('notes', '')
            product['enabled'] = req_data.get('enabled', True)
            product['warehouseId'] = req_data.get('warehouseId')
            product['storeIds'] = req_data.get('storeIds', [])
            product['warehouseCategories'] = req_data.get('warehouseCategories', {})
            product['unitConversions'] = req_data.get('unitConversions', [])
            product['enableAttributes'] = req_data.get('enableAttributes', False)
            product['attributeCombinations'] = next_combinations
            product['updatedAt'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            break

    if not found:
        return jsonify({'success': False, 'message': '商品不存在'}), 404

    updated_product = next(product for product in products if product['id'] == product_id)
    write_products({'products': [updated_product]})
    return jsonify({'success': True, 'product': updated_product})

@products_bp.route('/<int:product_id>', methods=['DELETE'])
@require_admin_permission('admin.inventory.product.delete')
def delete_product(product_id):
    """删除商品"""
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute('SELECT 1 FROM products WHERE id = ?', (product_id,)).fetchone() is None:
            return jsonify(success=False, message='商品不存在'), 404
        if any(conn.execute(sql, (product_id,)).fetchone() for sql in (
            'SELECT 1 FROM sales_stock_reservations WHERE product_id = ? LIMIT 1',
            "SELECT 1 FROM stock_balances WHERE product_type = 'finished-product' AND product_id = ? AND quantity <> 0 LIMIT 1",
            "SELECT 1 FROM stock_movements WHERE product_type = 'finished-product' AND product_id = ? LIMIT 1",
            'SELECT 1 FROM inventory WHERE product_id = ? AND stock <> 0',
        )):
            return jsonify(success=False, message='商品已有库存记录或销售预占，请改为停用'), 409
        conn.execute('DELETE FROM inventory WHERE product_id = ?', (product_id,))
        conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
    return jsonify({'success': True, 'message': '删除成功'})

# ==================== 库存管理 ====================

@products_bp.route('/inventory', methods=['GET'])
@require_any_permission(*_PRODUCT_READ_PERMISSIONS)
def get_inventory():
    """获取库存列表（带库存信息的商品数据）"""
    return jsonify(read_finished_inventory(**stock_read_filters()))


def _save_stock_limits(updates):
    if not isinstance(updates, list) or any(not isinstance(item, dict) for item in updates):
        raise ValueError('库存预警设置无效')
    if any('stock' in item for item in updates):
        raise ValueError('在库数量由入库、发货和退货单据更新。此接口只接受库存预警设置')
    user = get_current_user()
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        for item in updates:
            product_id = positive_id(item.get('productId'), '商品')
            product = conn.execute('''
                SELECT p.warehouse_id, w.store_id FROM products p LEFT JOIN warehouses w ON w.id = p.warehouse_id
                WHERE p.id = ?
            ''', (product_id,)).fetchone()
            if product is None or not all(can_access_scope(user, dimension, product[f'{dimension}_id'])
                                            for dimension in ('store', 'warehouse')):
                raise ValueError('商品不存在或无权操作其库存设置')
            minimum = float(item.get('minStock', 0))
            maximum = float(item.get('maxStock', 0))
            if any(not isfinite(value) or value < 0 for value in (minimum, maximum)):
                raise ValueError('库存预警阈值必须为有限的非负数')
            conn.execute('''
                INSERT INTO inventory (product_id, min_stock, max_stock) VALUES (?, ?, ?)
                ON CONFLICT(product_id) DO UPDATE SET min_stock = excluded.min_stock, max_stock = excluded.max_stock
            ''', (product_id, minimum, maximum))

@products_bp.route('/inventory/<int:product_id>', methods=['PUT'])
@require_admin_permission('admin.inventory.product.edit')
def update_inventory(product_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(success=False, message='库存预警设置无效'), 400
    try:
        _save_stock_limits([{**payload, 'productId': product_id}])
    except (TypeError, ValueError) as error:
        return jsonify(success=False, message=str(error)), 400
    return jsonify(success=True, message='库存预警设置已保存')

@products_bp.route('/inventory/batch', methods=['PUT'])
@require_admin_permission('admin.inventory.product.edit')
def batch_update_inventory():
    payload = request.get_json(silent=True)
    updates = payload.get('updates') if isinstance(payload, dict) else None
    try:
        _save_stock_limits(updates)
    except (TypeError, ValueError) as error:
        return jsonify(success=False, message=str(error)), 400
    return jsonify(success=True, message=f'已更新 {len(updates)} 条库存预警设置')

@products_bp.route('/inventory/<int:product_id>', methods=['DELETE'])
@require_admin_permission('admin.inventory.product.delete')
def delete_inventory(product_id):
    try:
        _save_stock_limits([{'productId': product_id, 'minStock': 0, 'maxStock': 0}])
    except (TypeError, ValueError) as error:
        return jsonify(success=False, message=str(error)), 400
    return jsonify(success=True, message='库存预警设置已重置')
