from datetime import datetime, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from flask import Flask, g, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from routes.dashboard import dashboard_bp
from utils import db
from utils.base_schema import initialize_base_schema
from utils.permission_catalog import ADMIN_ROUTE_BRANCH_PERMISSIONS, ADMIN_ROUTE_PERMISSIONS


class PurchaseDashboardTodoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'purchase-dashboard.db'
        flags = {key: False for key, value in vars(db).items()
                 if key.endswith('_schema_ready') and isinstance(value, bool)}
        self.enterContext(patch.multiple(db, DB_PATH=str(self.path), **flags))
        initialize_base_schema(self.path)

        self.app = Flask(__name__)
        self.app.testing = True

        @self.app.before_request
        def set_user():
            scope = request.headers.get('Test-Scope', 'all')
            permissions = [ADMIN_ROUTE_PERMISSIONS['dashboard']]
            if scope != 'inbound-only':
                permissions.append(ADMIN_ROUTE_BRANCH_PERMISSIONS['purchase']['orders'])
            if scope != 'orders-only':
                permissions.append(ADMIN_ROUTE_BRANCH_PERMISSIONS['purchase']['inbound'])
            if scope == 'store-1':
                g.current_user = {
                    'id': 10, 'displayName': '门店一采购', 'canAccessAdmin': True,
                    'isSuperAdmin': False, 'allStores': False, 'allWarehouses': False,
                    'storeIds': [1], 'warehouseIds': [1], 'permissions': permissions,
                }
            elif scope == 'no-warehouses':
                g.current_user = {
                    'id': 11, 'displayName': '无仓权限采购', 'canAccessAdmin': True,
                    'isSuperAdmin': False, 'allStores': False, 'allWarehouses': False,
                    'storeIds': [1], 'warehouseIds': [], 'permissions': permissions,
                }
            else:
                g.current_user = {
                    'id': 1, 'displayName': '测试管理员', 'canAccessAdmin': True,
                    'isSuperAdmin': False, 'allStores': True, 'allWarehouses': True,
                    'storeIds': [], 'warehouseIds': [], 'permissions': permissions,
                }

        self.app.register_blueprint(dashboard_bp)
        self.client = self.app.test_client()

        with db.get_db() as conn:
            conn.executemany('INSERT INTO stores (id, name) VALUES (?, ?)', [(1, '门店一'), (2, '门店二')])
            conn.executemany('INSERT INTO warehouses (id, name, store_id) VALUES (?, ?, ?)', [
                (1, '一号仓', 1), (2, '二号仓', 2),
            ])
            self._order(conn, 'PO-OVERDUE', 1, 'partial',
                        (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d'), 10, 4)
            self._order(conn, 'PO-OTHER-STORE', 2, 'approved', '2000-01-01', 5, 0)
            self._order(conn, 'PO-CLOSED', 1, 'partial', '2000-01-01', 10, 2, '{"status":"closed"}')
            self._order(conn, 'PO-FULL', 1, 'partial', '2000-01-01', 5, 5)
            self._inbound(conn, 'IN-PENDING', 1, 'reviewed', 1, None, 'pending', None, None)
            self._inbound(conn, 'IN-OTHER-STORE', 2, 'posted', 2, None, 'pending', None, None)
            self._inbound(conn, 'IN-DRAFT', 1, 'draft', 1, None, 'pending', None, None)

    @staticmethod
    def _order(conn, number, store_id, status, expected_date, quantity, received, short_closure=None):
        cursor = conn.execute(
            '''INSERT INTO purchase_orders (
                   order_no, order_date, expected_date, store_id, status, short_closure
               ) VALUES (?, '2000-01-01', ?, ?, ?, ?)''',
            (number, expected_date, store_id, status, short_closure),
        )
        conn.execute(
            '''INSERT INTO purchase_order_items (
                   order_id, line_no, product_type, warehouse_id, ordered_qty,
                   actual_purchase_qty, received_qty
               ) VALUES (?, 1, 'raw-material', ?, ?, ?, ?)''',
            (cursor.lastrowid, 1 if store_id == 1 else 2, quantity, quantity, received),
        )

    @staticmethod
    def _inbound(conn, number, store_id, status, warehouse_id, procurement_audited_at,
                 assignment_status, supplier_id, unit_price):
        cursor = conn.execute(
            '''INSERT INTO stock_inbounds (
                   document_no, document_date, receipt_type, store_id, warehouse_id,
                   document_source, settlement_type, procurement_audited_at, status
               ) VALUES (?, '2000-01-01', 'raw-material', ?, ?, 'other', 'pending_supplier', ?, ?)''',
            (number, store_id, warehouse_id, procurement_audited_at, status),
        )
        conn.execute(
            '''INSERT INTO stock_inbound_items (
                   inbound_id, line_no, product_type, warehouse_id, received_qty,
                   supplier_assignment_status, supplier_id, unit_price
               ) VALUES (?, 1, 'raw-material', ?, 2, ?, ?, ?)''',
            (cursor.lastrowid, warehouse_id, assignment_status, supplier_id, unit_price),
        )

    def test_only_actionable_rows_are_counted_in_visible_store(self):
        response = self.client.get('/api/admin/dashboard/purchase-todos', headers={'Test-Scope': 'store-1'})

        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['overdueReceipts'], 1)
        self.assertEqual(response.get_json()['pendingSupplier'], 1)

    def test_counts_follow_purchase_permissions(self):
        response = self.client.get('/api/admin/dashboard/purchase-todos', headers={'Test-Scope': 'inbound-only'})

        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertIsNone(response.get_json()['overdueReceipts'])
        self.assertEqual(response.get_json()['pendingSupplier'], 2)

    def test_warehouse_scope_excludes_inaccessible_details(self):
        response = self.client.get('/api/admin/dashboard/purchase-todos', headers={'Test-Scope': 'no-warehouses'})

        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['overdueReceipts'], 0)
        self.assertEqual(response.get_json()['pendingSupplier'], 0)


if __name__ == '__main__':
    unittest.main()
