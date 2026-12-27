from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from flask import Flask, g, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from routes.dashboard import dashboard_bp
from routes.customers import customers_bp
from routes.orders import orders_bp
from routes.products import products_bp
from routes.returns import returns_bp
from routes.settings import settings_bp
from routes.stock_inbounds import stock_inbounds_bp
from tools.report_sales_stock_differences import build_report
from utils import db
from utils.base_schema import initialize_base_schema
from utils.permission_catalog import ADMIN_ROUTE_BRANCH_PERMISSIONS, ADMIN_ROUTE_PERMISSIONS


class SalesStockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'sales-stock.db'
        flags = {key: False for key, value in vars(db).items()
                 if key.endswith('_schema_ready') and isinstance(value, bool)}
        self.enterContext(patch.multiple(db, DB_PATH=str(self.path), **flags))
        initialize_base_schema(self.path)
        with db.get_db() as conn:
            conn.executemany('INSERT INTO stores (id, name) VALUES (?, ?)', [(1, '门店一'), (2, '门店二')])
            conn.executemany('INSERT INTO warehouses (id, name, store_id) VALUES (?, ?, ?)', [
                (1, '一号仓', 1), (2, '二号仓', 1), (3, '三号仓', 2),
            ])
            conn.executemany("INSERT INTO products (id, name, store_ids, warehouse_id) VALUES (?, ?, '[1,2]', 1)",
                             [(1, '套件'), (2, '配件')])
            conn.execute("INSERT INTO customers (id, customer_name, store_id) VALUES (1, '临时客户', 1)")

        self.app = Flask(__name__)
        self.app.testing = True

        @self.app.before_request
        def set_user():
            scope = request.headers.get('Test-Scope')
            if scope == 'anonymous':
                g.current_user = None
            elif scope == 'warehouse-1':
                g.current_user = {
                    'id': 3, 'displayName': '仓库一', 'canAccessAdmin': True, 'isSuperAdmin': False,
                    'storeIds': [1], 'warehouseIds': [1], 'permissions': [
                        ADMIN_ROUTE_PERMISSIONS['dashboard'],
                        ADMIN_ROUTE_BRANCH_PERMISSIONS['inventory']['products'], 'touch.shipment.audit',
                    ],
                }
            elif scope in ('sales-read', 'return-auditor', 'return-reverser', 'customer-read'):
                permission = {
                    'sales-read': 'admin.route.sales.orders',
                    'return-auditor': 'admin.sales.return.audit',
                    'return-reverser': 'admin.sales.return.reverse_audit',
                    'customer-read': 'admin.route.sales.customers',
                }[scope]
                g.current_user = {
                    'id': 3, 'canAccessAdmin': True, 'isSuperAdmin': False,
                    'storeIds': [1], 'warehouseIds': [1], 'permissions': [permission],
                }
            else:
                g.current_user = {'id': 1, 'displayName': '测试账号', 'isSuperAdmin': True, 'canAccessAdmin': True}

        for blueprint in (orders_bp, products_bp, dashboard_bp, stock_inbounds_bp, returns_bp, settings_bp, customers_bp):
            self.app.register_blueprint(blueprint)
        self.client = self.app.test_client()

    def test_page_reader_cannot_write_customer_or_return(self):
        headers = {'Test-Scope': 'customer-read'}
        self.assertEqual(self.client.get('/api/customers', headers=headers).status_code, 200)
        self.assertEqual(self.client.post('/api/customers', headers=headers, json={}).status_code, 403)
        self.assertEqual(self.client.put('/api/customers/1', headers=headers, json={}).status_code, 403)
        self.assertEqual(self.client.delete('/api/customers/1', headers=headers).status_code, 403)
        self.assertEqual(self.client.post('/api/returns', headers=headers, json={}).status_code, 403)
        self.assertEqual(self.client.get('/api/customers/receivables', headers=headers).status_code, 403)

    def test_admin_sales_reader_can_read_orders_without_touch_permission(self):
        response = self.client.get('/api/orders', headers={'Test-Scope': 'sales-read'})
        self.assertEqual(response.status_code, 200, response.get_json())

    def test_return_audit_and_reverse_require_separate_permissions(self):
        audit = {'Test-Scope': 'return-auditor'}
        reverse = {'Test-Scope': 'return-reverser'}
        self.assertEqual(self.client.post('/api/returns/999/reverse-audit', headers=audit).status_code, 403)
        self.assertEqual(self.client.post('/api/returns/999/audit', headers=reverse).status_code, 403)
        self.assertEqual(self.client.post('/api/returns/999/audit', headers=audit).status_code, 404)
        self.assertEqual(self.client.post('/api/returns/999/reverse-audit', headers=reverse).status_code, 404)

    def _receipt(self, *lines, store=1, warehouse=1):
        created = self.client.post('/api/stock-inbounds', json={
            'warehouseId': warehouse, 'storeId': store, 'documentDate': '2026-12-15',
            'type': 'finished-product', 'documentSource': 'production',
            'items': [{'productId': product, 'warehouseId': warehouse, 'receivedQty': qty,
                       'binCode': bin_code, 'batchNo': batch, 'unitPrice': 7}
                      for product, qty, bin_code, batch in lines],
        })
        self.assertEqual(created.status_code, 201, created.get_json())
        record = created.get_json()['stockIn']
        posted = self.client.post(f"/api/stock-inbounds/{record['id']}/audit", json={'version': record['version']})
        self.assertEqual(posted.status_code, 200, posted.get_json())
        return posted.get_json()['stockIn']

    def _payload(self, *lines, key=None, store=1):
        payload = {
            'storeId': store, 'warehouseId': lines[0][1], 'customerId': 1, 'orderDate': '2026-12-15',
            'contactPerson': '收货人', 'contactPhone': '13800000000',
            'items': [{'productId': product, 'warehouseId': warehouse, 'quantity': quantity,
                       'goodsName': '套件', 'unit': '件', 'amount': 2 * quantity}
                      for product, warehouse, quantity in lines],
        }
        if key:
            payload['idempotencyKey'] = key
        return payload

    def _order(self, *lines, **kwargs):
        response = self.client.post('/api/orders', json=self._payload(*lines, **kwargs))
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()['data']

    def _assert_balance(self, expected, *, warehouse=1, product=1):
        response = self.client.get('/api/stock-balances', query_string={
            'type': 'finished-product', 'warehouseId': warehouse,
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        balance = next(row for row in response.get_json() if row['productId'] == product)
        self.assertEqual(tuple(balance[k] for k in ('quantity', 'reservedQuantity', 'availableQuantity')), expected)

    def _set_allow_negative_stock(self, enabled):
        saved = self.client.put('/api/settings/parameters', json={'allowNegativeStock': enabled})
        self.assertEqual(saved.status_code, 200, saved.get_json())
        self.assertIs(saved.get_json()['data']['allowNegativeStock'], enabled)

    def _attribute_product(self):
        with db.get_db() as conn:
            conn.execute('UPDATE products SET enable_attributes = 1, specification = ?, attribute_combinations = ? WHERE id = 1', (
                '20支/盒', json.dumps([{'id': 1, 'name': '草莓味'}, {'id': 2, 'name': '苹果味'}]),
            ))

    def _attribute_mode(self, merged):
        saved = self.client.put('/api/settings/parameters', json={'attributeStockMerged': merged})
        self.assertEqual(saved.status_code, 200, saved.get_json())
        self.assertIs(saved.get_json()['data']['attributeStockMerged'], merged)

    def _attribute_receipt(self, variant, quantity=100):
        created = self.client.post('/api/stock-inbounds', json={
            'warehouseId': 1, 'storeId': 1, 'documentDate': '2026-12-15',
            'type': 'finished-product', 'documentSource': 'production',
            'items': [{'productId': 1, 'variantId': variant, 'specification': '20支/盒',
                       'warehouseId': 1, 'receivedQty': quantity, 'batchNo': f'B-{variant}', 'unitPrice': 7}],
        })
        self.assertEqual(created.status_code, 201, created.get_json())
        record = created.get_json()['stockIn']
        posted = self.client.post(f"/api/stock-inbounds/{record['id']}/audit", json={'version': record['version']})
        self.assertEqual(posted.status_code, 200, posted.get_json())
        return posted.get_json()['stockIn']

    def _attribute_order_response(self, variant, quantity):
        payload = self._payload((1, 1, quantity))
        payload['items'][0].update(variantId=variant, spec='20支/盒')
        return self.client.post('/api/orders', json=payload)

    def test_merged_attributes_share_stock_and_keep_specification_separate(self):
        self._attribute_product()
        self._set_allow_negative_stock(False)
        receipt = self._attribute_receipt(1)
        self.assertEqual(receipt['items'][0]['specification'], '20支/盒')
        self.assertEqual(receipt['items'][0]['variantName'], '草莓味')
        order = self._attribute_order_response(2, 60)
        self.assertEqual(order.status_code, 200, order.get_json())
        self.assertEqual(self._attribute_order_response(1, 41).status_code, 409)
        unspecified = self._attribute_order_response(0, 10)
        self.assertEqual(unspecified.status_code, 200, unspecified.get_json())
        self._assert_balance((100, 70, 30))
        endpoint = f"/api/orders/{order.get_json()['orderId']}"
        shipped = self.client.put(endpoint, json={'status': 'shipped', 'stockRevision': 0})
        self.assertEqual(shipped.status_code, 200, shipped.get_json())
        self._assert_balance((40, 10, 30))
        with db.get_db() as conn:
            self.assertEqual({row[0] for row in conn.execute('SELECT variant_id FROM stock_movements')}, {0})
        catalog = self.client.get('/api/products/inventory').get_json()
        product = next(item for item in catalog if item['id'] == 1)
        self.assertIs(product['attributeStockMerged'], True)
        self.assertEqual([variant['availableQuantity'] for variant in product['attributeCombinations']], [30, 30])
        restored = self.client.put(endpoint, json={'status': 'completed', 'stockRevision': 1})
        self.assertEqual(restored.status_code, 200, restored.get_json())
        self._assert_balance((100, 70, 30))

    def test_separate_attributes_require_choice_and_never_borrow_other_attribute_stock(self):
        self._attribute_product()
        self._set_allow_negative_stock(False)
        self._attribute_mode(False)
        self._attribute_receipt(1, 10)
        self._attribute_receipt(2, 5)
        self.assertEqual(self._attribute_order_response(0, 1).status_code, 400)
        self.assertEqual(self._attribute_order_response(2, 6).status_code, 409)
        order = self._attribute_order_response(2, 3)
        self.assertEqual(order.status_code, 200, order.get_json())
        shipped = self.client.put(f"/api/orders/{order.get_json()['orderId']}", json={'status': 'shipped', 'stockRevision': 0})
        self.assertEqual(shipped.status_code, 200, shipped.get_json())
        balances = self.client.get('/api/stock-balances?type=finished-product').get_json()
        self.assertEqual({item['variantId']: item['quantity'] for item in balances}, {1: 10, 2: 2})
        draft = self.client.post('/api/stock-inbounds', json={
            'warehouseId': 1, 'storeId': 1, 'documentDate': '2026-12-15',
            'type': 'finished-product', 'documentSource': 'production',
            'items': [{'productId': 1, 'variantId': 0, 'warehouseId': 1, 'receivedQty': 1, 'batchNo': 'NO-ATTRIBUTE'}],
        })
        self.assertEqual(draft.status_code, 201, draft.get_json())
        record = draft.get_json()['stockIn']
        rejected = self.client.post(f"/api/stock-inbounds/{record['id']}/audit", json={'version': record['version']})
        self.assertIn(rejected.status_code, (400, 409), rejected.get_json())

    def test_merge_existing_attribute_stock_and_reverse_to_original_buckets(self):
        self._attribute_product()
        self._set_allow_negative_stock(False)
        self._attribute_mode(False)
        self._attribute_receipt(1, 10)
        self._attribute_receipt(2, 5)
        self._attribute_mode(True)
        self._assert_balance((15, 0, 15))
        order = self._attribute_order_response(2, 12)
        self.assertEqual(order.status_code, 200, order.get_json())
        endpoint = f"/api/orders/{order.get_json()['orderId']}"
        shipped = self.client.put(endpoint, json={'status': 'shipped', 'stockRevision': 0})
        self.assertEqual(shipped.status_code, 200, shipped.get_json())
        self._assert_balance((3, 0, 3))
        restored = self.client.put(endpoint, json={'status': 'completed', 'stockRevision': 1})
        self.assertEqual(restored.status_code, 200, restored.get_json())
        with db.get_db() as conn:
            balances = conn.execute('SELECT variant_id, SUM(quantity) FROM stock_balances GROUP BY variant_id').fetchall()
            self.assertEqual(dict(balances), {1: 10, 2: 5})

    def test_disabling_merge_does_not_guess_attribute_for_shared_stock(self):
        self._attribute_product()
        self._set_allow_negative_stock(False)
        self._attribute_receipt(1, 100)
        order = self._attribute_order_response(1, 3)
        self.assertEqual(order.status_code, 200, order.get_json())
        self._attribute_mode(False)
        self.assertEqual(self._attribute_order_response(1, 1).status_code, 409)
        rejected = self.client.put(f"/api/orders/{order.get_json()['orderId']}", json={'status': 'shipped', 'stockRevision': 0})
        self.assertEqual(rejected.status_code, 409, rejected.get_json())
        with db.get_db() as conn:
            self.assertEqual(conn.execute('SELECT SUM(quantity) FROM stock_balances').fetchone()[0], 100)

    def test_negative_stock_parameter_defaults_to_on_and_requires_settings_permission(self):
        url = '/api/settings/parameters'
        response = self.client.get(url)
        self.assertIs(response.get_json()['data']['allowNegativeStock'], True)
        self.assertIs(response.get_json()['data']['allowNegativeRawMaterial'], True)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        for scope, status in (('warehouse-1', 403), ('anonymous', 401)):
            headers = {'Test-Scope': scope}
            self.assertEqual(self.client.get(url, headers=headers).status_code, status)
            self.assertEqual(self.client.put(url, headers=headers, json={'allowNegativeStock': False}).status_code, status)
            self.assertEqual(self.client.put(url, headers=headers, json={'allowNegativeRawMaterial': False}).status_code, status)
        self.assertIs(self.client.get(url).get_json()['data']['allowNegativeStock'], True)
        self._set_allow_negative_stock(False)
        for data in ({}, {'allowNegativeStock': 'true'}, {'allowNegativeStock': 1}):
            self.assertEqual(self.client.put(url, json=data).status_code, 400)
        self.assertIs(self.client.get(url).get_json()['data']['allowNegativeStock'], False)

    def test_parameter_updates_are_independent_and_invalid_updates_change_nothing(self):
        url = '/api/settings/parameters'
        self._set_allow_negative_stock(False)
        response = self.client.put(url, json={'allowNegativeRawMaterial': False})
        self.assertEqual(response.get_json()['data'], {'allowNegativeStock': False, 'allowNegativeRawMaterial': False, 'attributeStockMerged': True})
        self._set_allow_negative_stock(True)
        self.assertEqual(self.client.get(url).get_json()['data'], {'allowNegativeStock': True, 'allowNegativeRawMaterial': False, 'attributeStockMerged': True})
        rejected = self.client.put(url, json={'allowNegativeStock': False, 'allowNegativeRawMaterial': 'true'})
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(self.client.get(url).get_json()['data'], {'allowNegativeStock': True, 'allowNegativeRawMaterial': False, 'attributeStockMerged': True})

    def test_document_number_settings_merge_single_rule_updates(self):
        url = '/api/settings/document-numbers'
        original = self.client.get(url).get_json()['data']['rules']
        by_type = {rule['type']: rule for rule in original}
        self.assertEqual(len(by_type), 14)
        for key, label, prefix in (
            ('inventory_stocktake', '库存盘点单', 'PD'),
            ('warehouse_transfer', '仓库调拨单', 'DBT'),
        ):
            rule = by_type[key]
            self.assertEqual((rule['label'], rule['prefix'], rule['digits'], rule['mode']),
                             (label, prefix, 6, 'total'))
            self.assertEqual(rule['dateParts'], ['year', 'month', 'day'])
        self.assertEqual(by_type['inventory_stocktake']['suffixSeparator'], '-')
        sales, purchase = (next(rule for rule in original if rule['type'] == key)
                           for key in ('sales_order', 'purchase_order'))

        for rule, prefix in ((sales, 'xs'), (purchase, 'PO')):
            saved = self.client.put(url, json={'rules': [dict(rule, prefix=prefix)]})
            self.assertEqual(saved.status_code, 200, saved.get_json())
            self.assertEqual(saved.get_json()['message'], '单号规则已保存')

        expected = [dict(rule, prefix={'sales_order': 'XS', 'purchase_order': 'PO'}.get(rule['type'], rule['prefix']))
                    for rule in original]
        self.assertEqual(saved.get_json()['data']['rules'], expected)

        rejected = self.client.put(url, json={'rules': [dict(sales, prefix='ALT'), dict(purchase, digits=0)]})
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(self.client.get(url).get_json()['data']['rules'], expected)

    def test_default_negative_stock_posts_shortfall_and_reverses_exact_locations(self):
        self._receipt((1, 4, 'A01', 'BATCH-A'))
        self._receipt((1, 20, 'A02', 'BATCH-B'), warehouse=2)
        order = self._order((1, 1, 10), (2, 1, 3))
        endpoint = f"/api/orders/{order['id']}"
        self._assert_balance((4, 10, -6))
        self._assert_balance((0, 3, -3), product=2)
        self._assert_balance((20, 0, 20), warehouse=2)
        inventory = self.client.get('/api/products/inventory', headers={'Test-Scope': 'warehouse-1'}).get_json()
        reserved_only = next(product for product in inventory if product['id'] == 2)
        fields = ('onHandQuantity', 'reservedQuantity', 'availableQuantity')
        self.assertEqual(tuple(reserved_only[field] for field in fields), (0, 3, -3))
        with db.get_db() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM stock_balances WHERE product_id=2').fetchone()[0], 0)
        for _ in range(2):
            shipped = self.client.put(endpoint, json={'status': 'shipped', 'stockRevision': 0})
            self.assertEqual(shipped.status_code, 200, shipped.get_json())
        self._assert_balance((-6, 0, -6))
        self._assert_balance((-3, 0, -3), product=2)
        self._assert_balance((20, 0, 20), warehouse=2)
        with db.get_db() as conn:
            movements = conn.execute('''
                SELECT product_id, warehouse_id, bin_code, batch_no, quantity FROM stock_movements
                WHERE source_type = 'sales_shipment' ORDER BY product_id, id
            ''').fetchall()
            self.assertEqual([tuple(row) for row in movements], [
                (1, 1, 'A01', 'BATCH-A', 4), (1, 1, '', '', 6), (2, 1, '', '', 3),
            ])

        self._set_allow_negative_stock(False)
        self._assert_balance((-6, 0, -6))
        self._receipt((1, 2, 'A03', 'BATCH-C'))
        self._assert_balance((-4, 0, -4))
        reversed_order = self.client.put(endpoint, json={'status': 'completed', 'stockRevision': 1})
        self.assertEqual(reversed_order.status_code, 200, reversed_order.get_json())
        self._assert_balance((6, 10, -4))
        self._assert_balance((0, 3, -3), product=2)
        with db.get_db() as conn:
            lots = conn.execute('''
                SELECT bin_code, batch_no, quantity FROM stock_balances WHERE warehouse_id=1 AND product_id=1 ORDER BY id
            ''').fetchall()
            self.assertEqual([tuple(row) for row in lots], [('A01', 'BATCH-A', 4), ('', '', 0), ('A03', 'BATCH-C', 2)])
        self.assertEqual(self.client.delete(endpoint).status_code, 200)
        self._assert_balance((6, 0, 6))

    def test_disabling_negative_stock_rechecks_existing_orders_and_rolls_back_whole_shipment(self):
        self._receipt((1, 10, '', 'A'))
        order = self._order((1, 1, 4), (1, 2, 5))
        endpoint = f"/api/orders/{order['id']}"
        self._set_allow_negative_stock(False)
        blocked_order = self.client.post('/api/orders', json=self._payload((1, 2, 1)))
        self.assertEqual(blocked_order.status_code, 409, blocked_order.get_json())
        self.assertEqual(blocked_order.get_json()['code'], 'insufficient_stock')
        blocked_shipment = self.client.put(endpoint, json={'status': 'shipped', 'stockRevision': 0})
        self.assertEqual(blocked_shipment.status_code, 409, blocked_shipment.get_json())
        self.assertEqual(blocked_shipment.get_json()['code'], 'insufficient_stock')
        self.assertEqual(self.client.get(endpoint).get_json()['stock_state'], 'reserved')
        self._assert_balance((10, 4, 6))
        self._assert_balance((0, 5, -5), warehouse=2)
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements WHERE source_type='sales_shipment'").fetchone()[0], 0)
        self._set_allow_negative_stock(True)
        self.assertEqual(self.client.put(endpoint, json={'status': 'shipped', 'stockRevision': 0}).status_code, 200)
        self._assert_balance((6, 0, 6))
        self._assert_balance((-5, 0, -5), warehouse=2)

    def test_roadmap_flow_and_finance_audit_independent_of_shipment(self):
        self._receipt((1, 100, '', 'B01'))
        self._assert_balance((100, 0, 100))
        order = self._order((1, 1, 10))
        endpoint = f"/api/orders/{order['id']}"
        self._assert_balance((100, 10, 90))
        changed = self.client.put(endpoint, json=self._payload((1, 1, 15)))
        self.assertEqual(changed.status_code, 200, changed.get_json())
        self._assert_balance((100, 15, 85))
        self.assertEqual(self.client.put(endpoint, json={'status': 'completed'}).status_code, 200)
        self._assert_balance((100, 15, 85))
        for _ in range(2):
            shipped = self.client.put(endpoint, json={'status': 'shipped', 'logistics_no': 'TEST-OUT'})
            self.assertEqual(shipped.status_code, 200, shipped.get_json())
            self.assertEqual(shipped.get_json()['data']['stock_state'], 'shipped')
        self._assert_balance((85, 0, 85))

        for state in (1, 0, 1):
            audited = self.client.put(endpoint, json={'audit_state': state})
            self.assertEqual(audited.status_code, 200, audited.get_json())
            self._assert_balance((85, 0, 85))

        created = self.client.post('/api/returns', json={
            'storeId': 1, 'customerId': 1, 'originalOrderNumber': order['order_number'],
            'returnDate': '2026-12-15', 'items': [{'productId': 1, 'warehouseId': 1, 'quantity': 3, 'amount': 6}],
        })
        self.assertEqual(created.status_code, 201, created.get_json())
        self._assert_balance((85, 0, 85))
        returned = self.client.post(f"/api/returns/{created.get_json()['returnId']}/audit")
        self.assertEqual(returned.status_code, 200, returned.get_json())
        self._assert_balance((88, 0, 88))
        with db.get_db() as conn:
            rows = conn.execute("SELECT source_type, quantity FROM stock_movements ORDER BY id").fetchall()
            self.assertEqual([tuple(row) for row in rows], [('stock_inbound', 100), ('sales_shipment', 15), ('sales_return', 3)])
            self.assertEqual(conn.execute('SELECT stock FROM inventory WHERE product_id=1').fetchone()[0], 88)

    def test_move_warehouse_and_product_cancel_only_actual_reservation(self):
        self._set_allow_negative_stock(False)
        self._receipt((1, 100, '', 'A'))
        self._receipt((1, 4, '', 'B'), (2, 25, '', 'C'), warehouse=2)
        order = self._order((1, 1, 10), (1, 1, 5))
        endpoint = f"/api/orders/{order['id']}"
        failed = self.client.put(endpoint, json=self._payload((1, 2, 6), (2, 2, 25)))
        self.assertEqual(failed.status_code, 409, failed.get_json())
        self._assert_balance((100, 15, 85))
        self._assert_balance((4, 0, 4), warehouse=2)
        self._assert_balance((25, 0, 25), warehouse=2, product=2)
        for _ in range(2):
            moved = self.client.put(endpoint, json=self._payload((1, 2, 3), (2, 2, 20)))
            self.assertEqual(moved.status_code, 200, moved.get_json())
        self._assert_balance((100, 0, 100))
        self._assert_balance((4, 3, 1), warehouse=2)
        self._assert_balance((25, 20, 5), warehouse=2, product=2)
        self.assertEqual(self.client.delete(endpoint).status_code, 200)
        self.assertEqual(self.client.delete(endpoint).status_code, 404)
        self._assert_balance((4, 0, 4), warehouse=2)
        self._assert_balance((25, 0, 25), warehouse=2, product=2)

    def test_create_retries_and_concurrent_reservation(self):
        self._set_allow_negative_stock(False)
        self._receipt((1, 10, '', 'A'))
        barrier = threading.Barrier(2)

        def submit(key):
            with self.app.test_client() as session:
                barrier.wait(timeout=5)
                response = session.post('/api/orders', json=self._payload((1, 1, 10), key=key))
                return key, response.status_code, response.get_json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, ['first', 'second']))
        self.assertEqual(sorted(row[1] for row in results), [200, 409], results)
        key, _, original = next(row for row in results if row[1] == 200)
        replayed = self.client.post('/api/orders', json=self._payload((1, 1, 10), key=key))
        self.assertEqual(replayed.get_json()['orderId'], original['orderId'])
        mismatch = self.client.post('/api/orders', json=self._payload((1, 1, 9), key=key))
        self.assertEqual(mismatch.status_code, 409)
        self._assert_balance((10, 10, 0))
        with db.get_db() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0], 1)
        self.assertEqual(self.client.delete(f"/api/orders/{original['orderId']}").status_code, 200)
        self.assertEqual(self.client.post('/api/orders', json=self._payload((1, 1, 10), key=key)).status_code, 409)
        self._assert_balance((10, 0, 10))

    def test_reversal_restores_exact_lots_and_returns_to_reserved(self):
        self._receipt((1, 4, 'A01', 'A'), (1, 6, 'A02', 'B'))
        order = self._order((1, 1, 7))
        endpoint = f"/api/orders/{order['id']}"
        self.assertEqual(self.client.put(endpoint, json={'status': 'shipped', 'stockRevision': 0}).status_code, 200)
        self.assertEqual(self.client.delete(endpoint).status_code, 409)
        self.assertEqual(self.client.put(endpoint, json=self._payload((1, 1, 8))).status_code, 409)
        self.assertEqual(self.client.put(endpoint, json=self._payload((1, 1, 7))).status_code, 200)
        for _ in range(2):
            self.assertEqual(self.client.put(endpoint, json={'status': 'completed', 'stockRevision': 1}).status_code, 200)
        self._assert_balance((10, 7, 3))
        with db.get_db() as conn:
            lot_rows = conn.execute('SELECT bin_code, batch_no, quantity FROM stock_balances ORDER BY id').fetchall()
            self.assertEqual([tuple(row) for row in lot_rows], [('A01', 'A', 4), ('A02', 'B', 6)])
        delayed = self.client.put(endpoint, json={'status': 'shipped', 'stockRevision': 0})
        self.assertEqual(delayed.status_code, 409, delayed.get_json())
        self._assert_balance((10, 7, 3))
        self.assertEqual(self.client.put(endpoint, json={'status': 'shipped', 'stockRevision': 2}).status_code, 200)
        self.assertEqual(self.client.get(endpoint).get_json()['stock_revision'], 3)
        movements = self.client.get('/api/stock-movements?productId=1&type=finished-product').get_json()
        history = [(row['sourceType'], row['quantity'], row['balanceAfter']) for row in movements[:3]]
        self.assertEqual(history, [('sales_shipment', 7, 3), ('sales_shipment_reversal', 7, 10), ('sales_shipment', 7, 3)])

    def test_stock_remains_reserved_when_receipt_rollback_would_leave_shortfall(self):
        receipt = self._receipt((1, 10, '', 'B1'))
        order = self._order((1, 1, 6))
        endpoint = f"/api/stock-inbounds/{receipt['id']}/audit"
        reverse = self.client.delete(endpoint, json={'version': receipt['version']})
        self.assertEqual(reverse.status_code, 409, reverse.get_json())
        self.assertIn('已有销售预占', reverse.get_json()['message'])
        self._assert_balance((10, 6, 4))
        self.assertEqual(self.client.delete(f"/api/orders/{order['id']}").status_code, 200)
        self.assertEqual(self.client.delete(endpoint, json={'version': receipt['version']}).status_code, 200)

    def test_inventory_and_dashboard_use_same_scoped_quantities(self):
        self._receipt((1, 100, '', 'A'))
        self._receipt((1, 50, '', 'B'), warehouse=2)
        self._receipt((1, 30, '', 'C'), store=2, warehouse=3)
        self._order((1, 1, 10), (1, 2, 5))
        with db.get_db() as conn:
            conn.execute('UPDATE inventory SET stock=9999, min_stock=95 WHERE product_id=1')
            conn.execute('UPDATE products SET enabled=0 WHERE id=2')
            conn.execute("INSERT INTO stock_balances (product_type, product_id, store_id, warehouse_id, quantity) "
                         "VALUES ('finished-product', 1, 0, 1, 33)")
        for headers, query, expected in (
            ({}, {}, (180, 15, 165, 0)),
            ({'Test-Scope': 'warehouse-1'}, {}, (100, 10, 90, 1)),
            ({}, {'storeId': 1, 'warehouseId': 1}, (100, 10, 90, 1)),
            ({}, {'storeId': 1, 'warehouseId': 2}, (50, 5, 45, 1)),
        ):
            inventory = self.client.get('/api/products/inventory', query_string=query, headers=headers).get_json()
            product = next(row for row in inventory if row['id'] == 1)
            dashboard = self.client.get('/api/admin/dashboard/inventory', query_string=query, headers=headers)
            self.assertEqual(dashboard.status_code, 200, dashboard.get_json())
            totals = dashboard.get_json()['products']
            fields = ('onHandQuantity', 'reservedQuantity', 'availableQuantity')
            self.assertEqual(tuple(product[k] for k in fields), expected[:3])
            self.assertEqual(totals['lowStock'], expected[3])
            self.assertEqual(product['stock'], expected[0])

    def test_invalid_qty_warehouse_and_shipment_scope(self):
        self._receipt((1, 25, '', 'A'), warehouse=2)
        for overrides in ({'quantity': 0}, {'quantity': -1}, {'quantity': 'NaN'}, {'warehouseId': 3}):
            payload = self._payload((1, 2, 5))
            payload['items'][0].update(overrides)
            response = self.client.post('/api/orders', json=payload)
            self.assertEqual(response.status_code, 400, response.get_json())
        order = self._order((1, 2, 5))
        forbidden = self.client.put(f"/api/orders/{order['id']}", json={'status': 'shipped'},
                                    headers={'Test-Scope': 'warehouse-1'})
        self.assertEqual(forbidden.status_code, 403, forbidden.get_json())
        self._assert_balance((25, 5, 20), warehouse=2)

        self._receipt((1, 20, '', 'B'))
        order = self._order((1, 1, 5))
        endpoint = f"/api/orders/{order['id']}"
        warehouse_user = {'Test-Scope': 'warehouse-1'}
        self.assertEqual(self.client.put(endpoint, json={'status': 'completed'}, headers=warehouse_user).status_code, 403)
        self.assertEqual(self.client.put(endpoint, json={'status': 'completed'}).status_code, 200)
        self.assertEqual(self.client.put(endpoint, json={'status': 'shipped', 'stockRevision': 0},
                                         headers=warehouse_user).status_code, 200)
        self._assert_balance((15, 0, 15))
        self.assertEqual(self.client.put(endpoint, json={'status': 'completed', 'stockRevision': 1},
                                         headers=warehouse_user).status_code, 200)
        self._assert_balance((20, 5, 15))

    def test_legacy_order_and_unknown_stock_remain_unmodified_until_explicit_confirmation(self):
        self._receipt((1, 100, '', 'A'))
        with db.get_db() as conn:
            conn.execute('UPDATE inventory SET stock=90 WHERE product_id=1')
            conn.execute("INSERT INTO stock_balances (product_type, product_id, store_id, warehouse_id, quantity) "
                         "VALUES ('finished-product', 1, 0, 0, 12)")
            order_id = conn.execute('''
                INSERT INTO orders (order_number, date, status, customer_id, warehouse_id, store_id, order_goods)
                VALUES ('LEGACY-1', '2026-12-14', 'completed', 1, 1, 1, ?)
            ''', (json.dumps([{'product_id': 1, 'warehouse_id': 1, 'quantity': 15}]),)).lastrowid
        endpoint = f'/api/orders/{order_id}'
        self.assertEqual(self.client.get(endpoint).get_json()['stock_state'], 'needs_review')
        self.assertEqual(self.client.put(endpoint, json={'status': 'shipped'}).get_json()['code'], 'legacy_stock_review')
        self.assertEqual(self.client.put(endpoint, json=self._payload((1, 1, 17))).get_json()['code'], 'legacy_stock_review')
        self._assert_balance((100, 0, 100))
        before_report = self.path.read_bytes()
        report = build_report(self.path)
        self.assertEqual(self.path.read_bytes(), before_report)
        self.assertEqual(report['legacy_sales_orders_to_review'][0]['saved_lines'][0]['quantity'], 15)
        self.assertEqual(report['legacy_vs_posted_by_product'][0]['difference'], -22)
        self.assertEqual(report['unknown_or_mismatched_locations'][0]['warehouse_id'], 0)
        reviewed = self.client.put(endpoint, json={**self._payload((1, 1, 17)), 'confirmLegacyStock': True})
        self.assertEqual(reviewed.status_code, 200, reviewed.get_json())
        self._assert_balance((100, 17, 83))
        self.assertEqual(self.client.delete(endpoint).status_code, 200)
        self._assert_balance((100, 0, 100))
        with db.get_db() as conn:
            self.assertEqual(conn.execute('SELECT stock FROM inventory WHERE product_id=1').fetchone()[0], 90)
