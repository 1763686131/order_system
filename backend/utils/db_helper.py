"""
SQLite 数据库操作辅助函数（替代原 db_helper.py）
"""
import sqlite3
import json
from collections import Counter
from contextlib import contextmanager
from threading import Lock
from utils.db import get_db
from utils.sales_stock import stock_revision
from utils.store_visibility import ORDER_STORE_ID_SQL, active_store_sql

# 线程锁
users_lock = Lock()
products_lock = Lock()
customers_lock = Lock()


# ==========================================
# 用户相关
# ==========================================

def read_users():
    """Return compatibility user summaries without password material."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, username, display_name, avatar_url, status, created_at
            FROM users
            ORDER BY id
            """
        ).fetchall()
        users = []
        for row in rows:
            user = dict(row)
            user["name"] = user.pop("display_name", user["username"])
            user["permissions"] = []
            users.append(user)
        return users


def write_users(users_list):
    """The legacy bulk writer is intentionally disabled."""
    raise RuntimeError("Legacy user writes are disabled; use the account APIs.")


# ==========================================
# 门店相关
# ==========================================

def read_stores():
    """读取所有门店"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM stores ORDER BY id')
        rows = cursor.fetchall()
        stores = []
        for row in rows:
            store = dict(row)
            store['textColor'] = store.pop('text_color', '#333333')
            stores.append(store)
        return stores


def write_stores(stores_list):
    """新增或更新门店，兼容旧的列表式调用。"""
    with get_db() as conn:
        cursor = conn.cursor()

        for store in stores_list:
            cursor.execute('''
            INSERT INTO stores (
                id, code, name, status, remark, color,
                text_color, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                code = excluded.code,
                name = excluded.name,
                status = excluded.status,
                remark = excluded.remark,
                color = excluded.color,
                text_color = excluded.text_color,
                updated_at = excluded.updated_at
            ''', (
                store.get('id'),
                store.get('code', ''),
                store.get('name'),
                store.get('status', 'active'),
                store.get('remark', ''),
                store.get('color', '#ffffff'),
                store.get('textColor', store.get('text_color', '#333333')),
                store.get('created_at', ''),
                store.get('updated_at', '')
            ))

        store_ids = [store.get('id') for store in stores_list]
        if store_ids:
            placeholders = ', '.join('?' for _ in store_ids)
            cursor.execute(
                f'DELETE FROM stores WHERE id NOT IN ({placeholders})',
                store_ids
            )
        else:
            cursor.execute('DELETE FROM stores')


# ==========================================
# 仓库相关
# ==========================================

def read_warehouses():
    """读取所有仓库"""
    import json
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM warehouses ORDER BY id')
        rows = cursor.fetchall()
        warehouses = []
        for row in rows:
            warehouse = dict(row)
            # 将 store_id 转换为 storeId (前端使用驼峰命名)
            if 'store_id' in warehouse:
                warehouse['storeId'] = warehouse.pop('store_id')
            # 解析 categories JSON 字符串
            if 'categories' in warehouse and warehouse['categories']:
                try:
                    warehouse['categories'] = json.loads(warehouse['categories'])
                except:
                    warehouse['categories'] = []
            else:
                warehouse['categories'] = []
            warehouses.append(warehouse)
        return warehouses


def read_warehouse_category_product_counts():
    """按仓库和分类统计关联的成品与原材料档案。"""
    counts = Counter()
    with get_db() as conn:
        products = conn.execute("""
            SELECT warehouse_id, category, warehouse_categories FROM products
            UNION ALL
            SELECT warehouse_id, category, warehouse_categories FROM raw_material_products
        """)
        for warehouse_id, category_id, assignments_json in products:
            assignments = set()
            if warehouse_id is not None and category_id is not None:
                assignments.add((str(warehouse_id), str(category_id)))

            try:
                additional = json.loads(assignments_json or '{}')
            except (TypeError, ValueError):
                additional = None
            if isinstance(additional, dict):
                for assigned_warehouse, categories in additional.items():
                    if isinstance(categories, list):
                        assignments.update(
                            (assigned_warehouse, str(category)) for category in categories
                            if category is not None
                        )

            counts.update(assignments)
    return counts


def write_warehouses(warehouses_list):
    """新增或更新仓库，兼容旧的列表式调用。"""
    import json
    with get_db() as conn:
        cursor = conn.cursor()

        for warehouse in warehouses_list:
            # 处理 storeId -> store_id 转换
            store_id = warehouse.get('storeId') or warehouse.get('store_id')

            # 处理 categories
            categories = warehouse.get('categories', [])
            if isinstance(categories, list):
                categories = json.dumps(categories, ensure_ascii=False)

            cursor.execute('''
            INSERT INTO warehouses (
                id, code, name, store_id, address, manager, phone,
                status, remark, categories, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                code = excluded.code,
                name = excluded.name,
                store_id = excluded.store_id,
                address = excluded.address,
                manager = excluded.manager,
                phone = excluded.phone,
                status = excluded.status,
                remark = excluded.remark,
                categories = excluded.categories,
                updated_at = excluded.updated_at
            ''', (
                warehouse.get('id'),
                warehouse.get('code', ''),
                warehouse.get('name'),
                store_id,
                warehouse.get('address', ''),
                warehouse.get('manager', ''),
                warehouse.get('phone', ''),
                warehouse.get('status', 'active'),
                warehouse.get('remark', ''),
                categories,
                warehouse.get('created_at', ''),
                warehouse.get('updated_at', '')
            ))

        warehouse_ids = [warehouse.get('id') for warehouse in warehouses_list]
        if warehouse_ids:
            placeholders = ', '.join('?' for _ in warehouse_ids)
            cursor.execute(
                f'DELETE FROM warehouses WHERE id NOT IN ({placeholders})',
                warehouse_ids
            )
        else:
            cursor.execute('DELETE FROM warehouses')


# ==========================================
# 商品相关
# ==========================================

def read_products():
    """读取商品数据（兼容 JSON 格式）"""
    with get_db() as conn:
        from utils.system_settings import attribute_stock_merged
        merged = attribute_stock_merged(conn)
        cursor = conn.cursor()

        # 读取单位，并按类型拆成计量单位和包装。
        cursor.execute('SELECT * FROM units ORDER BY id')
        measurement_units = []
        packaging_units = []
        for row in cursor.fetchall():
            unit = dict(row)
            unit['createdAt'] = unit.pop('created_at', None)
            unit_type = unit.pop('unit_type', 'measurement') or 'measurement'
            if unit_type == 'packaging':
                packaging_units.append(unit)
            else:
                measurement_units.append(unit)

        # 读取属性
        cursor.execute('SELECT * FROM attributes ORDER BY id')
        attributes = []
        for row in cursor.fetchall():
            attr = dict(row)
            if attr.get('options'):
                attr['options'] = json.loads(attr['options'])
            attributes.append(attr)

        # 读取商品
        cursor.execute('SELECT * FROM products ORDER BY id')
        products = []
        for row in cursor.fetchall():
            product = dict(row)
            # 解析 JSON 字段
            for field in ['storeIds', 'warehouseCategories', 'unitConversions', 'attributeCombinations']:
                json_field = 'store_ids' if field == 'storeIds' else \
                            'warehouse_categories' if field == 'warehouseCategories' else \
                            'unit_conversions' if field == 'unitConversions' else \
                            'attribute_combinations'
                if product.get(json_field):
                    product[field] = json.loads(product[json_field])
                else:
                    product[field] = [] if field != 'warehouseCategories' else {}

            # 字段名转换（数据库用下划线，JSON 用驼峰）
            product['unitId'] = product.pop('unit_id')
            product['enableMultiUnit'] = product.pop('enable_multi_unit')
            product['warehouseId'] = product.pop('warehouse_id')
            product['enableAttributes'] = product.pop('enable_attributes')
            product['attributeStockMerged'] = merged
            product['createdAt'] = product.pop('created_at')
            product['updatedAt'] = product.pop('updated_at', None)

            products.append(product)

        # 读取库存
        cursor.execute('SELECT * FROM inventory')
        inventory = {}
        for row in cursor.fetchall():
            inv = dict(row)
            inventory[str(inv['product_id'])] = {
                'stock': inv['stock'],
                'minStock': inv['min_stock'],
                'maxStock': inv['max_stock'],
                'updatedAt': inv['updated_at']
            }

        return {
            'units': {
                'measurements': measurement_units,
                'packagings': packaging_units
            },
            'attributes': attributes,
            'products': products,
            'inventory': inventory
        }


def write_products(products_data):
    """Write catalog data without rewriting stock or alert thresholds."""
    with products_lock:
        with get_db() as conn:
            cursor = conn.cursor()

            # Unit and attribute edits pass their full collection. Products are
            # upserted here and deleted through their stock-checked endpoint.
            if 'units' in products_data:
                units_payload = products_data.get('units') or {}
                if isinstance(units_payload, list):
                    measurement_units = units_payload
                    packaging_units = []
                else:
                    measurement_units = (
                        units_payload.get('measurements')
                        or units_payload.get('units')
                        or []
                    )
                    packaging_units = (
                        units_payload.get('packagings')
                        or units_payload.get('packaging')
                        or []
                    )

                units = [
                    (unit, 'measurement')
                    for unit in measurement_units
                ] + [
                    (unit, 'packaging')
                    for unit in packaging_units
                ]
                unit_ids = []
                for unit, unit_type in units:
                    unit_id = unit.get('id')
                    if unit_id is None:
                        continue
                    unit_ids.append(int(unit_id))
                    cursor.execute(
                        '''
                        INSERT INTO units (id, name, unit_type, created_at)
                        VALUES (?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))
                        ON CONFLICT(id) DO UPDATE SET
                            name = excluded.name,
                            unit_type = excluded.unit_type
                        ''',
                        (
                            int(unit_id),
                            unit.get('name', ''),
                            unit_type,
                            unit.get('createdAt') or unit.get('created_at'),
                        )
                    )

                if unit_ids:
                    placeholders = ','.join('?' for _ in unit_ids)
                    cursor.execute(
                        f'''
                        DELETE FROM units
                        WHERE id NOT IN ({placeholders})
                          AND NOT EXISTS (
                              SELECT 1 FROM products
                              WHERE products.unit_id = units.id
                          )
                        ''',
                        unit_ids,
                    )
                else:
                    cursor.execute(
                        '''
                        DELETE FROM units
                        WHERE NOT EXISTS (
                            SELECT 1 FROM products
                            WHERE products.unit_id = units.id
                        )
                        '''
                    )

            if 'attributes' in products_data:
                attributes = products_data.get('attributes') or []
                attribute_ids = []
                for attribute in attributes:
                    attribute_id = attribute.get('id')
                    if attribute_id is None:
                        continue
                    attribute_ids.append(int(attribute_id))
                    cursor.execute(
                        '''
                        INSERT INTO attributes (
                            id, name, options, created_at, updated_at
                        )
                        VALUES (?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP), ?)
                        ON CONFLICT(id) DO UPDATE SET
                            name = excluded.name,
                            options = excluded.options,
                            updated_at = excluded.updated_at
                        ''',
                        (
                            int(attribute_id),
                            attribute.get('name', ''),
                            json.dumps(attribute.get('options', []), ensure_ascii=False),
                            attribute.get('createdAt') or attribute.get('created_at'),
                            attribute.get('updatedAt') or attribute.get('updated_at'),
                        )
                    )

                if attribute_ids:
                    placeholders = ','.join('?' for _ in attribute_ids)
                    cursor.execute(
                        f'DELETE FROM attributes WHERE id NOT IN ({placeholders})',
                        attribute_ids,
                    )
                else:
                    cursor.execute('DELETE FROM attributes')

            if 'products' in products_data:
                products = products_data.get('products') or []
                for product in products:
                    product_id = product.get('id')
                    if product_id is None:
                        continue
                    product_id = int(product_id)
                    cursor.execute('''
                    INSERT INTO products (
                        id, code, name, specification, category, unit_id,
                        enable_multi_unit, notes, enabled, warehouse_id, store_ids,
                        warehouse_categories, unit_conversions, enable_attributes,
                        attribute_combinations, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(id) DO UPDATE SET
                        code = excluded.code,
                        name = excluded.name,
                        specification = excluded.specification,
                        category = excluded.category,
                        unit_id = excluded.unit_id,
                        enable_multi_unit = excluded.enable_multi_unit,
                        notes = excluded.notes,
                        enabled = excluded.enabled,
                        warehouse_id = excluded.warehouse_id,
                        store_ids = excluded.store_ids,
                        warehouse_categories = excluded.warehouse_categories,
                        unit_conversions = excluded.unit_conversions,
                        enable_attributes = excluded.enable_attributes,
                        attribute_combinations = excluded.attribute_combinations,
                        updated_at = CURRENT_TIMESTAMP
                    ''', (
                        product_id,
                        product.get('code'),
                        product.get('name'),
                        product.get('specification'),
                        product.get('category', product.get('categoryId')),
                        product.get('unitId'),
                        int(bool(product.get('enableMultiUnit', False))),
                        product.get('notes', ''),
                        int(bool(product.get('enabled', True))),
                        product.get('warehouseId'),
                        json.dumps(
                            product.get('storeIds', product.get('store_ids', [])),
                            ensure_ascii=False,
                        ),
                        json.dumps(
                            product.get(
                                'warehouseCategories',
                                product.get('warehouse_categories', {}),
                            ),
                            ensure_ascii=False,
                        ),
                        json.dumps(
                            product.get(
                                'unitConversions',
                                product.get('unit_conversions', []),
                            ),
                            ensure_ascii=False,
                        ),
                        int(bool(product.get('enableAttributes', False))),
                        json.dumps(
                            product.get(
                                'attributeCombinations',
                                product.get('attribute_combinations', []),
                            ),
                            ensure_ascii=False,
                        ),
                        product.get('createdAt') or product.get('created_at'),
                    ))

# ==========================================
# 订单相关
# ==========================================

def serialize_order(row):
    order = dict(row)

    # 解析 JSON 字段。物流服务兼容旧数组、新字符串两种存储格式。
    for field in ['logistics_service', 'order_goods', 'freight_costs']:
        raw_value = order.get(field)
        if not raw_value:
            order[field] = []
            continue
        try:
            order[field] = json.loads(raw_value)
        except (TypeError, ValueError, json.JSONDecodeError):
            order[field] = raw_value

    # 字段名转换（数据库用下划线，前端用驼峰）
    return {
        'id': order['id'],
        'title': order['title'],
        'status': order['status'],
        'type': order['type'],
        'date': order['date'],
        'completed_date': order['completed_date'],
        'completed_by': order.get('completed_by') or '',
        'shipped_date': order['shipped_date'],
        'shipping_method': order['shipping_method'],
        'shipping_custom': order['shipping_custom'],
        'logistics_no': order['logistics_no'],
        'audit_state': order['audit_state'],
        'audit_by': order.get('audit_by') or '',
        'audit_date': order.get('audit_date') or '',
        'store_id': order.get('resolved_store_id', order['store_id']),
        'order_client': order['order_client'],
        'receiver_name': order['receiver_name'],
        'receiver_phone': order['receiver_phone'],
        'receiver_address': order['receiver_address'],
        'goods_name': order['goods_name'],
        'goods_weight': order['goods_weight'],
        'goods_quantity': order['goods_quantity'],
        'goods_packaging': order['goods_packaging'],
        'logistics_service': order['logistics_service'],
        'remark': order['remark'],
        'customer_id': order['customer_id'],
        'warehouse_id': order['warehouse_id'],
        'order_number': order['order_number'],
        'contact_person': order['contact_person'],
        'contact_phone': order['contact_phone'],
        'contact_address': order['contact_address'],
        'project_name': order['project_name'],
        'sales_person': order['sales_person'],
        'creator': order['creator'],
        'settlement_account': order['settlement_account'],
        'total_packages': order.get('total_packages', 0),
        'order_goods': order['order_goods'],
        'subtotal_amount': order['subtotal_amount'],
        'tax_amount': order['tax_amount'],
        'total_amount': order['total_amount'],
        'discount_amount': order['discount_amount'],
        'other_fees': order['other_fees'],
        'should_receive': order['should_receive'],
        'current_payment': order['current_payment'],
        'balance_applied': order.get('balance_applied', 0),
        'current_debt': order['current_debt'],
        'customer_receivable': order['customer_receivable'],
        'receipt_img_url': order['receipt_img_url'],
        'freight_costs': order['freight_costs'],
        'stock_state': (
            ('shipped' if order['stock_shipped'] else 'reserved')
            if order.get('stock_shipped') is not None
            else 'needs_review' if isinstance(order['order_goods'], list) and order['order_goods'] else None
        ),
        'stock_revision': stock_revision({
            'shipment_cycle': order['stock_shipment_cycle'], 'shipped': order['stock_shipped'],
        }) if order.get('stock_shipped') is not None else None,
    }


def _fill_order_attribute_names(conn, orders):
    """Resolve older lines without replacing attribute names saved on new orders."""
    pending = []
    for order in orders:
        goods = order.get('order_goods')
        if not isinstance(goods, list):
            continue
        for item in goods:
            if not isinstance(item, dict):
                continue
            if item.get('variant_name') or item.get('variantName'):
                continue
            try:
                product_id = int(item.get('product_id', item.get('productId')) or 0)
                variant_id = int(item.get('variant_id', item.get('variantId')) or 0)
            except (TypeError, ValueError):
                continue
            if 0 < product_id < 2**63 and 0 < variant_id < 2**63:
                pending.append((item, product_id, variant_id))
    if not pending:
        return
    product_ids = list({product_id for _, product_id, _ in pending})
    names = {}
    for offset in range(0, len(product_ids), 500):
        batch = product_ids[offset:offset + 500]
        placeholders = ','.join('?' for _ in batch)
        for product in conn.execute(
            f'SELECT id, attribute_combinations FROM products WHERE id IN ({placeholders})', batch
        ):
            try:
                variants = json.loads(product['attribute_combinations'] or '[]')
            except (TypeError, ValueError):
                continue
            if isinstance(variants, list):
                for variant in variants:
                    if isinstance(variant, dict):
                        names[(product['id'], str(variant.get('id')))] = str(variant.get('name') or '')
    for item, product_id, variant_id in pending:
        item['variant_name'] = names.get((product_id, str(variant_id)), '')


def read_orders(*, active_only=False, order_id=None):
    """读取订单数据（兼容 JSON 格式）"""
    fields = f'*, {ORDER_STORE_ID_SQL} AS resolved_store_id' if active_only else '*'
    sql = f'''SELECT {fields},
                     (SELECT shipped FROM sales_order_stock WHERE order_id = orders.id) AS stock_shipped,
                     (SELECT shipment_cycle FROM sales_order_stock WHERE order_id = orders.id) AS stock_shipment_cycle
              FROM orders WHERE 1 = 1'''
    params = []
    if order_id is not None:
        sql += ' AND id = ?'
        params.append(order_id)
    if active_only:
        sql += active_store_sql(ORDER_STORE_ID_SQL)
    with get_db() as conn:
        rows = conn.execute(sql + ' ORDER BY id DESC', params).fetchall()
        orders = [serialize_order(row) for row in rows]
        _fill_order_attribute_names(conn, orders)
        return {'orders': orders}


def save_order(conn, order):
    """Insert or update a single order using the caller's transaction."""
    logistics_service = order.get('logistics_service', '')
    fields = {
        'title': order.get('title', ''),
        'status': order.get('status', 'pending'),
        'type': order.get('type', 0),
        'date': order.get('date'),
        'completed_date': order.get('completed_date'),
        'shipped_date': order.get('shipped_date'),
        'shipping_method': order.get('shipping_method'),
        'shipping_custom': order.get('shipping_custom', ''),
        'logistics_no': order.get('logistics_no', ''),
        'audit_state': order.get('audit_state', 0),
        'store_id': order.get('store_id'),
        'order_client': order.get('order_client', ''),
        'receiver_name': order.get('receiver_name', ''),
        'receiver_phone': order.get('receiver_phone', ''),
        'receiver_address': order.get('receiver_address', ''),
        'goods_name': order.get('goods_name', ''),
        'goods_weight': order.get('goods_weight', ''),
        'goods_quantity': order.get('goods_quantity', ''),
        'goods_packaging': order.get('goods_packaging', ''),
        'logistics_service': (
            logistics_service if isinstance(logistics_service, str)
            else json.dumps(logistics_service, ensure_ascii=False)
        ),
        'remark': order.get('remark', ''),
        'customer_id': order.get('customer_id'),
        'warehouse_id': order.get('warehouse_id'),
        'order_number': order.get('order_number', ''),
        'contact_person': order.get('contact_person', ''),
        'contact_phone': order.get('contact_phone', ''),
        'contact_address': order.get('contact_address', ''),
        'project_name': order.get('project_name', ''),
        'sales_person': order.get('sales_person', ''),
        'creator': order.get('creator', ''),
        'settlement_account': order.get('settlement_account', ''),
        'order_goods': json.dumps(order.get('order_goods', [])),
        'subtotal_amount': order.get('subtotal_amount'),
        'tax_amount': order.get('tax_amount'),
        'total_amount': order.get('total_amount'),
        'discount_amount': order.get('discount_amount'),
        'other_fees': order.get('other_fees'),
        'should_receive': order.get('should_receive'),
        'current_payment': order.get('current_payment'),
        'current_debt': order.get('current_debt'),
        'customer_receivable': order.get('customer_receivable'),
        'freight_costs': json.dumps(order.get('freight_costs', [])),
        'total_packages': order.get('total_packages', 0),
    }
    if 'id' in order:
        # The receipt endpoint updates receipt_img_url independently.
        assignments = ', '.join(f'{column} = :{column}' for column in fields)
        conn.execute(f'UPDATE orders SET {assignments} WHERE id = :id', {**fields, 'id': order['id']})
        return order['id']

    fields['receipt_img_url'] = order.get('receipt_img_url', '')
    columns = ', '.join(fields)
    placeholders = ', '.join(f':{column}' for column in fields)
    cursor = conn.execute(f'INSERT INTO orders ({columns}) VALUES ({placeholders})', fields)
    return cursor.lastrowid


