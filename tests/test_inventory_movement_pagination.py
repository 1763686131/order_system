from datetime import date, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from flask import Flask, g, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from routes.inventory_stocktakes import _ensure_schema as ensure_stocktake_schema
from routes.stock_inbounds import read_stock_balances, stock_inbounds_bp
from routes.warehouse_transfers import _ensure_schema as ensure_transfer_schema
from utils import db
from utils.base_schema import initialize_base_schema


class InventoryMovementPaginationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / 'movements.db'
        flags = {key: False for key, value in vars(db).items()
                 if key.endswith('_schema_ready') and isinstance(value, bool)}
        self.enterContext(patch.multiple(db, DB_PATH=str(path), **flags))
        initialize_base_schema(path)
        with db.get_db() as conn:
            conn.executescript("""
                INSERT INTO stores (id, name, status) VALUES
                    (1, '门店一', 'active'), (2, '门店二', 'inactive');
                INSERT INTO warehouses (id, name, store_id) VALUES
                    (1, '一号仓', 1), (2, '二号仓', 2);
            """)
        app = Flask(__name__)
        app.testing = True

        @app.before_request
        def set_user():
            scope = request.headers.get('Test-Scope')
            g.current_user = {
                'id': 1, 'canAccessAdmin': True, 'isSuperAdmin': not scope,
                'storeIds': [1] if scope == 'store-1' else [],
                'warehouseIds': [1] if scope == 'store-1' else [],
                'permissions': ['admin.route.inventory.materials'],
            }

        app.register_blueprint(stock_inbounds_bp)
        self.client = app.test_client()

    def query(self, expected=200, scope=None, **params):
        response = self.client.get('/api/stock-movements', query_string={
            'type': 'raw-material', 'productId': 1, 'page': 1, **params,
        }, headers={'Test-Scope': scope} if scope else {})
        self.assertEqual(response.status_code, expected, response.get_json())
        return response.get_json()

    def test_lifecycle_events_remain_distinct_in_history_after_document_deletion(self):
        with db.get_db() as conn:
            ensure_stocktake_schema(conn)
            ensure_transfer_schema(conn)
            conn.execute("""
                INSERT INTO inventory_stocktakes (
                    id, document_no, store_id, warehouse_id, document_date, created_at, deleted_at, remark
                ) VALUES (1, 'PD-LIFECYCLE', 1, 1, '2026-09-23', '2026-12-15 08:00:00',
                          '2026-12-18 09:00:00', '盘点说明')
            """)
            conn.execute("""
                INSERT INTO warehouse_transfers (
                    id, document_no, store_id, source_warehouse_id, destination_warehouse_id,
                    document_date, created_at, status, deleted_at, remark
                ) VALUES (1, 'DB-LIFECYCLE', 1, 1, 2, '2026-09-23', '2026-12-15 08:00:00',
                          'posted', '2026-12-18 09:00:00', '调拨说明')
            """)
            for product_id, source, number, reversed_last in (
                (1, 'stocktake', 'PD-LIFECYCLE', True),
                (2, 'warehouse_transfer', 'DB-LIFECYCLE', False),
            ):
                events = [('out', source), ('in', source + '_reversal'), ('out', source)]
                if reversed_last:
                    events.append(('in', source + '_reversal'))
                for direction, event_source in events:
                    conn.executemany("""
                        INSERT INTO stock_movements (
                            movement_type, receipt_type, source_type, source_document_id, source_document_no,
                            product_type, product_id, warehouse_id, store_id, quantity, batch_no, created_at
                        ) VALUES (?, 'raw-material', ?, 1, ?, 'raw-material', ?, 1, 1, ?, ?, '2026-12-17 08:00:00')
                    """, [
                        (direction, event_source, number, product_id, 2, 'lot-a'),
                        (direction, event_source, number, product_id, 3, 'lot-b'),
                    ])
                conn.execute("""
                    INSERT INTO stock_balances (product_type, product_id, warehouse_id, store_id, quantity)
                    VALUES ('raw-material', ?, 1, 1, ?)
                """, (product_id, 23 if reversed_last else 18))

        for product_id, source, label, remark, balances in (
            (1, 'stocktake', '盘点反审核', '盘点说明', [18, 23, 18, 23]),
            (2, 'warehouse_transfer', '调拨反审核', '调拨说明', [18, 23, 18]),
        ):
            with self.subTest(source=source):
                rows = self.query(productId=product_id, sortDirection='asc')['records']
                self.assertEqual([row['balanceAfter'] for row in rows], balances)
                self.assertEqual([row['quantity'] for row in rows], [5] * len(balances))
                self.assertEqual(
                    [row['sourceType'] for row in rows],
                    [source if index % 2 == 0 else source + '_reversal' for index in range(len(balances))],
                )
                self.assertEqual(rows[0]['documentDate'], '2026-09-23')
                self.assertEqual(rows[1]['documentDate'], '2026-12-17 08:00:00')
                self.assertEqual(rows[2]['documentDate'], '2026-12-17 08:00:00')
                self.assertTrue(all(row['sourceDocumentDeleted'] and row['remark'] == remark for row in rows))
                matched = self.query(productId=product_id, keyword=label)['records']
                self.assertEqual(len(matched), len(balances) // 2)
                self.assertTrue(all(row['sourceType'] == source + '_reversal' for row in matched))

    def test_inventory_valuation_ignores_reversed_inbound_costs(self):
        with db.get_db() as conn:
            conn.execute("""
                INSERT INTO stock_balances (product_type, product_id, warehouse_id, store_id, quantity)
                VALUES ('raw-material', 1, 1, 1, 5)
            """)
            conn.executemany("""
                INSERT INTO stock_movements (
                    movement_type, receipt_type, source_type, source_document_id, source_document_no,
                    product_type, product_id, warehouse_id, store_id, quantity, unit_price
                ) VALUES (?, 'raw-material', ?, ?, ?, 'raw-material', 1, 1, 1, ?, ?)
            """, [
                ('in', 'stock_inbound', 1, 'IN-1', 5, 40),
                ('in', 'warehouse_transfer', 1, 'DB-1', 3, 100),
                ('out', 'warehouse_transfer_reversal', 1, 'DB-1', 3, 100),
                ('in', 'stocktake', 1, 'PD-1', 2, None),
                ('out', 'stocktake_reversal', 1, 'PD-1', 2, None),
                ('out', 'stocktake', 2, 'PD-2', 1, None),
                ('in', 'stocktake_reversal', 2, 'PD-2', 1, None),
            ])
        result = read_stock_balances('raw-material')
        self.assertEqual(len(result), 1)
        self.assertEqual((result[0]['quantity'], result[0]['averageUnitCost'], result[0]['inventoryAmount']), (5, 40, 200))

    def seed_receipts(self, count=65, product_type='raw-material', store=1):
        with db.get_db() as conn:
            for index in range(count):
                document_date = str(date(2026, 9, 1) + timedelta(days=index))
                # Posting dates run in the opposite direction to business dates.
                posted_at = str(date(2026, 12, 15) - timedelta(days=index)) + ' 08:00:00'
                number = f'{product_type}-{store}-{index:03}'
                source = conn.execute("""
                    INSERT INTO stock_inbounds
                        (document_no, receipt_type, document_date, store_id, warehouse_id, created_at)
                    VALUES (?, ?, ?, ?, ?, '2026-08-31 09:00:00')
                """, (number, product_type, document_date, store, store)).lastrowid
                # Two batches of one document must still consume just one page row.
                conn.executemany("""
                    INSERT INTO stock_movements (
                        movement_type, receipt_type, source_type, source_document_id,
                        source_document_no, product_type, product_id, warehouse_id,
                        store_id, batch_no, quantity, created_at
                    ) VALUES ('in', ?, 'stock_inbound', ?, ?, ?, 1, ?, ?, ?, ?, ?)
                """, [(product_type, source, number, product_type, store, store, batch, quantity, posted_at)
                      for batch, quantity in [('a', 4), ('b', 6)]])
            conn.execute("""
                INSERT INTO stock_balances (product_type, product_id, warehouse_id, store_id, quantity)
                VALUES (?, 1, ?, ?, ?)
            """, (product_type, store, store, count * 10))

    def seed_production_inbound(self, conn, outbound_id, quantity, status='reviewed'):
        inbound_id = conn.execute("""
            INSERT INTO stock_inbounds (
                document_no, document_date, receipt_type, document_source, store_id, warehouse_id,
                status, source_material_outbound_id, total_quantity
            )
            SELECT 'PROD-' || document_no, document_date, 'finished-product', 'production',
                store_id, warehouse_id, ?, id, ? FROM material_outbounds WHERE id = ?
        """, (status, quantity, outbound_id)).lastrowid
        conn.execute("""
            INSERT INTO stock_inbound_items (
                inbound_id, line_no, product_type, product_id, product_name, received_qty, batch_no
            ) VALUES (?, 1, 'finished-product', 1, '成品', ?, 'PN-01')
        """, (inbound_id, quantity))
        conn.execute("UPDATE material_outbounds SET status = 'reviewed', finished_inbound_id = ? WHERE id = ?",
                     (inbound_id, outbound_id))
        return inbound_id

    def seed_usage_history(self, product_type, count=65):
        opening = 125.5
        received = 2000
        expected = []
        with db.get_db() as conn:
            receipt_no = f'RECEIPT-{product_type}'
            receipt_id = conn.execute("""
                INSERT INTO stock_inbounds
                    (document_no, receipt_type, document_date, store_id, warehouse_id, created_at)
                VALUES (?, ?, '2026-10-01', 1, 1, '2026-12-16 08:00:00')
            """, (receipt_no, product_type)).lastrowid
            expected.append({'documentNo': receipt_no, 'movementType': 'in',
                             'quantity': received, 'balanceAfter': opening + received,
                             'sourceDocumentId': receipt_id, 'sourceType': 'stock_inbound'})
            balance = opening + received
            for index in range(1, count + 1):
                document_no = f'USE-{product_type}-{index:03}'
                # Pairs share a business day. Source creation, source IDs and
                # posting order deliberately disagree to catch audit-based ties.
                document_date = str(date(2026, 10, 2) + timedelta(days=(index - 1) // 2))
                created_at = f'2026-12-16 {8 + index // 60:02}:{index % 60:02}:00'
                quantity = 10 + index * 0.5
                source_id = count - index + 1
                if product_type == 'raw-material':
                    source_type = 'material_outbound'
                    conn.execute("""
                        INSERT INTO material_outbounds (
                            id, document_no, document_date, store_id, warehouse_id,
                            total_quantity, produced_quantity, status, created_at
                        ) VALUES (?, ?, ?, 1, 1, ?, 99, 'reviewed', ?)
                    """, (source_id, document_no, document_date, quantity, created_at))
                    if index % 3 == 0:
                        self.seed_production_inbound(conn, source_id, 12)
                else:
                    source_type = 'sales_shipment'
                    conn.execute("""
                        INSERT INTO orders (id, order_number, date, created_at)
                        VALUES (?, ?, ?, datetime(?, 'utc'))
                    """, (source_id, document_no, document_date + ' 00:00:00', created_at))
                balance -= quantity
                expected.append({'documentNo': document_no, 'movementType': 'out',
                                 'quantity': quantity, 'balanceAfter': balance,
                                 'sourceDocumentId': source_id, 'sourceType': source_type})
            # The receipt is audited last; issues are audited in reverse order.
            for row in reversed(expected):
                for batch, fraction in [('a', 0.25), ('b', 0.75)]:
                    conn.execute("""
                        INSERT INTO stock_movements (
                            movement_type, receipt_type, source_type, source_document_id,
                            source_document_no, source_item_id, product_type, product_id,
                            warehouse_id, store_id, batch_no, quantity, created_at
                        ) VALUES (?, ?, ?, ?, ?, 1, ?, 1, 1, 1, ?, ?, '2026-12-17 08:00:00')
                    """, (row['movementType'], product_type, row['sourceType'], row['sourceDocumentId'],
                          row['documentNo'], product_type, batch, row['quantity'] * fraction))
            conn.execute("""
                INSERT INTO stock_balances (product_type, product_id, warehouse_id, store_id, quantity)
                VALUES (?, 1, 1, 1, ?)
            """, (product_type, balance))
        return expected

    def test_business_balances_follow_dates_and_source_creation_across_pages_and_filters(self):
        for product_type in ('raw-material', 'finished-product'):
            with self.subTest(product_type=product_type):
                expected = self.seed_usage_history(product_type)
                for size in (20, 30, 50):
                    for direction in ('asc', 'desc'):
                        first = self.query(type=product_type, pageSize=size, sortDirection=direction)
                        actual = list(first['records'])
                        self.assertEqual(first['pagination']['total'], 66)
                        for page in range(2, first['pagination']['totalPages'] + 1):
                            result = self.query(type=product_type, pageSize=size, page=page,
                                                sortDirection=direction)
                            self.assertLessEqual(len(result['records']), size)
                            actual.extend(result['records'])
                        ordered = expected if direction == 'asc' else list(reversed(expected))
                        self.assertEqual([(r['documentNo'], r['balanceAfter']) for r in actual],
                                         [(r['documentNo'], r['balanceAfter']) for r in ordered])
                expected_balances = {r['documentNo']: r['balanceAfter'] for r in expected}
                for filters in ({'movementType': 'out'}, {'keyword': 'USE-'},
                                {'keyword': 'USE-' + product_type + '-007'}):
                    result = self.query(type=product_type, **filters)
                    self.assertTrue(result['records'])
                    for row in result['records']:
                        self.assertEqual(row['balanceAfter'], expected_balances[row['documentNo']])
                if product_type == 'raw-material':
                    produced = self.query(movementType='produced', pageSize=50)
                    self.assertEqual(produced['pagination']['total'], 21)
                    self.assertEqual(produced['summary']['producedQuantity'], 21 * 12)
                    for row in produced['records']:
                        self.assertEqual(row['balanceAfter'], expected_balances[row['documentNo']])
                with db.get_db() as conn:
                    self.assertEqual(conn.execute("""
                        SELECT quantity FROM stock_balances WHERE product_type = ?
                    """, (product_type,)).fetchone()[0], expected[-1]['balanceAfter'])
                    self.assertEqual(conn.execute("""
                        SELECT COUNT(*) FROM stock_movements WHERE product_type = ?
                    """, (product_type,)).fetchone()[0], 132)
                # Legacy array callers use the same business balance and order.
                legacy = self.client.get('/api/stock-movements', query_string={
                    'type': product_type, 'productId': 1, 'limit': 1,
                }).get_json()
                self.assertEqual(legacy[0]['balanceAfter'], expected[-1]['balanceAfter'])
                self.assertEqual(legacy[0]['documentNo'], expected[-1]['documentNo'])

    def test_same_day_creation_sort_normalizes_sales_order_utc_timestamp(self):
        with db.get_db() as conn:
            conn.execute("""
                INSERT INTO stock_inbounds (
                    id, document_no, receipt_type, document_date, store_id, warehouse_id, created_at
                ) VALUES (1, 'RECEIPT-1', 'finished-product', '2026-10-01', 1, 1, '2026-12-16 12:00:00')
            """)
            # Orders use SQLite's UTC CURRENT_TIMESTAMP; other source documents
            # use local time. Compare the original creation times in one zone.
            conn.execute("""
                INSERT INTO orders (id, order_number, date, created_at)
                VALUES (1, 'SALE-1', '2026-10-01 00:00', datetime('2026-12-16 12:01:00', 'utc'))
            """)
            conn.executemany("""
                INSERT INTO stock_movements (
                    movement_type, receipt_type, source_type, source_document_id,
                    source_document_no, product_type, product_id, warehouse_id, store_id, quantity
                ) VALUES (?, 'finished-product', ?, 1, ?, 'finished-product', 1, 1, 1, ?)
            """, [('out', 'sales_shipment', 'SALE-1', 10), ('in', 'stock_inbound', 'RECEIPT-1', 100)])
            conn.execute("""
                INSERT INTO stock_balances (product_type, product_id, warehouse_id, store_id, quantity)
                VALUES ('finished-product', 1, 1, 1, 90)
            """)
        rows = self.query(type='finished-product', sortDirection='asc')['records']
        self.assertEqual([(r['documentNo'], r['balanceAfter']) for r in rows],
                         [('RECEIPT-1', 100), ('SALE-1', 90)])
        # A missing order date falls back to the local creation date too.
        with db.get_db() as conn:
            conn.execute("""
                UPDATE orders SET date = '', created_at = datetime('2026-12-16 00:01:00', 'utc')
            """)
        self.assertEqual(self.query(type='finished-product')['records'][0]['documentDate'],
                         '2026-12-16 00:01:00')

    def test_business_balance_recalculates_after_backdating_and_reversing_documents(self):
        for product_type in ('raw-material', 'finished-product'):
            with self.subTest(product_type=product_type):
                expected = self.seed_usage_history(product_type, count=6)
                moved = expected[-1]
                with db.get_db() as conn:
                    table, date_field = (('material_outbounds', 'document_date')
                                         if product_type == 'raw-material' else ('orders', 'date'))
                    conn.execute(f'UPDATE {table} SET {date_field} = ? WHERE id = ?',
                                 ('2026-09-30', moved['sourceDocumentId']))
                rows = self.query(type=product_type, sortDirection='asc')['records']
                self.assertEqual(rows[0]['documentNo'], moved['documentNo'])
                self.assertEqual(rows[0]['balanceAfter'], 125.5 - moved['quantity'])
                self.assertEqual(rows[-1]['balanceAfter'], expected[-1]['balanceAfter'])
                for row, original in zip(rows[1:], expected[:-1]):
                    self.assertEqual(row['documentNo'], original['documentNo'])
                    self.assertEqual(row['balanceAfter'], original['balanceAfter'] - moved['quantity'])
                with db.get_db() as conn:
                    conn.execute('DELETE FROM stock_movements WHERE product_type = ? AND source_document_no = ?',
                                 (product_type, moved['documentNo']))
                    conn.execute('UPDATE stock_balances SET quantity = quantity + ? WHERE product_type = ?',
                                 (moved['quantity'], product_type))
                restored = self.query(type=product_type, sortDirection='asc')['records']
                self.assertEqual([(r['documentNo'], r['balanceAfter']) for r in restored],
                                 [(r['documentNo'], r['balanceAfter']) for r in expected[:-1]])

    def test_pages_are_bounded_grouped_and_keep_full_totals_for_both_product_types(self):
        for product_type in ('raw-material', 'finished-product'):
            with self.subTest(product_type=product_type):
                self.seed_receipts(product_type=product_type)
                first = self.query(type=product_type)
                self.assertEqual(first['pagination'], {'page': 1, 'pageSize': 20, 'total': 65, 'totalPages': 4})
                self.assertEqual(len(first['records']), 20)
                self.assertEqual(first['records'][0]['documentDate'], '2026-11-04')
                self.assertEqual(first['records'][0]['quantity'], 10)
                self.assertEqual(first['records'][0]['balanceAfter'], 650)
                self.assertEqual(first['summary']['inQuantity'], 650)
                self.assertEqual(first['summary']['inCount'], 65)
                second = self.query(type=product_type, page=2)
                self.assertFalse({r['movementId'] for r in first['records']}
                                 & {r['movementId'] for r in second['records']})
                self.assertEqual(first['summary'], second['summary'])
                last = self.query(type=product_type, page=4)
                self.assertEqual(len(last['records']), 5)
                self.assertEqual(last['records'][-1]['documentDate'], '2026-09-01')
                self.assertEqual(last['records'][-1]['balanceAfter'], 10)
                for size in (30, 50):
                    page = self.query(type=product_type, pageSize=size)
                    self.assertEqual(len(page['records']), size)
                    self.assertEqual(page['pagination']['total'], 65)

    def test_search_sort_and_empty_results_apply_to_all_documents(self):
        self.seed_receipts()
        oldest = self.query(keyword='RAW-MATERIAL-1-000')
        self.assertEqual(oldest['pagination']['total'], 1)
        self.assertEqual(oldest['records'][0]['balanceAfter'], 10)
        self.assertEqual(oldest['summary']['inQuantity'], 650)
        ascending = self.query(sortDirection='asc')
        self.assertEqual(ascending['records'][0]['documentDate'], '2026-09-01')
        self.assertEqual(ascending['records'][0]['balanceAfter'], 10)
        self.assertEqual(ascending['records'][0]['createdAt'], '2026-12-15 08:00:00')
        for filters in ({'keyword': 'missing'}, {'keyword': '%'}, {'keyword': '_'},
                        {'movementType': 'out'}, {'movementType': 'produced'}, {'page': 100}):
            result = self.query(**filters)
            self.assertEqual(result['records'], [])
            self.assertEqual(result['summary']['totalCount'], 65)
        self.assertEqual(self.query(movementType='in')['pagination']['total'], 65)

    def test_scopes_apply_to_records_counts_and_summary(self):
        self.seed_receipts(25)
        self.seed_receipts(30, store=2)
        self.assertEqual(self.query()['pagination']['total'], 55)
        for params in ({'scope': 'store-1'}, {'storeId': 1}, {'warehouseId': 1}, {'activeStoresOnly': 1}):
            result = self.query(**params)
            self.assertEqual(result['pagination']['total'], 25)
            self.assertEqual(result['summary']['inQuantity'], 250)
            self.assertTrue(all(row['storeId'] == 1 for row in result['records']))
        denied = self.query(scope='empty')
        self.assertEqual(denied['records'], [])
        self.assertEqual(denied['pagination']['total'], 0)
        self.assertEqual(denied['summary']['inQuantity'], 0)
        self.assertEqual(self.query(scope='store-1', storeId=2)['pagination']['total'], 0)

    def test_invalid_pagination_is_rejected(self):
        for params in ({'page': 0}, {'page': 'bad'}, {'pageSize': 'bad'}, {'pageSize': 200},
                       {'pageSize': 0}, {'sortDirection': 'bad'}, {'movementType': 'bad'}):
            with self.subTest(params=params):
                self.query(expected=400, **params)

    def test_legacy_sales_and_returns_use_document_dates(self):
        with db.get_db() as conn:
            conn.executescript("""
                INSERT INTO orders (id, order_number, date)
                VALUES (1, 'OLD-SALE', '2026-10-01');
                INSERT INTO return_orders (id, return_number, return_date, store_id, customer_id)
                VALUES (1, 'OLD-RETURN', '2026-10-02', 1, 1);
                INSERT INTO stock_movements (
                    movement_type, receipt_type, source_type, source_document_id, source_document_no,
                    product_type, product_id, warehouse_id, store_id, quantity, created_at
                ) VALUES
                    ('out', 'finished-product', 'legacy', 1, 'OLD-SALE', 'finished-product', 1, 1, 1, 10, '2026-12-15'),
                    ('in', 'finished-product', 'legacy', 1, 'OLD-RETURN', 'finished-product', 1, 1, 1, 5, '2026-12-16');
            """)
        result = self.query(type='finished-product')
        self.assertEqual([r['documentDate'] for r in result['records']], ['2026-10-02', '2026-10-01'])

    def test_same_date_pages_remain_stable_and_missing_business_dates_use_creation(self):
        self.seed_receipts()
        with db.get_db() as conn:
            conn.execute("UPDATE stock_inbounds SET document_date = '2026-10-01'")
        pages = [self.query(page=page)['records'] for page in range(1, 5)]
        identifiers = [record['movementId'] for page in pages for record in page]
        self.assertEqual(len(identifiers), 65)
        self.assertEqual(len(set(identifiers)), 65)
        self.assertEqual(identifiers, sorted(identifiers, reverse=True))
        with db.get_db() as conn:
            conn.execute("UPDATE stock_inbounds SET document_date = '', created_at = '2026-09-25 08:00:00'")
        self.assertEqual(self.query()['records'][0]['documentDate'], '2026-09-25 08:00:00')

    def test_source_dates_and_production_filters_are_independent_of_audit_time(self):
        with db.get_db() as conn:
            conn.executescript("""
                INSERT INTO material_outbounds
                    (id, document_no, document_date, store_id, warehouse_id, produced_quantity, remark)
                VALUES (1, 'USE-1', '2026-11-02', 1, 1, 99, '生产用途');
                INSERT INTO orders (id, order_number, date, created_at, remark)
                VALUES (1, 'SALE-1', '2026-11-01', '2026-10-31', '销售备注'),
                       (2, 'SALE-2', '', datetime('2026-10-30 10:00:00', 'utc'), '缺少订单日期');
                INSERT INTO return_orders
                    (id, return_number, return_date, store_id, customer_id)
                VALUES (1, 'RETURN-1', '2026-11-03', 1, 1);
                INSERT INTO suppliers (id, supplier_name) VALUES (1, '供应商');
                INSERT INTO purchase_returns
                    (id, document_no, supplier_id, store_id, business_date, created_by, created_at, updated_at)
                VALUES (1, 'PURCHASE-RETURN-1', 1, 1, '2026-11-04', '测试', '2026-11-01', '2026-11-01');
            """)
            sources = [
                ('out', 'raw-material', 'material_outbound', 1, 'USE-1', 'raw-material'),
                ('out', 'finished-product', 'sales_shipment', 1, 'SALE-1', 'finished-product'),
                ('in', 'finished-product', 'sales_shipment_reversal', 1, 'SALE-1', 'finished-product'),
                ('out', 'finished-product', 'sales_shipment', 2, 'SALE-2', 'finished-product'),
                ('in', 'sales-return', 'sales_return', 1, 'RETURN-1', 'finished-product'),
                ('out', 'purchase-return', 'purchase_return', 1, 'PURCHASE-RETURN-1', 'raw-material'),
                ('in', 'purchase-return-reversal', 'purchase_return', 1, 'PURCHASE-RETURN-1', 'raw-material'),
            ]
            conn.executemany("""
                INSERT INTO stock_movements (
                    movement_type, receipt_type, source_type, source_document_id, source_document_no,
                    product_type, product_id, warehouse_id, store_id, quantity, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, 1, 1, 10, '2026-12-15 08:00:00')
            """, sources)
            inbound_id = self.seed_production_inbound(conn, 1, 12, status='draft')
        raw = self.query()
        dates = {r['documentNo']: r['documentDate'] for r in raw['records']}
        self.assertEqual(dates, {'PURCHASE-RETURN-1': '2026-11-04', 'USE-1': '2026-11-02'})
        self.assertEqual(self.query(movementType='produced')['pagination']['total'], 0)
        with db.get_db() as conn:
            conn.execute("UPDATE stock_inbounds SET status = 'reviewed', posted_at = '2026-12-28' WHERE id = ?",
                         (inbound_id,))
        produced = self.query(movementType='produced')
        self.assertEqual(produced['pagination']['total'], 1)
        self.assertEqual(produced['records'][0]['documentNo'], 'USE-1')
        self.assertEqual(produced['records'][0]['documentDate'], '2026-11-02')
        self.assertEqual(produced['summary']['producedQuantity'], 12)
        self.assertEqual(self.query(keyword='生产用途')['pagination']['total'], 1)
        finished = self.query(type='finished-product')
        self.assertEqual([r['documentDate'] for r in finished['records']],
                         ['2026-11-03', '2026-11-01', '2026-11-01', '2026-10-30 10:00:00'])
        self.assertEqual(self.query(type='finished-product', keyword='销售发货')['pagination']['total'], 2)
        self.assertEqual(self.query(type='finished-product', keyword='撤销发货')['pagination']['total'], 1)


if __name__ == '__main__':
    unittest.main()
