"""Read-only inventory reconciliation for the sales reservation rollout."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3


def _group_stock(conn, tracked_tables):
    # Preserve the recorded location verbatim, even if a store or warehouse is missing.
    tables = [
        ('stock_balances', 'on_hand', 'quantity'),
        ('stock_movements', 'net_movements', "CASE movement_type WHEN 'in' THEN quantity ELSE -quantity END"),
        ('sales_stock_reservations', 'reserved', 'quantity'),
    ]
    locations = {}
    for table, field, quantity_sql in tables:
        if table not in tracked_tables:
            continue
        reserved = table == 'sales_stock_reservations'
        dimensions = "product_id, store_id, warehouse_id, '', ''" if reserved else (
            "product_id, store_id, warehouse_id, COALESCE(bin_code, ''), COALESCE(batch_no, '')"
        )
        where = '' if reserved else "WHERE product_type = 'finished-product'"
        for row in conn.execute(f'SELECT {dimensions}, SUM({quantity_sql}) FROM {table} {where} GROUP BY 1,2,3,4,5'):
            location = tuple(row[:5])
            locations.setdefault(location, {})[field] = row[5]
    return locations


def _legacy_orders(conn, tables, columns):
    if 'order_goods' not in columns:
        return []
    eligible = ('AND NOT EXISTS (SELECT 1 FROM sales_order_stock WHERE order_id = orders.id)'
                if 'sales_order_stock' in tables else '')
    store = 'store_id' if 'store_id' in columns else 'NULL'
    number = 'order_number' if 'order_number' in columns else 'NULL'
    rows = conn.execute(f'''
        SELECT id, {number} AS document_no, status, {store} AS store_id, order_goods
        FROM orders WHERE COALESCE(order_goods, '') NOT IN ('', '[]') {eligible} ORDER BY id
    ''')
    result = []
    for row in rows:
        try:
            items = json.loads(row['order_goods'])
        except (TypeError, ValueError):
            items = None
        result.append({
            'order_id': row['id'], 'document_no': row['document_no'], 'status': row['status'], 'store_id': row['store_id'],
            'suggested_review': 'check_shipment_history' if row['status'] == 'shipped' else 'check_before_reservation',
            'saved_lines': [{
                'product_id': item.get('product_id', item.get('productId')),
                'warehouse_id': item.get('warehouse_id', item.get('warehouseId')),
                'quantity': item.get('quantity'),
            } for item in items if isinstance(item, dict)] if isinstance(items, list) else None,
        })
    return result


def build_report(database):
    with closing(sqlite3.connect(f'{Path(database).resolve().as_uri()}?mode=ro', uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA query_only = ON')
        conn.execute('BEGIN')
        tables = {row['name'] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not {'products', 'orders', 'inventory', 'stores', 'warehouses'} <= tables:
            raise ValueError('数据库缺少订单、商品或仓库基础表')
        columns = {row['name'] for row in conn.execute('PRAGMA table_info(orders)')}
        stores = {row['id'] for row in conn.execute('SELECT id FROM stores')}
        warehouses = {row['id']: row['store_id'] for row in conn.execute('SELECT id, store_id FROM warehouses')}
        products = {row['id']: row['name'] for row in conn.execute('SELECT id, name FROM products')}
        legacy = {row['product_id']: row['stock'] or 0 for row in conn.execute('SELECT product_id, stock FROM inventory')}

        movement_differences = []
        unknown_locations = []
        short_reservations = []
        posted_by_product = {}
        warehouse_totals = {}
        for (product_id, store_id, warehouse_id, bin_code, batch_no), values in sorted(_group_stock(conn, tables).items()):
            on_hand = values.get('on_hand', 0)
            net_movements = values.get('net_movements', 0)
            reserved = values.get('reserved', 0)
            posted_by_product[product_id] = posted_by_product.get(product_id, 0) + on_hand
            warehouse = (product_id, store_id, warehouse_id)
            totals = warehouse_totals.setdefault(warehouse, {'on_hand': 0, 'reserved': 0})
            totals['on_hand'] += on_hand
            totals['reserved'] += reserved
            detail = {'product_id': product_id, 'store_id': store_id, 'warehouse_id': warehouse_id,
                      'bin_code': bin_code, 'batch_no': batch_no, 'on_hand': on_hand, 'net_movements': net_movements}
            if abs(on_hand - net_movements) > 0.0000001:
                movement_differences.append({**detail, 'difference': round(on_hand - net_movements, 7)})
            if (not store_id or not warehouse_id or store_id not in stores or warehouses.get(warehouse_id) != store_id) and (
                on_hand or net_movements or reserved
            ):
                unknown_locations.append(detail)
        for (product_id, store_id, warehouse_id), totals in sorted(warehouse_totals.items()):
            if totals['on_hand'] + 0.0000001 < totals['reserved']:
                short_reservations.append({'product_id': product_id, 'store_id': store_id, 'warehouse_id': warehouse_id, **totals})

        product_differences = []
        for product_id in sorted(set(legacy) | set(posted_by_product)):
            old = legacy.get(product_id, 0)
            posted = posted_by_product.get(product_id, 0)
            if abs(old - posted) > 0.0000001:
                product_differences.append({'product_id': product_id, 'product_name': products.get(product_id),
                                            'legacy_stock': old, 'posted_stock': posted, 'difference': round(old - posted, 7)})

        return {
            'reservation_ledger_present': 'sales_order_stock' in tables,
            'legacy_sales_orders_to_review': _legacy_orders(conn, tables, columns),
            'legacy_vs_posted_by_product': product_differences,
            'balance_vs_movements_by_location': movement_differences,
            'unknown_or_mismatched_locations': unknown_locations,
            'warehouse_shortfalls': short_reservations,
        }


def main():
    parser = argparse.ArgumentParser(description='Read sales stock discrepancies from a SQLite database.')
    parser.add_argument('database', type=Path, help='Path to the SQLite database or backup')
    parser.add_argument('--summary', action='store_true', help='Show discrepancy counts without order or product details')
    parser.add_argument('--output', type=Path, help='Write JSON to a new file (existing files are kept)')
    args = parser.parse_args()
    try:
        report = build_report(args.database)
    except (sqlite3.Error, ValueError) as error:
        parser.exit(1, f'{error}\n')
    if args.summary:
        historical_orders = report['legacy_sales_orders_to_review']
        shipped = sum(row['status'] == 'shipped' for row in historical_orders)
        report = {
            **{key: len(value) if isinstance(value, list) else value for key, value in report.items()},
            'shipped_legacy_orders_to_review': shipped,
            'unshipped_legacy_orders_to_review': len(historical_orders) - shipped,
        }
    if args.output:
        try:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open('x', encoding='utf-8') as output_file:
                json.dump(report, output_file, ensure_ascii=False, indent=2)
                output_file.write('\n')
        except (OSError, ValueError) as error:
            parser.exit(1, f'{error}\n')
    else:
        print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
