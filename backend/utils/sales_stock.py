"""Stock reservations and physical movements for structured sales orders.

All mutations run inside the order's BEGIN IMMEDIATE transaction. Orders
predating this ledger have no tracking row and are never backfilled implicitly.
"""

from collections import defaultdict
from decimal import Decimal, InvalidOperation
import json

from utils.access_scope import can_access_scope
from utils.document_numbers import business_now
from utils.system_settings import allow_negative_stock, attribute_stock_merged


SHIPMENT_SOURCE = 'sales_shipment'
REVERSAL_SOURCE = 'sales_shipment_reversal'
EPSILON = Decimal('0.0000001')
LEGACY_REVIEW_MESSAGE = '此销售单还未核对预占。请核对实际库存后，在销售单编辑页确认预占再发货。'


class SalesStockError(ValueError):
    def __init__(self, message, status=409, code=None):
        super().__init__(message)
        self.status = status
        self.code = code


def ensure_schema(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS sales_order_stock (
            order_id INTEGER PRIMARY KEY REFERENCES orders(id) ON DELETE CASCADE,
            shipment_cycle INTEGER NOT NULL DEFAULT 0,
            shipped INTEGER NOT NULL DEFAULT 0 CHECK (shipped IN (0, 1))
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS sales_stock_reservations (
            order_id INTEGER NOT NULL REFERENCES sales_order_stock(order_id) ON DELETE CASCADE,
            product_id INTEGER NOT NULL,
            variant_id INTEGER NOT NULL DEFAULT 0,
            store_id INTEGER NOT NULL,
            warehouse_id INTEGER NOT NULL,
            quantity REAL NOT NULL CHECK (quantity > 0),
            PRIMARY KEY (order_id, product_id, variant_id, store_id, warehouse_id)
        )
    ''')
    reservation_columns = {
        row['name'] for row in conn.execute('PRAGMA table_info(sales_stock_reservations)')
    }
    if 'variant_id' not in reservation_columns:
        conn.execute('''
            CREATE TABLE sales_stock_reservations_variant_new (
                order_id INTEGER NOT NULL REFERENCES sales_order_stock(order_id) ON DELETE CASCADE,
                product_id INTEGER NOT NULL,
                variant_id INTEGER NOT NULL DEFAULT 0,
                store_id INTEGER NOT NULL,
                warehouse_id INTEGER NOT NULL,
                quantity REAL NOT NULL CHECK (quantity > 0),
                PRIMARY KEY (order_id, product_id, variant_id, store_id, warehouse_id)
            )
        ''')
        conn.execute('''
            INSERT INTO sales_stock_reservations_variant_new (
                order_id, product_id, variant_id, store_id, warehouse_id, quantity
            )
            SELECT order_id, product_id, 0, store_id, warehouse_id, quantity
            FROM sales_stock_reservations
        ''')
        conn.execute('DROP TABLE sales_stock_reservations')
        conn.execute('ALTER TABLE sales_stock_reservations_variant_new RENAME TO sales_stock_reservations')
    conn.execute('DROP INDEX IF EXISTS idx_sales_reservations_location')
    conn.execute('''
        CREATE INDEX IF NOT EXISTS idx_sales_reservations_location
        ON sales_stock_reservations(product_id, variant_id, store_id, warehouse_id)
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS sales_order_create_requests (
            actor_id INTEGER NOT NULL,
            request_key TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            order_id INTEGER NOT NULL,
            PRIMARY KEY (actor_id, request_key)
        )
    ''')


def positive_id(value, label):
    try:
        identifier = int(str(value))
    except (TypeError, ValueError):
        identifier = 0
    if not 0 < identifier < 2**63:
        raise SalesStockError(f'请选择有效的{label}', 400)
    return identifier


def order_quantity(value):
    try:
        quantity = Decimal(str(value))
    except (InvalidOperation, ValueError):
        quantity = Decimal(0)
    if not quantity.is_finite() or not EPSILON <= quantity <= 10**12:
        raise SalesStockError('商品数量必须为有效正数', 400)
    return float(quantity.quantize(EPSILON))


def stock_state(conn, order_id):
    return conn.execute(
        'SELECT shipped, shipment_cycle FROM sales_order_stock WHERE order_id = ?', (order_id,)
    ).fetchone()


def stock_revision(state):
    # A stale request from before a shipment/reversal cannot repeat that transition.
    return state['shipment_cycle'] * 2 - state['shipped'] if state is not None else None


def order_reservations(conn, order_id):
    rows = conn.execute('''
        SELECT product_id, variant_id, store_id, warehouse_id, quantity
        FROM sales_stock_reservations WHERE order_id = ?
    ''', (order_id,))
    return _group_locations(rows, merged=attribute_stock_merged(conn))


def _location(row):
    return row['product_id'], int(row['variant_id'] or 0), row['store_id'], row['warehouse_id']


def check_location_scope(user, locations):
    for location in locations:
        if len(location) == 3:
            _, store_id, warehouse_id = location
        else:
            _, _, store_id, warehouse_id = location
        if not can_access_scope(user, 'store', store_id) or not can_access_scope(user, 'warehouse', warehouse_id):
            raise SalesStockError('无权操作单据明细所在的门店或仓库', 403)


def grouped_items(goods, store_id, *, conn=None):
    quantities = defaultdict(Decimal)
    merged = attribute_stock_merged(conn) if conn is not None else False
    for item in goods:
        location = (
            item['product_id'], 0 if merged else int(item.get('variant_id') or 0), store_id,
            item['warehouse_id'],
        )
        quantities[location] += Decimal(str(item['quantity']))
    return dict(quantities)


def _group_locations(rows, *, merged):
    quantities = defaultdict(Decimal)
    for row in rows:
        product_id, variant_id, store_id, warehouse_id = _location(row)
        quantities[(product_id, 0 if merged else variant_id, store_id, warehouse_id)] += Decimal(str(row['quantity']))
    return dict(quantities)


def rebuild_reservation_buckets(conn):
    """A mode change relocates commitments, never historical stock or movements."""
    order_ids = [row[0] for row in conn.execute('SELECT DISTINCT order_id FROM sales_stock_reservations')]
    for order_id in order_ids:
        row = conn.execute('SELECT order_goods, store_id FROM orders WHERE id = ?', (order_id,)).fetchone()
        if row is None:
            continue
        try:
            goods = json.loads(row['order_goods'] or '[]')
            if not isinstance(goods, list) or not goods:
                continue
            normalized = [{
                'product_id': positive_id(item.get('product_id', item.get('productId')), '商品'),
                'variant_id': int(item.get('variant_id', item.get('variantId')) or 0),
                'warehouse_id': positive_id(item.get('warehouse_id', item.get('warehouseId')), '商品仓库'),
                'quantity': order_quantity(item.get('quantity')),
            } for item in goods if isinstance(item, dict)]
            store_id = positive_id(row['store_id'], '门店')
        except (ValueError, TypeError, SalesStockError):
            continue
        _write_reservations(conn, order_id, grouped_items(normalized, store_id, conn=conn))


def _available(conn, location, exclude_order=0):
    product_id, variant_id, store_id, warehouse_id = location
    merged = int(attribute_stock_merged(conn))
    row = conn.execute('''
        SELECT (
            SELECT COALESCE(SUM(quantity), 0) FROM stock_balances
            WHERE product_type = 'finished-product' AND product_id = ? AND (? OR variant_id = ?)
              AND store_id = ? AND warehouse_id = ?
        ), (
            SELECT COALESCE(SUM(quantity), 0) FROM sales_stock_reservations
            WHERE product_id = ? AND (? OR variant_id = ?) AND store_id = ? AND warehouse_id = ? AND order_id <> ?
        )
    ''', (product_id, merged, variant_id, store_id, warehouse_id,
          product_id, merged, variant_id, store_id, warehouse_id, exclude_order)).fetchone()
    return Decimal(str(row[0])) - Decimal(str(row[1])), Decimal(str(row[1]))


def _location_label(conn, location):
    product_id, variant_id, _, warehouse_id = location
    row = conn.execute('''
        SELECT products.name, products.attribute_combinations, warehouses.name AS warehouse_name
        FROM products CROSS JOIN warehouses WHERE products.id = ? AND warehouses.id = ?
    ''', (product_id, warehouse_id)).fetchone()
    if not row:
        return '该仓商品'
    variant_name = ''
    if variant_id:
        import json
        try:
            variants = json.loads(row['attribute_combinations'] or '[]')
        except (TypeError, ValueError):
            variants = []
        variant_name = next((
            str(variant.get('name') or '').strip()
            for variant in variants
            if int(variant.get('id') or 0) == variant_id
        ), '')
    suffix = f' / {variant_name}' if variant_name else ''
    return f'「{row["warehouse_name"]} / {row["name"]}{suffix}」'


def _check_posting_warehouse(conn, location):
    if len(location) == 3:
        _, store_id, warehouse_id = location
    else:
        _, _, store_id, warehouse_id = location
    warehouse = conn.execute('SELECT store_id FROM warehouses WHERE id = ?', (warehouse_id,)).fetchone()
    if warehouse is None or warehouse['store_id'] != store_id:
        raise SalesStockError('库存记录的仓库归属已变动，请先核对仓库')


def ensure_stock_removable(conn, row, quantity):
    """Inbound or return rollback must leave enough stock for other sales."""
    if row['product_type'] != 'finished-product':
        return
    location = _location(row)
    available, reserved = _available(conn, location)
    if reserved > 0 and (available - Decimal(str(quantity))).quantize(EPSILON) < 0:
        raise SalesStockError(f'{_location_label(conn, location)}已有销售预占，撤销后可用库存不足')


def _write_reservations(conn, order_id, quantities):
    conn.execute('DELETE FROM sales_stock_reservations WHERE order_id = ?', (order_id,))
    conn.executemany('''
        INSERT INTO sales_stock_reservations (order_id, product_id, variant_id, store_id, warehouse_id, quantity)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', ((order_id, *location, float(quantity)) for location, quantity in quantities.items()))


def validate_variant(conn, product_id, variant_id, *, allow_disabled=False):
    """Validate the document choice separately from its shared stock bucket."""
    product = conn.execute(
        'SELECT enable_attributes, attribute_combinations FROM products WHERE id = ?',
        (product_id,),
    ).fetchone()
    if product is None:
        raise SalesStockError(f'商品 ID {product_id} 不存在', 400)
    try:
        variants = json.loads(product['attribute_combinations'] or '[]')
    except (TypeError, ValueError):
        variants = []
    variants = [variant for variant in variants if isinstance(variant, dict)] if isinstance(variants, list) else []
    active = [variant for variant in variants if variant.get('enabled', True) is not False]
    if not product['enable_attributes']:
        if variant_id:
            raise SalesStockError('该商品没有可用属性，请重新选择商品', 400)
        return
    if not variant_id:
        if active and not attribute_stock_merged(conn):
            raise SalesStockError('属性库存合并已关闭，请选择商品属性', 400)
        return
    selected = next((variant for variant in variants if str(variant.get('id')) == str(variant_id)), None)
    if selected is None or (selected.get('enabled', True) is False and not allow_disabled):
        raise SalesStockError('商品属性已停用或不存在，请重新选择属性', 400)


def reserve_order(conn, order_id, quantities, user):
    merged = attribute_stock_merged(conn)
    if merged:
        quantities = _group_locations(
            ({'product_id': location[0], 'variant_id': location[1], 'store_id': location[2],
              'warehouse_id': location[3], 'quantity': quantity} for location, quantity in quantities.items()),
            merged=True,
        )
    before = order_reservations(conn, order_id)
    check_location_scope(user, before.keys() | quantities.keys())
    negative_allowed = allow_negative_stock(conn)
    for location, quantity in quantities.items():
        product_id, variant_id, store_id, warehouse_id = location
        warehouse = conn.execute('''
            SELECT w.store_id, w.status, s.status AS store_status
            FROM warehouses w JOIN stores s ON s.id = w.store_id WHERE w.id = ?
        ''', (warehouse_id,)).fetchone()
        if (
            warehouse is None or warehouse['store_id'] != store_id
            or (quantity > before.get(location, 0) and
                (warehouse['status'] != 'active' or warehouse['store_status'] != 'active'))
        ):
            raise SalesStockError('商品仓库必须属于单据门店，新增预占须使用启用的门店和仓库', 400)
        validate_variant(conn, product_id, variant_id, allow_disabled=quantity <= before.get(location, Decimal(0)))
        if not negative_allowed and quantity > before.get(location, 0):
            _check_stock(conn, location, quantity, order_id)
    conn.execute('INSERT OR IGNORE INTO sales_order_stock (order_id) VALUES (?)', (order_id,))
    _write_reservations(conn, order_id, quantities)


def _check_stock(conn, location, quantity, order_id):
    available, _ = _available(conn, location, order_id)
    if available.quantize(EPSILON) < quantity.quantize(EPSILON):
        label = _location_label(conn, location)
        raise SalesStockError(
            f'{label}库存不足。该单最多可占用 {max(available, 0):g}，本单需要 {quantity:g}',
            code='insufficient_stock',
        )


def shipment_movements(conn, order_id, cycle):
    # source_item_id groups allocations by shipment cycle for this document type.
    return conn.execute('''
        SELECT * FROM stock_movements WHERE source_document_id = ? AND source_item_id = ?
            AND source_type = ? AND movement_type = 'out' ORDER BY id
    ''', (order_id, cycle, SHIPMENT_SOURCE)).fetchall()


def shipped_quantities(movements, *, conn=None):
    return _group_locations(movements, merged=attribute_stock_merged(conn) if conn is not None else False)


def match_quantities(left, right):
    return left.keys() == right.keys() and all((qty - right[key]).quantize(EPSILON) == 0 for key, qty in left.items())


def _stock_movement(conn, order, cycle, row, quantity, now, *, reversal=False):
    product_id, variant_id, store_id, warehouse_id = _location(row)
    conn.execute('''
        INSERT INTO stock_movements (
            movement_type, receipt_type, source_type, source_document_id, source_document_no,
            source_item_id, product_type, product_id, variant_id, store_id, warehouse_id, bin_code, batch_no,
            quantity, created_at
        ) VALUES (?, 'finished-product', ?, ?, ?, ?, 'finished-product', ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        'in' if reversal else 'out', REVERSAL_SOURCE if reversal else SHIPMENT_SOURCE,
        order['id'], order['order_number'], cycle, product_id, variant_id, store_id, warehouse_id,
        row['bin_code'], row['batch_no'], float(quantity), now,
    ))
    # Keep the old balance as a historical comparator at the same physical event.
    conn.execute('''
        INSERT INTO inventory (product_id, stock, min_stock, max_stock, updated_at)
        VALUES (?, ?, 0, 0, ?)
        ON CONFLICT(product_id) DO UPDATE SET stock = COALESCE(inventory.stock, 0) + excluded.stock,
            updated_at = excluded.updated_at
    ''', (product_id, float(quantity if reversal else -quantity), now))


def _adjust_balance(conn, row, quantity, now):
    conn.execute('''
        INSERT INTO stock_balances (product_type, product_id, variant_id, store_id, warehouse_id,
            bin_code, batch_no, quantity, updated_at)
        VALUES ('finished-product', ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
        DO UPDATE SET quantity = stock_balances.quantity + excluded.quantity, updated_at = excluded.updated_at
    ''', (*_location(row), row['bin_code'], row['batch_no'], float(quantity), now))


def ship_order(conn, order, state, user):
    order_id = order['id']
    if state['shipped']:
        return
    goods = order.get('order_goods') if isinstance(order, dict) else None
    if goods:
        normalized = []
        for item in goods:
            product_id = positive_id(item.get('product_id', item.get('productId')), '商品')
            variant_id = int(item.get('variant_id', item.get('variantId')) or 0)
            validate_variant(conn, product_id, variant_id, allow_disabled=True)
            normalized.append({
                'product_id': product_id, 'variant_id': variant_id,
                'warehouse_id': positive_id(item.get('warehouse_id', item.get('warehouseId')), '商品仓库'),
                'quantity': order_quantity(item.get('quantity')),
            })
        reserve_order(conn, order_id, grouped_items(normalized, order['store_id'], conn=conn), user)
    quantities = order_reservations(conn, order_id)
    if not quantities:
        raise SalesStockError('销售单缺少预占记录，请核对后重新保存单据')
    check_location_scope(user, quantities)
    negative_allowed = allow_negative_stock(conn)
    cycle = state['shipment_cycle'] + 1
    now = business_now().strftime('%Y-%m-%d %H:%M:%S')
    for location, quantity in quantities.items():
        _check_posting_warehouse(conn, location)
        if not negative_allowed:
            _check_stock(conn, location, quantity, order_id)
        product_id, variant_id, store_id, warehouse_id = location
        balances = conn.execute('''
            SELECT * FROM stock_balances WHERE product_type = 'finished-product' AND product_id = ?
                AND (? OR variant_id = ?) AND store_id = ? AND warehouse_id = ? AND quantity > 0 ORDER BY id
        ''', (product_id, int(attribute_stock_merged(conn)), variant_id, store_id, warehouse_id)).fetchall()
        remaining = quantity
        for row in balances:
            if remaining <= 0:
                break
            balance = Decimal(str(row['quantity']))
            consumed = min(balance, remaining)
            conn.execute('UPDATE stock_balances SET quantity = ?, updated_at = ? WHERE id = ?',
                         (float(balance - consumed), now, row['id']))
            _stock_movement(conn, order, cycle, row, consumed, now)
            remaining -= consumed
        shortfall = remaining.quantize(EPSILON)
        if shortfall > 0:
            if not negative_allowed:
                raise SalesStockError('分仓在库明细不足，发货未过账', code='insufficient_stock')
            # Unfulfilled quantity has no physical lot or bin. Post the shortage separately
            # so replenishments affect the warehouse total and reversal restores every allocation.
            product_id, variant_id, store_id, warehouse_id = location
            shortage_row = {
                'product_id': product_id, 'variant_id': variant_id,
                'store_id': store_id, 'warehouse_id': warehouse_id,
                'bin_code': '', 'batch_no': '',
            }
            _adjust_balance(conn, shortage_row, -shortfall, now)
            _stock_movement(conn, order, cycle, shortage_row, shortfall, now)
    _write_reservations(conn, order_id, {})
    conn.execute('UPDATE sales_order_stock SET shipped = 1, shipment_cycle = ? WHERE order_id = ?',
                 (cycle, order_id))


def reverse_shipment(conn, order, state, user):
    if not state['shipped']:
        return
    if conn.execute('''
        SELECT 1 FROM return_orders WHERE original_order_number = ? AND store_id = ?
            AND status IN ('audited', 'completed') LIMIT 1
    ''', (order['order_number'], order['store_id'])).fetchone():
        raise SalesStockError('该销售单已有审核入库的退货，请先核对退货单再撤销发货')
    order_id = order['id']
    cycle = state['shipment_cycle']
    movements = shipment_movements(conn, order_id, cycle)
    if not movements:
        raise SalesStockError('销售单缺少出库流水，请先核对库存记录')
    quantities = shipped_quantities(movements, conn=conn)
    check_location_scope(user, quantities)
    for location in quantities:
        _check_posting_warehouse(conn, location)
    now = business_now().strftime('%Y-%m-%d %H:%M:%S')
    for row in movements:
        _adjust_balance(conn, row, row['quantity'], now)
        _stock_movement(conn, order, cycle, row, row['quantity'], now, reversal=True)
    _write_reservations(conn, order_id, quantities)
    conn.execute('UPDATE sales_order_stock SET shipped = 0 WHERE order_id = ?', (order_id,))
