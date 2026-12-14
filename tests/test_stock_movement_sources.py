from pathlib import Path
import tempfile
import sqlite3
import sys
import unittest
from unittest.mock import patch

from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.returns import _post_return_inventory, _reverse_return_inventory
from routes.stock_inbounds import (
    _inbound_has_stock_movements,
    _post_items,
    _reverse_posted_items,
    stock_inbounds_bp,
)
from routes.purchase_orders import purchase_orders_bp
from routes.purchase_returns import purchase_returns_bp
from utils.base_schema import initialize_base_schema
import utils.db as db_module


class StockMovementSourceTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        self.conn.executescript("""
            CREATE TABLE stock_balances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_type TEXT NOT NULL, product_id INTEGER NOT NULL,
                warehouse_id INTEGER NOT NULL, store_id INTEGER NOT NULL,
                bin_code TEXT NOT NULL DEFAULT '', batch_no TEXT NOT NULL DEFAULT '',
                quantity REAL NOT NULL, updated_at TEXT,
                UNIQUE(product_type, product_id, warehouse_id, store_id, bin_code, batch_no)
            );
            CREATE TABLE stock_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                movement_type TEXT NOT NULL, receipt_type TEXT NOT NULL,
                source_type TEXT NOT NULL DEFAULT 'legacy',
                source_document_id INTEGER NOT NULL, source_document_no TEXT NOT NULL,
                source_item_id INTEGER, product_type TEXT NOT NULL,
                product_id INTEGER NOT NULL, warehouse_id INTEGER NOT NULL,
                store_id INTEGER NOT NULL, bin_code TEXT, batch_no TEXT,
                quantity REAL NOT NULL, unit_price REAL, tax_rate REAL,
                total_amount REAL, created_at TEXT
            );
        """)

    def test_inbound_id_does_not_confuse_same_id_sales_return(self):
        inbound = {
            "id": 7, "document_no": "IN-7", "receipt_type": "raw-material",
            "store_id": 1, "warehouse_id": 1,
        }
        _post_return_inventory(
            self.conn, 7, "RETURN-7", 1, 70,
            {
                "quantity": 3, "product_id": 9, "warehouse_id": 1,
                "product_type": "raw-material", "price": 4, "tax_rate": 0,
                "amount": 12,
            },
        )

        self.assertFalse(_inbound_has_stock_movements(self.conn, inbound))
        _post_items(
            self.conn, inbound,
            [{
                "id": 70, "received_qty": 10, "product_id": 9,
                "warehouse_id": 1, "bin_code": "", "batch_no": "B-1",
                "unit_price": 4, "tax_rate": 0, "total_amount": 40,
            }],
        )
        self.assertTrue(_inbound_has_stock_movements(self.conn, inbound))

        _reverse_posted_items(self.conn, inbound)

        balance = self.conn.execute(
            "SELECT quantity FROM stock_balances WHERE product_id = 9"
        ).fetchone()
        self.assertEqual(balance["quantity"], 3)
        movements = self.conn.execute(
            "SELECT source_type, source_document_no, quantity FROM stock_movements"
        ).fetchall()
        self.assertEqual(
            [tuple(movement) for movement in movements],
            [("sales_return", "RETURN-7", 3)],
        )

    def test_sales_return_reversal_preserves_same_id_inbound(self):
        inbound = {
            "id": 7, "document_no": "IN-7", "receipt_type": "raw-material",
            "store_id": 1, "warehouse_id": 1,
        }
        _post_return_inventory(
            self.conn, 7, "RETURN-7", 1, 70,
            {
                "quantity": 3, "product_id": 9, "warehouse_id": 1,
                "product_type": "raw-material", "price": 4, "tax_rate": 0,
                "amount": 12,
            },
        )
        _post_items(
            self.conn, inbound,
            [{
                "id": 71, "received_qty": 10, "product_id": 9,
                "warehouse_id": 1, "bin_code": "", "batch_no": "B-1",
                "unit_price": 4, "tax_rate": 0, "total_amount": 40,
            }],
        )

        _reverse_return_inventory(self.conn, 7, "RETURN-7")

        balances = [tuple(row) for row in self.conn.execute(
            "SELECT batch_no, quantity FROM stock_balances ORDER BY batch_no"
        )]
        movements = [tuple(row) for row in self.conn.execute(
            "SELECT source_type, source_document_no, quantity FROM stock_movements"
        )]
        self.assertEqual(balances, [("B-1", 10)])
        self.assertEqual(movements, [("stock_inbound", "IN-7", 10)])

    def test_old_stock_movement_schema_is_migrated_without_losing_rows(self):
        legacy = sqlite3.connect(":memory:")
        legacy.row_factory = sqlite3.Row
        self.addCleanup(legacy.close)
        legacy.executescript("""
            CREATE TABLE stock_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                movement_type TEXT NOT NULL, receipt_type TEXT NOT NULL,
                source_document_id INTEGER NOT NULL, source_document_no TEXT NOT NULL,
                source_item_id INTEGER, product_type TEXT NOT NULL,
                product_id INTEGER NOT NULL, warehouse_id INTEGER NOT NULL DEFAULT 0,
                store_id INTEGER NOT NULL DEFAULT 0, bin_code TEXT NOT NULL DEFAULT '',
                batch_no TEXT NOT NULL DEFAULT '', quantity REAL NOT NULL,
                unit_price REAL, tax_rate REAL, total_amount REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO stock_movements (
                movement_type, receipt_type, source_document_id, source_document_no,
                product_type, product_id, warehouse_id, store_id, quantity
            ) VALUES ('in', 'raw-material', 7, 'OLD-7', 'raw-material', 9, 1, 1, 5);
        """)

        with patch.object(db_module, "_stock_inbound_schema_ready", False):
            db_module._ensure_stock_inbound_schema(legacy)

        columns = {
            row["name"] for row in legacy.execute("PRAGMA table_info(stock_movements)")
        }
        movement = legacy.execute(
            "SELECT source_type, source_document_no, quantity FROM stock_movements"
        ).fetchone()
        self.assertIn("source_type", columns)
        self.assertEqual(tuple(movement), ("legacy", "OLD-7", 5))


class StockInboundApiFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory(prefix="stock-inbound-flow-")
        self.addCleanup(self.temp_directory.cleanup)
        database_path = Path(self.temp_directory.name) / "flow.db"
        path_patcher = patch.object(db_module, "DB_PATH", str(database_path))
        path_patcher.start()
        self.addCleanup(path_patcher.stop)

        for name, value in vars(db_module).copy().items():
            if name.endswith("_schema_ready") and isinstance(value, bool):
                flag_patcher = patch.object(db_module, name, False)
                flag_patcher.start()
                self.addCleanup(flag_patcher.stop)

        initialize_base_schema(database_path)
        with db_module.get_db():
            pass
        with db_module.get_db() as conn:
            conn.execute(
                "INSERT INTO stores (id, name, status) VALUES (1, 'Test store', 'active')"
            )
            conn.execute(
                "INSERT INTO warehouses (id, name, store_id, status) "
                "VALUES (1, 'Test warehouse', 1, 'active')"
            )
            conn.execute(
                "INSERT INTO raw_material_products (id, name, enabled) "
                "VALUES (9, 'Test material', 1)"
            )
            conn.execute(
                "INSERT INTO suppliers (id, supplier_code, supplier_name, store_id, status) "
                "VALUES (1, 'TEST-1', 'Test supplier', 1, 'active')"
            )

        route_db_patcher = patch("routes.stock_inbounds.get_db", db_module.get_db)
        route_db_patcher.start()
        self.addCleanup(route_db_patcher.stop)
        purchase_db_patcher = patch("routes.purchase_orders.get_db", db_module.get_db)
        purchase_db_patcher.start()
        self.addCleanup(purchase_db_patcher.stop)
        purchase_return_db_patcher = patch(
            "routes.purchase_returns.get_db", db_module.get_db
        )
        purchase_return_db_patcher.start()
        self.addCleanup(purchase_return_db_patcher.stop)

        app = Flask(__name__)
        app.config["TESTING"] = True

        @app.before_request
        def set_current_user():
            g.current_user = {
                "id": 1,
                "displayName": "Test purchaser",
                "isSuperAdmin": True,
                "canAccessAdmin": True,
            }

        app.register_blueprint(stock_inbounds_bp)
        app.register_blueprint(purchase_orders_bp)
        app.register_blueprint(purchase_returns_bp)
        self.client = app.test_client()

    def test_other_inbound_audit_and_reverse_preserve_same_id_return(self):
        payload = {
            "documentNo": "TEST-IN-001",
            "documentDate": "2026-12-14",
            "type": "raw-material",
            "documentSource": "other",
            "settlementType": "none",
            "storeId": 1,
            "warehouseId": 1,
            "status": "draft",
            "items": [{
                "productId": 9,
                "productName": "Test material",
                "productType": "raw-material",
                "warehouseId": 1,
                "receivedQty": 5,
                "unitPrice": 4,
                "batchNo": "B-1",
            }],
        }
        created = self.client.post("/api/stock-inbounds", json=payload)
        self.assertEqual(created.status_code, 201, created.get_json())
        inbound = created.get_json()["stockIn"]
        inbound_id = inbound["id"]

        # Different document tables may assign the same integer ID.
        with db_module.get_db() as conn:
            _post_return_inventory(
                conn, inbound_id, f"TEST-RETURN-{inbound_id}", 1, 90,
                {
                    "quantity": 3,
                    "product_id": 9,
                    "warehouse_id": 1,
                    "product_type": "raw-material",
                    "price": 4,
                    "tax_rate": 0,
                    "amount": 12,
                },
            )

        audited = self.client.post(f"/api/stock-inbounds/{inbound_id}/audit", json={})
        self.assertEqual(audited.status_code, 200, audited.get_json())
        self.assertEqual(audited.get_json()["stockIn"]["status"], "reviewed")
        with db_module.get_db() as conn:
            quantity = conn.execute(
                "SELECT SUM(quantity) AS quantity FROM stock_balances WHERE product_id = 9"
            ).fetchone()["quantity"]
            sources = [
                tuple(row) for row in conn.execute(
                    "SELECT source_type, quantity FROM stock_movements ORDER BY id"
                )
            ]
        self.assertEqual(quantity, 8, (audited.get_json(), sources))
        self.assertEqual(sources, [("sales_return", 3), ("stock_inbound", 5)])

        reversed_response = self.client.delete(
            f"/api/stock-inbounds/{inbound_id}/audit",
            json={"version": audited.get_json()["stockIn"]["version"]},
        )
        self.assertEqual(reversed_response.status_code, 200, reversed_response.get_json())
        self.assertEqual(reversed_response.get_json()["stockIn"]["status"], "draft")
        with db_module.get_db() as conn:
            quantity = conn.execute(
                "SELECT SUM(quantity) AS quantity FROM stock_balances WHERE product_id = 9"
            ).fetchone()["quantity"]
            sources = [
                tuple(row) for row in conn.execute(
                    "SELECT source_type, quantity FROM stock_movements ORDER BY id"
                )
            ]
        self.assertEqual(quantity, 3)
        self.assertEqual(sources, [("sales_return", 3)])

    def test_purchase_order_partial_and_final_inbounds_post_once(self):
        order_response = self.client.post("/api/purchase-orders", json={
            "orderDate": "2026-12-14",
            "expectedDate": "2026-12-20",
            "storeId": 1,
            "supplierId": 1,
            "status": "pending",
            "items": [{
                "productType": "raw-material",
                "productId": 9,
                "productName": "Test material",
                "warehouseId": 1,
                "orderedQty": 10,
                "actualPurchaseQty": 10,
                "supplierId": 1,
                "unitPrice": 4,
                "unit": "kg",
            }],
        })
        self.assertEqual(order_response.status_code, 201, order_response.get_json())
        order_id = order_response.get_json()["id"]

        audit_order = self.client.post(f"/api/purchase-orders/{order_id}/audit", json={})
        self.assertEqual(audit_order.status_code, 200, audit_order.get_json())
        self.assertEqual(audit_order.get_json()["purchaseOrder"]["status"], "approved")
        with db_module.get_db() as conn:
            purchase_item_id = conn.execute(
                "SELECT id FROM purchase_order_items WHERE order_id = ?", (order_id,)
            ).fetchone()["id"]

        def create_batch(document_no, quantity, batch_no, key, expected_status=201):
            response = self.client.post(
                "/api/stock-inbounds",
                headers={"Idempotency-Key": key},
                json={
                    "documentDate": "2026-12-14",
                    "type": "raw-material",
                    "purchaseOrderId": order_id,
                    "storeId": 1,
                    "warehouseId": 1,
                    "items": [{
                        "purchaseOrderItemId": purchase_item_id,
                        "productType": "raw-material",
                        "productId": 9,
                        "productName": "Test material",
                        "warehouseId": 1,
                        "expectedQty": quantity,
                        "receivedQty": quantity,
                        "batchNo": batch_no,
                        "unit": "kg",
                    }],
                    "remark": document_no,
                },
            )
            self.assertEqual(response.status_code, expected_status, response.get_json())
            return response

        first = create_batch("First receipt", 6, "B-1", "purchase-inbound-first")
        first_inbound_id = first.get_json()["id"]
        self.assertEqual(first.get_json()["stockIn"]["status"], "reviewed")
        replay = create_batch(
            "First receipt", 6, "B-1", "purchase-inbound-first", expected_status=200
        )
        self.assertEqual(replay.get_json()["id"], first_inbound_id)
        with db_module.get_db() as conn:
            order_state = conn.execute(
                "SELECT status FROM purchase_orders WHERE id = ?", (order_id,)
            ).fetchone()["status"]
            received = conn.execute(
                "SELECT received_qty FROM purchase_order_items WHERE id = ?",
                (purchase_item_id,),
            ).fetchone()["received_qty"]
            movement_count = conn.execute(
                "SELECT COUNT(*) FROM stock_movements WHERE source_type = 'stock_inbound'"
            ).fetchone()[0]
            payable_count = conn.execute(
                "SELECT COUNT(*) FROM supplier_account_transactions WHERE source_type = 'stock_inbound'"
            ).fetchone()[0]
        self.assertEqual(order_state, "partial")
        self.assertEqual(received, 6)
        self.assertEqual(movement_count, 1)
        self.assertEqual(payable_count, 1)

        duplicate_audit = self.client.post(
            f"/api/stock-inbounds/{first_inbound_id}/audit", json={}
        )
        self.assertEqual(duplicate_audit.status_code, 409, duplicate_audit.get_json())

        second = create_batch("Second receipt", 4, "B-2", "purchase-inbound-second")
        self.assertEqual(second.get_json()["stockIn"]["status"], "reviewed")
        with db_module.get_db() as conn:
            order_state = conn.execute(
                "SELECT status FROM purchase_orders WHERE id = ?", (order_id,)
            ).fetchone()["status"]
            received = conn.execute(
                "SELECT received_qty FROM purchase_order_items WHERE id = ?",
                (purchase_item_id,),
            ).fetchone()["received_qty"]
            stock = conn.execute(
                "SELECT SUM(quantity) AS quantity FROM stock_balances "
                "WHERE product_type = 'raw-material' AND product_id = 9"
            ).fetchone()["quantity"]
            movement_count = conn.execute(
                "SELECT COUNT(*) FROM stock_movements WHERE source_type = 'stock_inbound'"
            ).fetchone()[0]
            payable_count = conn.execute(
                "SELECT COUNT(*) FROM supplier_account_transactions WHERE source_type = 'stock_inbound'"
            ).fetchone()[0]
        self.assertEqual(order_state, "completed")
        self.assertEqual(received, 10)
        self.assertEqual(stock, 10)
        self.assertEqual(movement_count, 2)
        self.assertEqual(payable_count, 2)

        with db_module.get_db() as conn:
            first_inbound_item_id = conn.execute(
                "SELECT id FROM stock_inbound_items WHERE inbound_id = ?",
                (first_inbound_id,),
            ).fetchone()["id"]
        created_return = self.client.post("/api/purchase-returns", json={
            "supplierId": 1,
            "storeId": 1,
            "businessDate": "2026-12-14",
            "items": [{
                "inboundItemId": first_inbound_item_id,
                "quantity": 2,
                "returnAmount": 8,
            }],
        })
        self.assertEqual(created_return.status_code, 201, created_return.get_json())
        purchase_return = created_return.get_json()["purchaseReturn"]
        return_id = purchase_return["id"]

        audited_return = self.client.post(
            f"/api/purchase-returns/{return_id}/audit",
            json={"version": purchase_return["version"]},
        )
        self.assertEqual(audited_return.status_code, 200, audited_return.get_json())
        self.assertEqual(
            audited_return.get_json()["purchaseReturn"]["status"], "audited"
        )
        with db_module.get_db() as conn:
            stock_after_return = conn.execute(
                "SELECT SUM(quantity) FROM stock_balances WHERE product_id = 9"
            ).fetchone()[0]
            return_movements = [tuple(row) for row in conn.execute(
                "SELECT source_type, movement_type, receipt_type, quantity "
                "FROM stock_movements WHERE source_type = 'purchase_return' "
                "ORDER BY id"
            )]
            return_ledger_count = conn.execute(
                "SELECT COUNT(*) FROM supplier_account_transactions "
                "WHERE source_type = 'purchase_return' AND source_id = ?",
                (return_id,),
            ).fetchone()[0]
        self.assertEqual(stock_after_return, 8)
        self.assertEqual(
            return_movements,
            [("purchase_return", "out", "purchase-return", 2)],
        )
        self.assertEqual(return_ledger_count, 1)

        reversed_return = self.client.post(
            f"/api/purchase-returns/{return_id}/reverse-audit",
            json={"version": audited_return.get_json()["purchaseReturn"]["version"]},
        )
        self.assertEqual(reversed_return.status_code, 200, reversed_return.get_json())
        self.assertEqual(
            reversed_return.get_json()["purchaseReturn"]["status"], "reversed"
        )
        with db_module.get_db() as conn:
            restored_stock = conn.execute(
                "SELECT SUM(quantity) FROM stock_balances WHERE product_id = 9"
            ).fetchone()[0]
            reversal_movements = [tuple(row) for row in conn.execute(
                "SELECT source_type, movement_type, receipt_type, quantity "
                "FROM stock_movements "
                "WHERE source_type = 'purchase_return' ORDER BY id"
            )]
        self.assertEqual(restored_stock, 10)
        self.assertEqual(
            reversal_movements,
            [
                ("purchase_return", "out", "purchase-return", 2),
                ("purchase_return", "in", "purchase-return-reversal", 2),
            ],
        )

    def test_independent_inbound_posts_stock_then_procurement_audit_posts_payable(self):
        response = self.client.post("/api/stock-inbounds", json={
            "documentNo": "TEST-INDEPENDENT-001",
            "documentDate": "2026-12-14",
            "type": "raw-material",
            "documentSource": "other",
            "settlementType": "pending_supplier",
            "postOnSave": True,
            "storeId": 1,
            "warehouseId": 1,
            "items": [{
                "productId": 9,
                "productName": "Test material",
                "productType": "raw-material",
                "warehouseId": 1,
                "receivedQty": 5,
                "unitPrice": 4,
                "batchNo": "B-1",
                "unit": "kg",
            }],
        })
        self.assertEqual(response.status_code, 201, response.get_json())
        inbound = response.get_json()["stockIn"]
        self.assertEqual(inbound["status"], "reviewed")
        self.assertEqual(inbound["financialStatus"], "pending_supplier")
        item = inbound["items"][0]

        with db_module.get_db() as conn:
            stock_before_procurement = conn.execute(
                "SELECT SUM(quantity) FROM stock_balances WHERE product_type = 'raw-material'"
            ).fetchone()[0]
            payable_before_procurement = conn.execute(
                "SELECT COUNT(*) FROM supplier_account_transactions WHERE source_type = 'stock_inbound'"
            ).fetchone()[0]
        self.assertEqual(stock_before_procurement, 5)
        self.assertEqual(payable_before_procurement, 0)

        payload = {
            "version": inbound["version"],
            "settlementType": "pending_supplier",
            "items": [{
                "inboundItemId": item["id"],
                "supplierId": 1,
                "unitPrice": 4,
                "taxRate": 0,
            }],
        }
        audited = self.client.post(
            f"/api/purchase-orders/inbound/{inbound['id']}/audit",
            headers={"Idempotency-Key": "independent-procurement-audit"},
            json=payload,
        )
        self.assertEqual(audited.status_code, 200, audited.get_json())
        self.assertIsNotNone(audited.get_json()["purchaseOrder"]["procurementAuditedAt"])
        self.assertEqual(audited.get_json()["purchaseOrder"]["confirmedPayable"], 20)

        replay = self.client.post(
            f"/api/purchase-orders/inbound/{inbound['id']}/audit",
            headers={"Idempotency-Key": "independent-procurement-audit"},
            json=payload,
        )
        self.assertEqual(replay.status_code, 200, replay.get_json())
        with db_module.get_db() as conn:
            stock_after_procurement = conn.execute(
                "SELECT SUM(quantity) FROM stock_balances WHERE product_type = 'raw-material'"
            ).fetchone()[0]
            payable_count = conn.execute(
                "SELECT COUNT(*) FROM supplier_account_transactions "
                "WHERE source_type = 'stock_inbound'"
            ).fetchone()[0]
        self.assertEqual(stock_after_procurement, 5)
        self.assertEqual(payable_count, 1)


if __name__ == "__main__":
    unittest.main()
