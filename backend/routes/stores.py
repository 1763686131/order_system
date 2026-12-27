"""
门店管理 API 路由
100%从旧代码移植
"""
from flask import Blueprint, request, jsonify
from datetime import datetime
import sqlite3
from utils.db_helper import read_stores, write_stores
from utils.db import get_db
from utils.auth import get_current_user, require_admin_permission, require_any_permission
from utils.access_scope import can_access_scope, filter_records_by_scope
from utils.permission_catalog import ADMIN_ROUTE_BRANCH_PERMISSIONS

stores_bp = Blueprint('stores', __name__, url_prefix='/api/stores')

@stores_bp.route('', methods=['GET'])
@require_any_permission(
    'admin.route.system.stores', 'admin.route.system.roles', 'admin.employee.read', 'admin.department.read',
    'touch.order.read', 'touch.material.read',
    *[code for group in ('sales', 'purchase', 'inventory', 'finance')
      for code in ADMIN_ROUTE_BRANCH_PERMISSIONS[group].values()],
)
def get_stores():
    """获取所有门店"""
    stores = filter_records_by_scope(read_stores(), get_current_user(), 'store', lambda store: store['id'])
    return jsonify(stores)

@stores_bp.route('/<int:store_id>', methods=['GET'])
@require_any_permission(
    'admin.route.system.stores', 'admin.route.system.roles', 'admin.employee.read',
    'touch.order.read', 'touch.material.read',
    *[code for group in ('sales', 'purchase', 'inventory', 'finance')
      for code in ADMIN_ROUTE_BRANCH_PERMISSIONS[group].values()],
)
def get_store(store_id):
    if not can_access_scope(get_current_user(), 'store', store_id):
        return jsonify({'success': False, 'message': '无权访问该门店'}), 403
    """获取单个门店"""
    stores = read_stores()
    store = next((s for s in stores if s['id'] == store_id), None)
    if not store:
        return jsonify({'error': '门店不存在'}), 404
    return jsonify(store)

@stores_bp.route('', methods=['POST'])
@require_admin_permission('admin.route.system.stores')
@require_admin_permission('admin.system.store.create')
def create_store():
    """创建门店"""
    req_data = request.json
    stores = read_stores()

    code = req_data.get('code', '').strip()
    name = req_data.get('name', '').strip()

    if not code or not name:
        return jsonify({'error': '门店编码和名称不能为空'}), 400

    # 检查编码是否重复
    if any(s['code'] == code for s in stores):
        return jsonify({'error': '门店编码已存在'}), 400

    new_id = max([s['id'] for s in stores], default=0) + 1

    new_store = {
        'id': new_id,
        'code': code,
        'name': name,
        'status': req_data.get('status', 'active'),
        'remark': req_data.get('remark', ''),
        'color': req_data.get('color', '#ffffff'),
        'textColor': req_data.get('textColor', '#333333'),
        'created_at': datetime.now().strftime('%Y-%m-%d'),
        'updated_at': datetime.now().strftime('%Y-%m-%d')
    }

    stores.append(new_store)
    write_stores(stores)

    return jsonify({'success': True, 'store': new_store})

@stores_bp.route('/<int:store_id>', methods=['PUT'])
@require_admin_permission('admin.route.system.stores')
@require_admin_permission('admin.system.store.edit')
def update_store(store_id):
    if not can_access_scope(get_current_user(), 'store', store_id):
        return jsonify({'success': False, 'message': '无权操作该门店'}), 403
    """更新门店"""
    req_data = request.json
    stores = read_stores()

    store_index = next((i for i, s in enumerate(stores) if s['id'] == store_id), None)
    if store_index is None:
        return jsonify({'error': '门店不存在'}), 404

    code = req_data.get('code', '').strip()
    if code and any(s['code'] == code and s['id'] != store_id for s in stores):
        return jsonify({'error': '门店编码已存在'}), 400

    stores[store_index]['code'] = code if code else stores[store_index]['code']
    stores[store_index]['name'] = req_data.get('name', stores[store_index]['name'])
    stores[store_index]['status'] = req_data.get('status', stores[store_index]['status'])
    stores[store_index]['color'] = req_data.get('color', stores[store_index]['color'])
    stores[store_index]['textColor'] = req_data.get('textColor', stores[store_index]['textColor'])
    stores[store_index]['remark'] = req_data.get('remark', '')
    stores[store_index]['updated_at'] = datetime.now().strftime('%Y-%m-%d')

    write_stores(stores)

    return jsonify({'success': True, 'store': stores[store_index]})

@stores_bp.route('/<int:store_id>', methods=['DELETE'])
@require_admin_permission('admin.route.system.stores')
@require_admin_permission('admin.system.store.delete')
def delete_store(store_id):
    if not can_access_scope(get_current_user(), 'store', store_id):
        return jsonify({'success': False, 'message': '无权操作该门店'}), 403
    """删除门店"""
    try:
        with get_db() as conn:
            if conn.execute('SELECT id FROM stores WHERE id = ?', (store_id,)).fetchone() is None:
                return jsonify({'error': '门店不存在'}), 404

            order_count = conn.execute(
                'SELECT COUNT(*) AS count FROM orders WHERE store_id = ?',
                (store_id,)
            ).fetchone()['count']
            customer_count = conn.execute(
                'SELECT COUNT(*) AS count FROM customers WHERE store_id = ?',
                (store_id,)
            ).fetchone()['count']
            warehouse_count = conn.execute(
                'SELECT COUNT(*) AS count FROM warehouses WHERE store_id = ?',
                (store_id,)
            ).fetchone()['count']

            if order_count or customer_count or warehouse_count:
                return jsonify({
                    'error': (
                        f'门店已关联{order_count}条订单、{customer_count}个客户、'
                        f'{warehouse_count}个仓库，不能删除。如不再使用，请停用该门店。'
                    )
                }), 409

            conn.execute('DELETE FROM stores WHERE id = ?', (store_id,))
    except sqlite3.IntegrityError as error:
        if 'FOREIGN KEY constraint failed' not in str(error):
            raise
        return jsonify({
            'error': '门店仍有关联的业务数据，不能删除。如不再使用，请停用该门店。'
        }), 409

    return jsonify({'success': True, 'message': '删除成功'})
