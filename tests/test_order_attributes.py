"""Attribute names stay independent from specifications and survive catalog edits."""

import json
import unittest

import test_sales_stock as stock_tests

from utils import db


class OrderAttributeTests(unittest.TestCase):
    setUp = stock_tests.SalesStockTests.setUp
    _payload = stock_tests.SalesStockTests._payload

    def configure_product(self):
        with db.get_db() as conn:
            conn.execute('''
                UPDATE products SET enable_attributes = 1, specification = '100支/箱',
                    attribute_combinations = ? WHERE id = 1
            ''', (json.dumps([
                {'id': 101, 'name': '草莓味', 'enabled': True},
                {'id': 102, 'name': '苹果味', 'enabled': True},
            ]),))

    def sales_payload(self, variant_id=101):
        payload = self._payload((1, 1, 2))
        payload['items'][0].update(variantId=variant_id, variantName='请求中的旧名称', spec='100支/箱')
        return payload

    def test_sales_attributes_save_and_edit_separately_from_specification(self):
        self.configure_product()
        response = self.client.post('/api/orders', json=self.sales_payload())
        self.assertEqual(response.status_code, 200, response.get_json())
        order = response.get_json()['data']
        self.assertEqual(order['order_goods'][0]['spec'], '100支/箱')
        self.assertEqual(order['order_goods'][0]['variant_name'], '草莓味')

        endpoint = f"/api/orders/{order['id']}"
        updated = self.client.put(endpoint, json=self.sales_payload(102))
        self.assertEqual(updated.status_code, 200, updated.get_json())
        item = self.client.get(endpoint).get_json()['order_goods'][0]
        self.assertEqual((item['spec'], item['variant_id'], item['variant_name']),
                         ('100支/箱', 102, '苹果味'))
        with db.get_db() as conn:
            conn.execute('UPDATE products SET attribute_combinations = ? WHERE id = 1',
                         (json.dumps([{'id': 102, 'name': '改名后的苹果味'}]),))
        self.assertEqual(self.client.get(endpoint).get_json()['order_goods'][0]['variant_name'], '苹果味')
        saved_again = self.client.put(endpoint, json=self.sales_payload(102))
        self.assertEqual(saved_again.status_code, 200, saved_again.get_json())
        self.assertEqual(self.client.get(endpoint).get_json()['order_goods'][0]['variant_name'], '苹果味')

    def test_disabled_attributes_cannot_be_added_or_increased_with_shared_stock(self):
        self.configure_product()
        created = self.client.post('/api/orders', json=self.sales_payload()).get_json()['data']
        endpoint = f"/api/orders/{created['id']}"
        with db.get_db() as conn:
            conn.execute('UPDATE products SET attribute_combinations = ? WHERE id = 1',
                         (json.dumps([{'id': 101, 'name': '草莓味', 'enabled': False}]),))
        rejected = self.client.post('/api/orders', json=self.sales_payload())
        self.assertEqual(rejected.status_code, 400, rejected.get_json())
        unchanged = self.client.put(endpoint, json=self.sales_payload())
        self.assertEqual(unchanged.status_code, 200, unchanged.get_json())
        increased = self.sales_payload()
        increased['items'][0]['quantity'] = 3
        rejected = self.client.put(endpoint, json=increased)
        self.assertEqual(rejected.status_code, 400, rejected.get_json())
        duplicated = self.sales_payload()
        duplicated['items'].append(dict(duplicated['items'][0]))
        rejected = self.client.put(endpoint, json=duplicated)
        self.assertEqual(rejected.status_code, 400, rejected.get_json())

    def test_legacy_attribute_order_can_be_edited_without_changing_stock_choice(self):
        self.configure_product()
        mode = self.client.put('/api/settings/parameters', json={'attributeStockMerged': False})
        self.assertEqual(mode.status_code, 200, mode.get_json())
        created = self.client.post('/api/orders', json=self.sales_payload()).get_json()['data']
        endpoint = f"/api/orders/{created['id']}"
        with db.get_db() as conn:
            conn.execute('DELETE FROM sales_stock_reservations WHERE order_id = ?', (created['id'],))
            conn.execute('DELETE FROM sales_order_stock WHERE order_id = ?', (created['id'],))
            conn.execute("UPDATE orders SET status = 'shipped' WHERE id = ?", (created['id'],))
        unchanged = self.client.put(endpoint, json=self.sales_payload())
        self.assertEqual(unchanged.status_code, 200, unchanged.get_json())
        changed = self.client.put(endpoint, json=self.sales_payload(102))
        self.assertEqual(changed.status_code, 409, changed.get_json())
        self.assertEqual(changed.get_json()['code'], 'legacy_stock_review')

    def test_legacy_sales_attribute_names_are_resolved_without_rewriting_goods(self):
        self.configure_product()
        created = self.client.post('/api/orders', json=self.sales_payload()).get_json()['data']
        goods = created['order_goods']
        goods[0].pop('variant_name')
        saved_json = json.dumps(goods)
        with db.get_db() as conn:
            conn.execute('UPDATE orders SET order_goods = ? WHERE id = ?', (saved_json, created['id']))
        item = self.client.get(f"/api/orders/{created['id']}").get_json()['order_goods'][0]
        self.assertEqual((item['variant_name'], item['spec']), ('草莓味', '100支/箱'))
        with db.get_db() as conn:
            self.assertEqual(conn.execute('SELECT order_goods FROM orders WHERE id = ?',
                                          (created['id'],)).fetchone()[0], saved_json)

    def test_history_price_for_new_attribute_falls_back_only_to_unassigned_legacy_price(self):
        legacy_payload = self._payload((1, 1, 1))
        legacy_payload['items'][0]['price'] = 10
        legacy = self.client.post('/api/orders', json=legacy_payload)
        self.assertEqual(legacy.status_code, 200, legacy.get_json())

        self.configure_product()
        other_variant_payload = self.sales_payload(102)
        other_variant_payload['items'][0]['price'] = 20
        other_variant = self.client.post('/api/orders', json=other_variant_payload)
        self.assertEqual(other_variant.status_code, 200, other_variant.get_json())

        fallback = self.client.get('/api/orders/history-price', query_string={
            'customerId': 1, 'productId': 1, 'variantId': 101,
        })
        self.assertEqual(fallback.status_code, 200, fallback.get_json())
        self.assertEqual(fallback.get_json()['price'], 10)

        exact_payload = self.sales_payload(101)
        exact_payload['items'][0]['price'] = 15
        exact = self.client.post('/api/orders', json=exact_payload)
        self.assertEqual(exact.status_code, 200, exact.get_json())
        newer_legacy_payload = self._payload((1, 1, 1))
        newer_legacy_payload['items'][0]['price'] = 12
        newer_legacy = self.client.post('/api/orders', json=newer_legacy_payload)
        self.assertEqual(newer_legacy.status_code, 200, newer_legacy.get_json())

        exact_price = self.client.get('/api/orders/history-price', query_string={
            'customerId': 1, 'productId': 1, 'variantId': 101,
        })
        other_attribute_price = self.client.get('/api/orders/history-price', query_string={
            'customerId': 1, 'productId': 1, 'variantId': 102,
        })
        self.assertEqual(exact_price.get_json()['price'], 15)
        self.assertEqual(other_attribute_price.get_json()['price'], 20)

    def test_return_attributes_are_snapshots_and_specification_stays_separate(self):
        self.configure_product()
        response = self.client.post('/api/returns', json={
            'storeId': 1, 'customerId': 1, 'returnDate': '2026-12-18',
            'originalOrderNumber': 'ZG-ATTRIBUTE', 'productType': 'finished-product',
            'items': [{'productId': 1, 'variantId': 101, 'variantName': '旧名称',
                       'goodsName': '棒棒糖', 'specification': '100支/箱',
                       'quantity': 1, 'warehouseId': 1, 'unit': '支'}],
        })
        self.assertEqual(response.status_code, 201, response.get_json())
        returned = response.get_json()['returnOrder']
        item = returned['items'][0]
        self.assertEqual((item['variantId'], item['variantName'], item['specification']),
                         (101, '草莓味', '100支/箱'))
        with db.get_db() as conn:
            conn.execute('UPDATE products SET attribute_combinations = ? WHERE id = 1',
                         (json.dumps([{'id': 101, 'name': '更名的草莓味'}]),))
        item = self.client.get(f"/api/returns/{returned['id']}").get_json()['items'][0]
        self.assertEqual(item['variantName'], '草莓味')


if __name__ == '__main__':
    unittest.main()
