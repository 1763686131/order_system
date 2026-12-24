import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, g, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.inventory_stocktakes import inventory_stocktakes_bp
from utils import db
from utils.base_schema import initialize_base_schema
from utils.permission_catalog import ADMIN_AUDIT_NOTIFICATION_PERMISSIONS, ADMIN_ROUTE_BRANCH_PERMISSIONS


class InventoryStocktakeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "stocktake.db"
        flags = {
            key: False
            for key, value in vars(db).items()
            if key.endswith("_schema_ready") and isinstance(value, bool)
        }
        self.enterContext(patch.multiple(db, DB_PATH=str(self.path), **flags))
        initialize_base_schema(self.path)
        with db.get_db() as conn:
            conn.executemany(
                "INSERT INTO stores (id, name, status) VALUES (?, ?, 'active')",
                [(1, "门店一"), (2, "门店二")],
            )
            conn.executemany(
                "INSERT INTO warehouses (id, name, store_id, status) VALUES (?, ?, ?, 'active')",
                [(1, "一号仓", 1), (2, "二号仓", 1), (3, "三号仓", 2)],
            )
            conn.executemany(
                "INSERT INTO products (id, name, store_ids, warehouse_id) VALUES (?, ?, '[1]', 1)",
                [(1, "商品甲"), (2, "商品乙")],
            )

        self.app = Flask(__name__)
        self.app.testing = True

        @self.app.before_request
        def set_user():
            if request.headers.get("Test-Scope") == "warehouse-1":
                g.current_user = {
                    "id": 3,
                    "displayName": "仓库一",
                    "username": "warehouse1",
                    "canAccessAdmin": True,
                    "isSuperAdmin": False,
                    "storeIds": [1],
                    "warehouseIds": [1],
                    "permissions": [
                        ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"],
                        ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["stock_inbound"],
                    ],
                }
            else:
                g.current_user = {
                    "id": 1,
                    "displayName": "测试管理员",
                    "username": "admin",
                    "isSuperAdmin": True,
                    "canAccessAdmin": True,
                }

        self.app.register_blueprint(inventory_stocktakes_bp)
        self.client = self.app.test_client()

    def _seed_finished(self, quantity, *, product=1, variant=0, warehouse=1, store=1, bin_code="", batch_no=""):
        with db.get_db() as conn:
            conn.execute(
                """
                INSERT INTO stock_balances (
                    product_type, product_id, variant_id, warehouse_id, store_id,
                    bin_code, batch_no, quantity
                ) VALUES ('finished-product', ?, ?, ?, ?, ?, ?, ?)
                """,
                (product, variant, warehouse, store, bin_code, batch_no, quantity),
            )
            conn.execute(
                "INSERT INTO inventory (product_id, stock, min_stock, max_stock) VALUES (?, ?, 0, 0)",
                (product, quantity),
            )

    def _movement(self, movement_type, quantity, *, product=1, warehouse=1, store=1, bin_code="", batch_no=""):
        with db.get_db() as conn:
            conn.execute(
                """
                INSERT INTO stock_movements (
                    movement_type, receipt_type, source_type, source_document_id,
                    source_document_no, product_type, product_id, variant_id,
                    warehouse_id, store_id, bin_code, batch_no, quantity, created_at
                ) VALUES (?, 'finished-product', 'test', 900, 'TEST-900',
                    'finished-product', ?, 0, ?, ?, ?, ?, ?, '2026-12-24 10:00:00')
                """,
                (movement_type, product, warehouse, store, bin_code, batch_no, quantity),
            )
            sign = 1 if movement_type == "in" else -1
            conn.execute(
                "UPDATE stock_balances SET quantity = quantity + ? WHERE product_type='finished-product' AND product_id=? AND warehouse_id=? AND store_id=? AND bin_code=? AND batch_no=?",
                (sign * quantity, product, warehouse, store, bin_code, batch_no),
            )
            conn.execute(
                "UPDATE inventory SET stock = stock + ? WHERE product_id = ?", (sign * quantity, product)
            )

    def _create(self, **kwargs):
        response = self.client.post(
            "/api/inventory-stocktakes",
            json={"storeId": 1, "warehouseId": 1, **kwargs},
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["stocktake"]

    def _save_counts(self, stocktake, *items):
        response = self.client.put(
            f"/api/inventory-stocktakes/{stocktake['id']}/items",
            json={
                "version": stocktake["version"],
                "items": [
                    {"itemId": item["id"], "countedQuantity": value}
                    for item, value in items
                ],
            },
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["stocktake"]

    def _balance(self, product=1, warehouse=1):
        with db.get_db() as conn:
            return conn.execute(
                "SELECT quantity FROM stock_balances WHERE product_type='finished-product' AND product_id=? AND warehouse_id=? AND store_id=1",
                (product, warehouse),
            ).fetchone()[0]

    def test_draft_does_not_adjust_stock_and_audit_is_idempotent(self):
        self._seed_finished(100)
        stocktake = self._create()
        self.assertEqual(stocktake["items"][0]["snapshotQuantity"], 100)
        self.assertEqual(self._balance(), 100)

        saved = self._save_counts(stocktake, (stocktake["items"][0], 97))
        self.assertEqual(saved["items"][0]["difference"], -3)
        self.assertEqual(self._balance(), 100)

        response = self.client.post(
            f"/api/inventory-stocktakes/{stocktake['id']}/audit",
            json={"version": saved["version"]},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        audited = response.get_json()["stocktake"]
        self.assertEqual(audited["status"], "audited")
        self.assertEqual(audited["items"][0]["appliedDifference"], -3)
        self.assertEqual(self._balance(), 97)
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT stock FROM inventory WHERE product_id=1").fetchone()[0], 97)
            movements = conn.execute(
                "SELECT movement_type, quantity, source_type FROM stock_movements WHERE source_type='stocktake'"
            ).fetchall()
            self.assertEqual([(row["movement_type"], row["quantity"]) for row in movements], [("out", 3)])

        retry = self.client.post(
            f"/api/inventory-stocktakes/{stocktake['id']}/audit", json={"version": saved["version"]}
        )
        self.assertEqual(retry.status_code, 200, retry.get_json())
        self.assertEqual(self._balance(), 97)
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements WHERE source_type='stocktake'").fetchone()[0], 1)

    def test_count_rows_include_product_code_variant_name_and_unit(self):
        with db.get_db() as conn:
            conn.execute("INSERT INTO units (id, name) VALUES (7, '盒')")
            conn.execute(
                "UPDATE products SET code='SKU-001', unit_id=7, attribute_combinations=? WHERE id=1",
                ('[{"id": 12, "name": "红色 / 大号"}]',),
            )
        self._seed_finished(5, variant=12)

        stocktake = self._create()
        item = stocktake["items"][0]
        self.assertEqual(item["productCode"], "SKU-001")
        self.assertEqual(item["variantName"], "红色 / 大号")
        self.assertEqual(item["unit"], "盒")

    def test_movements_during_count_are_rebased_and_later_moves_are_preserved(self):
        self._seed_finished(100)
        stocktake = self._create()
        self._movement("out", 10)
        saved = self._save_counts(stocktake, (stocktake["items"][0], 90))
        self.assertEqual(saved["items"][0]["expectedAtCount"], 90)
        self.assertEqual(saved["items"][0]["difference"], 0)

        # This receipt happens after the physical count was recorded, so it must remain in stock.
        self._movement("in", 5)
        audited_response = self.client.post(
            f"/api/inventory-stocktakes/{stocktake['id']}/audit",
            json={"version": saved["version"]},
        )
        self.assertEqual(audited_response.status_code, 200, audited_response.get_json())
        self.assertEqual(self._balance(), 95)
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements WHERE source_type='stocktake'").fetchone()[0], 0)

    def test_audit_requires_counts_and_checks_warehouse_scope(self):
        self._seed_finished(100, warehouse=2)
        response = self.client.post(
            "/api/inventory-stocktakes", json={"storeId": 1, "warehouseId": 2},
            headers={"Test-Scope": "warehouse-1"},
        )
        self.assertEqual(response.status_code, 403)

        stocktake = self._create(warehouseId=2)
        response = self.client.post(
            f"/api/inventory-stocktakes/{stocktake['id']}/audit", json={"version": stocktake["version"]}
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self._balance(warehouse=2), 100)


if __name__ == "__main__":
    unittest.main()