# ==========================================
# 客户相关
# ==========================================

def read_customers(*, active_only=False):
    """读取所有客户"""
    with get_db() as conn:
        cursor = conn.cursor()
        visible = active_store_sql('c.store_id') if active_only else ''
        cursor.execute(f'''
        SELECT
            c.id,
            c.customer_code,
            c.customer_name,
            c.store_id,
            c.contact_person,
            c.phone,
            c.address,
            c.balance,
            c.balance_at,
            c.initial_receivable,
            c.initial_receivable_at,
            c.receivable,
            c.bank_name,
            c.bank_account,
            c.bank_code,
            c.tax_number,
            c.remark,
            c.status,
            c.created_at,
            c.updated_at,
            s.name AS store_name,
            s.status AS store_status
        FROM customers c
        LEFT JOIN stores s ON s.id = c.store_id
        WHERE 1 = 1 {visible}
        ORDER BY c.id DESC
        ''')
        rows = cursor.fetchall()
        customers = []
        for row in rows:
            customer = dict(row)
            customer['customerCode'] = customer.pop('customer_code', '')
            customer['customerName'] = customer.pop('customer_name', '')
            customer['storeId'] = customer.pop('store_id', None)
            customer['contactPerson'] = customer.pop('contact_person', '')
            customer['balanceAt'] = customer.pop('balance_at', None)
            customer['initialReceivable'] = customer.pop('initial_receivable', 0)
            customer['initialReceivableAt'] = customer.pop(
                'initial_receivable_at',
                None,
            )
            customer['bankName'] = customer.pop('bank_name', '')
            customer['bankAccount'] = customer.pop('bank_account', '')
            customer['bankCode'] = customer.pop('bank_code', '')
            customer['taxNumber'] = customer.pop('tax_number', '')
            customer['createdAt'] = customer.pop('created_at', '')
            customer['updatedAt'] = customer.pop('updated_at', '')
            customer['storeName'] = customer.pop('store_name', None)
            customer['storeStatus'] = customer.pop('store_status', None)
            customers.append(customer)
        return {'customers': customers}


