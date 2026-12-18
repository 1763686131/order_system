from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.orders import orders_bp
from utils.permission_catalog import ADMIN_SALES_ORDER_PERMISSIONS


class CustomerProductUsageTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        self.conn.executescript("""
            CREATE TABLE stores (id INTEGER PRIMARY KEY, status TEXT);
            CREATE TABLE customers (
                id INTEGER PRIMARY KEY, store_id INTEGER, customer_name TEXT
            );
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY, store_id INTEGER, type INTEGER,
                customer_id INTEGER, order_client TEXT, audit_state INTEGER,
                date TEXT, order_goods TEXT, contact_person TEXT, contact_phone TEXT,
                contact_address TEXT, receiver_name TEXT, receiver_phone TEXT,
                receiver_address TEXT, logistics_service TEXT, goods_packaging TEXT
            );
            INSERT INTO stores VALUES
                (1, 'active'), (2, 'active'), (3, 'inactive');
            INSERT INTO customers VALUES
                (10, 1, 'Buyer A'), (11, 1, 'Legacy Buyer'),
                (12, 2, 'Buyer B'), (13, 1, 'Buyer C'),
                (14, 3, 'Buyer D'), (15, 1, 'Legacy Buyer');
        """)
        self.user = {
            "id": 1,
            "canAccessAdmin": True,
            "permissions": [ADMIN_SALES_ORDER_PERMISSIONS["create"]],
            "storeIds": [1, 3],
        }

        patcher = patch("routes.orders.get_db", self.get_db)
        patcher.start()
        self.addCleanup(patcher.stop)

        app = Flask(__name__)
        app.config["TESTING"] = True

        @app.before_request
        def set_current_user():
            g.current_user = self.user

        app.register_blueprint(orders_bp)
        self.client = app.test_client()

        self.add_order(1, 1, 10, "Buyer A", [
            {"product_id": 20}, {"product_id": 20}, {"productId": "10"},
            None, True, {"product_id": "invalid"}, {"product_id": -2},
            {"product_id": 2**64},
        ])
        self.add_order(2, 1, 10, "Buyer A", [
            {"product_id": 20}, {"product_id": 30}
        ])
        self.add_order(3, 1, 10, "Buyer A", [{"product_id": 90}], audit_state=2)
        self.add_order(4, 1, 10, "Buyer A", "malformed json")
        self.add_order(5, None, None, "Buyer A", [{"product_id": 30}], store_type=1)
        self.add_order(6, 1, 11, "Buyer A", [{"product_id": 40}])
        self.add_order(7, 2, 12, "Buyer B", [{"product_id": 50}])
        self.add_order(8, 1, 13, "Buyer C", [])
        self.add_order(9, None, None, "Legacy Buyer", [{"product_id": 60}], store_type=1)
        self.add_order(10, 2, 10, "Buyer A", [{"product_id": 70}])
        self.add_order(11, 3, 14, "Buyer D", [{"product_id": 80}])

    @contextmanager
    def get_db(self):
        yield self.conn

    def add_order(
        self, order_id, store_id, customer_id, order_client, goods,
        *, store_type=1, audit_state=0,
    ):
        self.conn.execute("""
            INSERT INTO orders (
                id, store_id, type, customer_id, order_client, audit_state,
                date, order_goods, contact_person, contact_phone, contact_address,
                logistics_service, goods_packaging
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            order_id, store_id, store_type, customer_id, order_client,
            audit_state, f"2026-11-{order_id:02d}",
            goods if isinstance(goods, str) else json.dumps(goods),
            "Receiver", "123", "Street", '["Delivery"]', "Box",
        ))

    def history(self, customer_id, store_id=1):
        return self.client.get("/api/orders/customer-history", query_string={
            "storeId": store_id,
            "customerId": customer_id,
            "activeStoresOnly": 1,
        })

    def test_counts_distinct_products_per_sales_order_for_exact_customer(self):
        response = self.history(10)
        self.assertEqual(response.status_code, 200, response.get_json())
        data = response.get_json()
        self.assertEqual(data["productUsage"], {"10": 1, "20": 2, "30": 2})
        self.assertEqual(data["contacts"], [{
            "name": "Receiver", "phone": "123", "address": "Street",
        }])
        self.assertEqual(data["logisticsServices"], ["Delivery"])
        self.assertEqual(data["packagingOptions"], ["Box"])

    def test_legacy_customer_name_matches_only_when_unique_at_store(self):
        response = self.history(11)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["productUsage"], {"40": 1})

        self.conn.execute("DELETE FROM customers WHERE id = 15")
        response = self.history(11)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["productUsage"], {"40": 1, "60": 1})
        self.assertEqual(self.history(13).get_json()["productUsage"], {})

    def test_attribute_usage_counts_distinct_pairs_per_order_with_customer_scope(self):
        self.add_order(12, 1, 10, "Buyer A", [
            {"product_id": 20, "variant_id": 101},
            {"productId": "20", "variantId": "101"},
            {"productId": 20, "variantId": 102},
            {"productId": 30, "variantId": 101},
            {"productId": 20},
            {"productId": 20, "variantId": -1},
            {"productId": 20, "variantId": "invalid"},
            {"productId": 20, "variantId": 2**64},
            {"productId": -1, "variantId": 101},
        ])
        self.add_order(13, 1, 10, "Buyer A", [{"product_id": 20, "variant_id": 101}])
        self.add_order(14, 1, 10, "Buyer A", [{"product_id": 20, "variant_id": 102}], audit_state=2)
        self.add_order(15, 2, 10, "Buyer A", [{"product_id": 20, "variant_id": 102}])
        self.add_order(16, 1, 13, "Buyer C", [{"product_id": 20, "variant_id": 102}])
        response = self.history(10)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["variantUsage"], {
            "20": {"101": 2, "102": 1}, "30": {"101": 1},
        })

    def test_customer_and_active_store_scope_are_enforced(self):
        self.assertEqual(self.history(12, store_id=2).status_code, 403)
        self.user["storeIds"].append(2)
        self.assertEqual(
            self.history(12, store_id=2).get_json()["productUsage"], {"50": 1}
        )
        self.assertEqual(self.history(14, store_id=3).status_code, 404)
        self.assertEqual(self.history(999).status_code, 404)

    def test_accounts_without_order_permission_cannot_read_usage(self):
        self.user["permissions"] = []
        self.assertEqual(self.history(10).status_code, 403)


if __name__ == "__main__":
    unittest.main()
