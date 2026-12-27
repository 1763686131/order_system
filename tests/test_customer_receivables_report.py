from contextlib import contextmanager
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.customer_receivables_report import customer_receivables_report_bp
import routes.customer_receivables_report as report_module


class CustomerReceivableSnapshotApiTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        self.conn.executescript("""
            CREATE TABLE stores (id INTEGER PRIMARY KEY, name TEXT, status TEXT);
            CREATE TABLE customers (
                id INTEGER PRIMARY KEY, customer_code TEXT, customer_name TEXT,
                store_id INTEGER, status TEXT, initial_receivable REAL,
                initial_receivable_at TEXT, receivable REAL, created_at TEXT
            );
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY, order_number TEXT, date TEXT, audit_state INTEGER,
                store_id INTEGER, type INTEGER
            );
            CREATE TABLE payment_receipts (
                id INTEGER PRIMARY KEY, status TEXT, allocation_mode TEXT,
                document_date TEXT, store_id INTEGER, document_no TEXT
            );
            CREATE TABLE return_orders (
                id INTEGER PRIMARY KEY, return_number TEXT, original_order_number TEXT,
                return_date TEXT, writeoff_amount REAL, status TEXT,
                account_transaction_id INTEGER, store_id INTEGER
            );
            CREATE TABLE customer_account_transactions (
                id INTEGER PRIMARY KEY, customer_id INTEGER, order_id INTEGER,
                order_number TEXT, payment_id INTEGER, payment_number TEXT,
                transaction_type TEXT, status TEXT, created_at TEXT,
                order_receivable REAL, receivable_change REAL,
                stored_balance_applied REAL, receivable_after REAL, balance_change REAL
            );
            CREATE TABLE customer_payment_allocations (
                id INTEGER PRIMARY KEY, payment_id INTEGER, source_type TEXT,
                source_id INTEGER, amount REAL
            );
            INSERT INTO stores VALUES (1, '一店', 'active'), (2, '二店', 'active');
            INSERT INTO customers VALUES
                (1, 'C001', '测试客户', 1, 'active', 0, NULL, 150, '2025-01-01'),
                (2, 'C002', '无权客户', 2, 'active', 0, NULL, 30, '2025-01-01');
            INSERT INTO orders VALUES
                (101, 'SO-OLD', '2025-01-01', 1, 1, 1),
                (102, 'SO-NEW', '2025-02-01', 1, 1, 1);
            INSERT INTO payment_receipts VALUES
                (201, 'audited', 'fifo', '2025-03-01', 1, 'RC-201'),
                (202, 'audited', 'manual', '2025-04-01', 1, 'RC-202');
            INSERT INTO customer_account_transactions (
                id, customer_id, order_id, order_number, payment_id,
                transaction_type, status, created_at, order_receivable,
                receivable_change, stored_balance_applied, receivable_after, balance_change
            ) VALUES
                (1, 1, 101, 'SO-OLD', NULL, 'order_audit', 'active', '2025-01-01', 100, 100, 0, 100, 0),
                (2, 1, 102, 'SO-NEW', NULL, 'order_audit', 'active', '2025-02-01', 100, 100, 0, 200, 0),
                (3, 1, NULL, NULL, 201, 'customer_payment', 'active', '2025-03-01', 0, -30, 0, 170, 0),
                (4, 1, NULL, NULL, 202, 'customer_payment', 'active', '2025-04-01', 0, -20, 0, 150, 0),
                (5, 2, NULL, 'LEGACY', NULL, 'order_audit', 'active', '2025-01-01', 30, 30, 0, 30, 0);
            INSERT INTO customer_payment_allocations VALUES (1, 202, 'order', 102, 20);
        """)
        self.user = {
            "id": 1,
            "canAccessAdmin": True,
            "isSuperAdmin": False,
            "permissions": ["admin.route.finance.receivables"],
            "allStores": False,
            "storeIds": [1],
        }
        self.db_patcher = patch.object(report_module, "get_db", self.get_db)
        self.db_patcher.start()
        self.addCleanup(self.db_patcher.stop)
        app = Flask(__name__)
        app.config["TESTING"] = True

        @app.before_request
        def set_current_user():
            g.current_user = self.user

        app.register_blueprint(customer_receivables_report_bp)
        self.client = app.test_client()

    @contextmanager
    def get_db(self):
        with self.conn:
            yield self.conn

    def test_snapshot_replays_open_documents_by_business_date(self):
        response = self.client.get(
            "/api/customer-receivables/snapshot?periodStart=2025-02-01&asOf=2025-03-31&activeStoresOnly=1"
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        payload = response.get_json()
        self.assertEqual(payload["total"], 1)
        customer = payload["items"][0]
        self.assertEqual(customer["openingReceivable"], 100)
        self.assertEqual(customer["periodIncrease"], 100)
        self.assertEqual(customer["periodReduction"], 30)
        self.assertEqual(customer["closingReceivable"], 170)
        self.assertEqual(customer["aging"]["days31To60"], 100)
        self.assertEqual(customer["aging"]["days61To90"], 70)
        self.assertEqual(
            [(item["documentNo"], item["outstandingAmount"]) for item in customer["openDocuments"]],
            [("SO-OLD", 70), ("SO-NEW", 100)],
        )

    def test_snapshot_export_requires_action_permission(self):
        url = '/api/customer-receivables/snapshot?periodStart=2025-02-01&asOf=2025-03-31&export=1'
        self.assertEqual(self.client.get(url).status_code, 403)
        self.user['permissions'].append('admin.finance.receivable.export')
        result = self.client.get(url)
        self.assertEqual(result.status_code, 200, result.get_json())
        self.assertEqual(result.get_json()['total'], 1)

    def test_manual_payment_after_cutoff_does_not_change_earlier_snapshot(self):
        response = self.client.get(
            "/api/customer-receivables/snapshot?periodStart=2025-02-01&asOf=2025-03-31&activeStoresOnly=1"
        )
        customer = response.get_json()["items"][0]
        self.assertEqual(customer["closingReceivable"], 170)
        self.assertEqual(customer["openDocuments"][1]["outstandingAmount"], 100)

    def test_store_scope_and_date_validation(self):
        denied = self.client.get(
            "/api/customer-receivables/snapshot?storeId=2&asOf=2025-03-31"
        )
        self.assertEqual(denied.status_code, 403)
        invalid = self.client.get(
            "/api/customer-receivables/snapshot?periodStart=2025-04-01&asOf=2025-03-31&activeStoresOnly=1"
        )
        self.assertEqual(invalid.status_code, 400)


if __name__ == "__main__":
    unittest.main()