def write_customers(customers_data):
    """新增或更新客户，兼容旧的列表式调用。"""
    customers_list = customers_data.get('customers', [])

    with customers_lock:
        with get_db() as conn:
            cursor = conn.cursor()
            for customer in customers_list:
                cursor.execute('''
                INSERT INTO customers (
                    id, customer_code, customer_name, store_id,
                    contact_person, phone, address,
                    balance, balance_at, initial_receivable,
                    initial_receivable_at, receivable,
                    bank_name, bank_account, bank_code, tax_number,
                    remark, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    customer_code = excluded.customer_code,
                    customer_name = excluded.customer_name,
                    store_id = excluded.store_id,
                    contact_person = excluded.contact_person,
                    phone = excluded.phone,
                    address = excluded.address,
                    balance = excluded.balance,
                    balance_at = excluded.balance_at,
                    initial_receivable = excluded.initial_receivable,
                    initial_receivable_at = excluded.initial_receivable_at,
                    receivable = excluded.receivable,
                    bank_name = excluded.bank_name,
                    bank_account = excluded.bank_account,
                    bank_code = excluded.bank_code,
                    tax_number = excluded.tax_number,
                    remark = excluded.remark,
                    status = excluded.status,
                    updated_at = excluded.updated_at
                ''', (
                    customer.get('id'),
                    customer.get('customerCode', ''),
                    customer.get('customerName', ''),
                    customer.get('storeId'),
                    customer.get('contactPerson', ''),
                    customer.get('phone', ''),
                    customer.get('address', ''),
                    customer.get('balance', 0),
                    customer.get('balanceAt'),
                    customer.get(
                        'initialReceivable',
                        customer.get('receivable', 0)
                    ),
                    customer.get('initialReceivableAt'),
                    customer.get('receivable', 0),
                    customer.get('bankName', ''),
                    customer.get('bankAccount', ''),
                    customer.get('bankCode', ''),
                    customer.get('taxNumber', ''),
                    customer.get('remark', ''),
                    customer.get('status', 'active'),
                    customer.get('createdAt', ''),
                    customer.get('updatedAt', '')
                ))


