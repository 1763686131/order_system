"""
仓库管理 API 路由
"""
from flask import Blueprint, request, jsonify
from datetime import datetime
import sqlite3
from utils.auth import get_current_user, require_admin_permission, require_any_permission
from utils.access_scope import can_access_scope
from utils.db_helper import (
    read_warehouse_category_product_counts,
    read_warehouses,
    write_warehouses,
)

warehouses_bp = Blueprint('warehouses', __name__, url_prefix='/api/warehouses')

_WAREHOUSE_READ_PERMISSIONS = (
    'admin.route.inventory.warehouse', 'admin.route.inventory.products',
    'admin.route.inventory.materials', 'admin.route.inventory.stock_in',
    'admin.route.inventory.stock_out', 'admin.route.inventory.material_outbounds',
    'admin.route.inventory.stocktakes', 'admin.route.inventory.transfers',
    'admin.route.sales.orders', 'admin.route.sales.returns',
    'admin.route.purchase.orders', 'admin.route.purchase.inbound',
    'admin.route.purchase.returns', 'admin.route.purchase.invoices',
    'admin.route.system.roles', 'admin.employee.read',
    'touch.order.read', 'touch.material.read', 'touch.material.create',
)


def _warehouse_in_scope(warehouse):
    user = get_current_user()
    return can_access_scope(user, 'store', warehouse.get('storeId')) and can_access_scope(user, 'warehouse', warehouse['id'])


def _category_with_product_count(warehouse_id, category, product_counts):
    count = product_counts[(str(warehouse_id), str(category.get('id')))]
    return {**category, 'productCount': count}


def _warehouse_with_product_counts(warehouse, product_counts):
    categories = warehouse.get('categories')
    if not isinstance(categories, list):
        return warehouse
    return {
        **warehouse,
        'categories': [
            _category_with_product_count(warehouse['id'], category, product_counts)
            if isinstance(category, dict) else category
            for category in categories
        ],
    }


@warehouses_bp.route('', methods=['GET'])
@require_any_permission(*_WAREHOUSE_READ_PERMISSIONS)
def get_warehouses():
    """获取所有仓库列表"""
    try:
        store_id = request.args.get('storeId')
        warehouses = [warehouse for warehouse in read_warehouses() if _warehouse_in_scope(warehouse)]

        # 如果指定了门店ID，只返回该门店的仓库
        if store_id:
            warehouses = [w for w in warehouses if w.get('storeId') == int(store_id)]

        product_counts = read_warehouse_category_product_counts()
        return jsonify([
            _warehouse_with_product_counts(warehouse, product_counts) for warehouse in warehouses
        ])
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@warehouses_bp.route('/<int:warehouse_id>', methods=['GET'])
@require_any_permission(*_WAREHOUSE_READ_PERMISSIONS)
def get_warehouse(warehouse_id):
    """获取单个仓库详情"""
    try:
        warehouses = read_warehouses()
        warehouse = next((w for w in warehouses if w['id'] == warehouse_id), None)

        if not warehouse:
            return jsonify({'error': '仓库不存在'}), 404

        if not _warehouse_in_scope(warehouse):
            return jsonify({'error': '无权访问该仓库'}), 403

        product_counts = read_warehouse_category_product_counts()
        return jsonify(_warehouse_with_product_counts(warehouse, product_counts))
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@warehouses_bp.route('', methods=['POST'])
@require_admin_permission('admin.inventory.warehouse.create')
def create_warehouse():
    """新增仓库"""
    try:
        data = request.get_json()
        code = data.get('code')
        name = data.get('name')
        store_id = data.get('storeId')
        remark = data.get('remark', '')

        if not code or not name or not store_id:
            return jsonify({'error': '仓库ID、名称和门店ID为必填项'}), 400

        if not can_access_scope(get_current_user(), 'store', store_id):
            return jsonify({'error': '无权访问该门店'}), 403

        warehouses = read_warehouses()

        # 检查仓库编号是否已存在
        if any(w['code'] == code for w in warehouses):
            return jsonify({'error': '仓库ID已存在'}), 400

        # 生成新的仓库ID
        new_id = max([w['id'] for w in warehouses], default=0) + 1

        new_warehouse = {
            'id': new_id,
            'code': code,
            'name': name,
            'storeId': int(store_id),
            'remark': remark,
            'status': 'active',
            'created_at': datetime.now().strftime('%Y-%m-%d'),
            'updated_at': datetime.now().strftime('%Y-%m-%d'),
            'categories': []
        }

        warehouses.append(new_warehouse)
        write_warehouses(warehouses)

        return jsonify(new_warehouse), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@warehouses_bp.route('/<int:warehouse_id>', methods=['PUT'])
