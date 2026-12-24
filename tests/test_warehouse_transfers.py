import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.warehouse_transfers import _create_transfer, _ensure_schema
from routes.stock_inbounds import stock_inbounds_bp
from utils import db
from utils.base_schema import initialize_base_schema


class WarehouseTransferTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "warehouse-transfer.db"
        schema_flags = {
            key: False
            for key, value in vars(db).items()
            if key.endswith("_schema_ready") and isinstance(value, bool)
        }
        self.enterContext(patch.multiple(db, DB_PATH=str(self.path), **schema_flags))
        initialize_base_schema(self.path)
        with db.get_db() as conn:
            conn.executemany(
                "INSERT INTO stores (id, name, status) VALUES (?, ?, 'active')",
                [(1, "门店一"), (2, "门店二")],
            )
            conn.executemany(
                "INSERT INTO warehouses (id, name, store_id, status) VALUES (?, ?, ?, 'active')",
                [(1, "一号仓", 1), (2, "二号仓", 1), (3, "异店仓", 2)],
            )
            conn.execute("INSERT INTO products (id, code, name) VALUES (1, 'P-1', '商品甲')")
            conn.execute("INSERT INTO products (id, code, name) VALUES (2, 'P-2', '商品乙')")
            conn.execute(
                """INSERT INTO stock_balances (
                       product_type, product_id, variant_id, warehouse_id, store_id,
                       bin_code, batch_no, quantity
                   ) VALUES ('finished-product', 1, 0, 1, 1, 'A-01', 'B-1', 10)"""
            )
            conn.execute(
                """INSERT INTO stock_movements (
                       movement_type, receipt_type, source_type, source_document_id,
                       source_document_no, product_type, product_id, variant_id,
                       warehouse_id, store_id, bin_code, batch_no, quantity,
                       unit_price, total_amount
                   ) VALUES ('in', 'finished-product', 'stock_inbound', 7, 'RK-7',
                       'finished-product', 1, 0, 1, 1, 'A-01', 'B-1', 10, 5, 50)"""
            )
            conn.execute(
                """INSERT INTO stock_balances (
                       product_type, product_id, variant_id, warehouse_id, store_id,
                       bin_code, batch_no, quantity
                   ) VALUES ('finished-product', 1, 0, 2, 1, 'A-01', 'B-1', 2)"""
            )

        self.user = {
            "id": 9,
            "displayName": "库管",
            "isSuperAdmin": False,
            "allStores": False,
            "allWarehouses": False,
            "storeIds": [1],
            "warehouseIds": [1, 2],
        }

    def _payload(self, **overrides):
        return {
            "storeId": 1,
            "sourceWarehouseId": 1,
            "destinationWarehouseId": 2,
            "documentDate": "2026-12-24",
            "requestKey": "test-request-1",
            "items": [{"balanceId": 1, "quantity": 4}],
            **overrides,
        }

    def test_posts_two_traceable_movements_and_preserves_total_quantity(self):
        with db.get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            transfer, created = _create_transfer(conn, self.user, self._payload())
            self.assertTrue(created)
            self.assertEqual(transfer["status"], "posted")
            self.assertEqual(transfer["items"][0]["productName"], "商品甲")
            self.assertEqual(transfer["items"][0]["unitPrice"], 5)

            balances = conn.execute(
                "SELECT warehouse_id, quantity FROM stock_balances WHERE product_type='finished-product' AND product_id=1 ORDER BY warehouse_id"
            ).fetchall()
            self.assertEqual([(row["warehouse_id"], row["quantity"]) for row in balances], [(1, 6), (2, 6)])
            self.assertEqual(sum(row["quantity"] for row in balances), 12)
            movements = conn.execute(
                """SELECT movement_type, warehouse_id, source_type, source_document_id,
                          source_document_no, quantity, unit_price, total_amount
                   FROM stock_movements WHERE source_type='warehouse_transfer' ORDER BY movement_type"""
            ).fetchall()
            self.assertEqual(len(movements), 2)
            by_type = {row["movement_type"]: row for row in movements}
            self.assertEqual(by_type["out"]["warehouse_id"], 1)
            self.assertEqual(by_type["in"]["warehouse_id"], 2)
            self.assertEqual(by_type["in"]["source_document_no"], transfer["documentNo"])
            self.assertEqual(by_type["in"]["total_amount"], 20)

            retry, created = _create_transfer(conn, self.user, self._payload())
            self.assertFalse(created)
            self.assertEqual(retry["id"], transfer["id"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements WHERE source_type='warehouse_transfer'").fetchone()[0], 2)

    def test_rejects_other_store_scope_and_insufficient_stock_without_writes(self):
        with db.get_db() as conn:
            _ensure_schema(conn)
            with self.assertRaisesRegex(ValueError, "同一门店"):
                _create_transfer(conn, self.user, self._payload(destinationWarehouseId=3))
            with self.assertRaisesRegex(ValueError, "超过"):
                _create_transfer(conn, self.user, self._payload(items=[{"balanceId": 1, "quantity": 11}]))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM warehouse_transfers").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements WHERE source_type='warehouse_transfer'").fetchone()[0], 0)

    def test_reservation_check_aggregates_lots_in_one_warehouse(self):
        with db.get_db() as conn:
            conn.execute(
                "INSERT INTO orders (id, title, status, store_id, warehouse_id, order_number) "
                "VALUES (1, '测试销售单', 'pending', 1, 1, 'SO-1')"
            )
            conn.execute(
                """INSERT INTO stock_balances (
                       product_type, product_id, variant_id, warehouse_id, store_id,
                       bin_code, batch_no, quantity
                   ) VALUES ('finished-product', 1, 0, 1, 1, 'A-02', 'B-2', 10)"""
            )
            conn.execute(
                """INSERT INTO sales_order_stock (order_id, shipment_cycle, shipped)
                   VALUES (1, 0, 0)"""
            )
            conn.execute(
                """INSERT INTO sales_stock_reservations (
                       order_id, product_id, variant_id, store_id, warehouse_id, quantity
                   ) VALUES (1, 1, 0, 1, 1, 15)"""
            )
            transfer, created = _create_transfer(
                conn, self.user, self._payload(items=[{"balanceId": 1, "quantity": 1}])
            )
            self.assertTrue(created)
            self.assertEqual(transfer["status"], "posted")
            with self.assertRaisesRegex(ValueError, "销售预占"):
                _create_transfer(conn, self.user, self._payload(
                    requestKey="second-request", items=[{"balanceId": 1, "quantity": 5}]
                ))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM warehouse_transfers").fetchone()[0], 1)

    def test_transfer_document_date_is_used_in_stock_movement_history(self):
        with db.get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            transfer, _ = _create_transfer(conn, self.user, self._payload(documentDate="2026-12-02"))

        app = Flask(__name__)
        app.testing = True

        @app.before_request
        def set_user():
            g.current_user = {
                "id": 1, "isSuperAdmin": True, "canAccessAdmin": True,
                "allStores": True, "allWarehouses": True,
            }

        app.register_blueprint(stock_inbounds_bp)
        response = app.test_client().get(
            "/api/stock-movements?type=finished-product&productId=1&warehouseId=2&storeId=1&page=1&pageSize=20"
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        item = next(row for row in response.get_json()["records"] if row["sourceType"] == "warehouse_transfer")
        self.assertEqual(item["documentNo"], transfer["documentNo"])
        self.assertEqual(item["documentDate"][:10], "2026-12-02")


if __name__ == "__main__":
    unittest.main()