# ==========================================
# 承运商标签相关
# ==========================================

def read_carrier_tags():
    """读取承运商标签"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT tag FROM carrier_tags ORDER BY id DESC LIMIT 20')
        rows = cursor.fetchall()
        return [row['tag'] for row in rows]


def write_carrier_tags(tags):
    """写入承运商标签"""
    with get_db() as conn:
        cursor = conn.cursor()
        # 清空表
        cursor.execute('DELETE FROM carrier_tags')

        # 插入标签
        for tag in tags:
            cursor.execute('INSERT INTO carrier_tags (tag) VALUES (?)', (tag,))


# ==========================================
# 打印模板相关
# ==========================================

def read_print_templates():
    """读取所有打印模板"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, name, business_type, paper_type, page_width, page_height,
                   is_default, enabled, content, created_at, updated_at
            FROM print_templates
            ORDER BY created_at DESC
        ''')
        rows = cursor.fetchall()

        templates = []
        for row in rows:
            template = dict(row)
            # 解析 content JSON
            if template.get('content'):
                try:
                    template['content'] = json.loads(template['content'])
                except:
                    template['content'] = None
            templates.append(template)
        return templates


def create_print_template(template_data):
    """创建打印模板"""
    with get_db() as conn:
        cursor = conn.cursor()

        # 序列化 content
        content_json = None
        if template_data.get('content'):
            content_json = json.dumps(template_data['content'], ensure_ascii=False)

        cursor.execute('''
            INSERT INTO print_templates (
                name, business_type, paper_type, page_width, page_height,
                is_default, enabled, content, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
        ''', (
            template_data.get('name'),
            template_data.get('businessType') or template_data.get('business_type'),
            template_data.get('paperType') or template_data.get('paper_type'),
            template_data.get('pageWidth') or template_data.get('page_width'),
            template_data.get('pageHeight') or template_data.get('page_height'),
            1 if template_data.get('isDefault') or template_data.get('is_default') else 0,
            1 if template_data.get('enabled', True) else 0,
            content_json
        ))

        return cursor.lastrowid


def update_print_template(template_id, template_data):
    """更新打印模板"""
    with get_db() as conn:
        cursor = conn.cursor()

        # 序列化 content
        content_json = None
        if template_data.get('content'):
            content_json = json.dumps(template_data['content'], ensure_ascii=False)

        cursor.execute('''
            UPDATE print_templates SET
                name = ?, business_type = ?, paper_type = ?,
                page_width = ?, page_height = ?,
                is_default = ?, enabled = ?, content = ?,
                updated_at = datetime('now')
            WHERE id = ?
        ''', (
            template_data.get('name'),
            template_data.get('businessType') or template_data.get('business_type'),
            template_data.get('paperType') or template_data.get('paper_type'),
            template_data.get('pageWidth') or template_data.get('page_width'),
            template_data.get('pageHeight') or template_data.get('page_height'),
            1 if template_data.get('isDefault') or template_data.get('is_default') else 0,
            1 if template_data.get('enabled', True) else 0,
            content_json,
            template_id
        ))

        return cursor.rowcount > 0


def delete_print_template(template_id):
    """删除打印模板"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM print_templates WHERE id = ?', (template_id,))
        return cursor.rowcount > 0


def set_print_template_default(template_id):
    """设置默认打印模板"""
    with get_db() as conn:
        cursor = conn.cursor()

        # 先获取该模板的业务类型
        cursor.execute('SELECT business_type FROM print_templates WHERE id = ?', (template_id,))
        row = cursor.fetchone()
        if not row:
            return False

        business_type = row['business_type']

        # 取消同业务类型的其他默认模板
        cursor.execute('''
            UPDATE print_templates SET is_default = 0
            WHERE business_type = ? AND id != ?
        ''', (business_type, template_id))

        # 设置当前模板为默认
        cursor.execute('''
            UPDATE print_templates SET is_default = 1, updated_at = datetime('now')
            WHERE id = ?
        ''', (template_id,))

        return cursor.rowcount > 0

        conn.commit()