@require_admin_permission('admin.inventory.warehouse.edit')
def update_warehouse(warehouse_id):
    """修改仓库"""
    try:
        data = request.get_json()
        warehouses = read_warehouses()

        warehouse = next((w for w in warehouses if w['id'] == warehouse_id), None)
        if not warehouse:
            return jsonify({'error': '仓库不存在'}), 404

        if not _warehouse_in_scope(warehouse) or (data.get('storeId') and not can_access_scope(get_current_user(), 'store', data['storeId'])):
            return jsonify({'error': '无权访问该门店或仓库'}), 403

        # 检查仓库编号是否与其他仓库重复
        code = data.get('code')
        if code and any(w['code'] == code and w['id'] != warehouse_id for w in warehouses):
            return jsonify({'error': '仓库ID已存在'}), 400

        # 更新仓库信息
        if code:
            warehouse['code'] = code
        if data.get('name'):
            warehouse['name'] = data.get('name')
        if data.get('storeId'):
            warehouse['storeId'] = int(data.get('storeId'))
        if 'remark' in data:
            warehouse['remark'] = data.get('remark')
        if data.get('status'):
            warehouse['status'] = data.get('status')

        warehouse['updated_at'] = datetime.now().strftime('%Y-%m-%d')

        response = _warehouse_with_product_counts(warehouse, read_warehouse_category_product_counts())
        write_warehouses(warehouses)
        return jsonify(response)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@warehouses_bp.route('/<int:warehouse_id>', methods=['DELETE'])
@require_admin_permission('admin.inventory.warehouse.delete')
def delete_warehouse(warehouse_id):
    """删除仓库"""
    try:
        warehouses = read_warehouses()
        warehouse_index = next((i for i, w in enumerate(warehouses) if w['id'] == warehouse_id), None)

        if warehouse_index is None:
            return jsonify({'error': '仓库不存在'}), 404

        if not _warehouse_in_scope(warehouses[warehouse_index]):
            return jsonify({'error': '无权访问该仓库'}), 403

        warehouses.pop(warehouse_index)
        try:
            write_warehouses(warehouses)
        except sqlite3.IntegrityError as error:
            if 'FOREIGN KEY constraint failed' not in str(error):
                raise
            return jsonify({'error': '仓库仍有关联的订单、商品等业务数据，不能删除。'}), 409

        return jsonify({'message': '删除成功'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@warehouses_bp.route('/<int:warehouse_id>/categories', methods=['POST'])
@require_admin_permission('admin.inventory.warehouse_category.create')
def create_category(warehouse_id):
    """新增仓库分类"""
    try:
        data = request.get_json()
        name = data.get('name')
        code = data.get('code')

        if not name:
            return jsonify({'error': '分类名称为必填项'}), 400

        warehouses = read_warehouses()
        warehouse = next((w for w in warehouses if w['id'] == warehouse_id), None)

        if not warehouse:
            return jsonify({'error': '仓库不存在'}), 404

        if not _warehouse_in_scope(warehouse):
            return jsonify({'error': '无权访问该仓库'}), 403

        # 生成新的分类ID
        categories = warehouse.get('categories', [])
        new_id = max([c['id'] for c in categories], default=warehouse_id * 100) + 1

        new_category = {
            'id': new_id,
            'name': name,
            'code': code if code else f'CAT{new_id}',
            'created_at': datetime.now().strftime('%Y-%m-%d')
        }

        categories.append(new_category)
        warehouse['categories'] = categories
        warehouse['updated_at'] = datetime.now().strftime('%Y-%m-%d')

        response = _category_with_product_count(
            warehouse_id, new_category, read_warehouse_category_product_counts()
        )
        write_warehouses(warehouses)
        return jsonify(response), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@warehouses_bp.route('/<int:warehouse_id>/categories/<int:category_id>', methods=['PUT'])
@require_admin_permission('admin.inventory.warehouse_category.edit')
def update_category(warehouse_id, category_id):
    """修改仓库分类"""
    try:
        data = request.get_json()
        warehouses = read_warehouses()
        warehouse = next((w for w in warehouses if w['id'] == warehouse_id), None)

        if not warehouse:
            return jsonify({'error': '仓库不存在'}), 404

        if not _warehouse_in_scope(warehouse):
            return jsonify({'error': '无权访问该仓库'}), 403

        category = next((c for c in warehouse.get('categories', []) if c['id'] == category_id), None)
        if not category:
            return jsonify({'error': '分类不存在'}), 404

        if data.get('name'):
            category['name'] = data.get('name')
        if data.get('code'):
            category['code'] = data.get('code')

        warehouse['updated_at'] = datetime.now().strftime('%Y-%m-%d')

        response = _category_with_product_count(
            warehouse_id, category, read_warehouse_category_product_counts()
        )
        write_warehouses(warehouses)
        return jsonify(response)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@warehouses_bp.route('/<int:warehouse_id>/categories/<int:category_id>', methods=['DELETE'])
@require_admin_permission('admin.inventory.warehouse_category.delete')
def delete_category(warehouse_id, category_id):
    """删除仓库分类"""
    try:
        warehouses = read_warehouses()
        warehouse = next((w for w in warehouses if w['id'] == warehouse_id), None)

        if not warehouse:
            return jsonify({'error': '仓库不存在'}), 404

        if not _warehouse_in_scope(warehouse):
            return jsonify({'error': '无权访问该仓库'}), 403

        categories = warehouse.get('categories', [])
        category_index = next((i for i, c in enumerate(categories) if c['id'] == category_id), None)

        if category_index is None:
            return jsonify({'error': '分类不存在'}), 404

        categories.pop(category_index)
        warehouse['categories'] = categories
        warehouse['updated_at'] = datetime.now().strftime('%Y-%m-%d')

        write_warehouses(warehouses)
        return jsonify({'message': '删除成功'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
