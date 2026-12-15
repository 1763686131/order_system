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
from routes.supplier_finance import supplier_finance_bp
from utils.permission_catalog import (
    ADMIN_AUDIT_NOTIFICATION_PERMISSIONS,
    ADMIN_PURCHASE_ORDER_PERMISSIONS,
    ADMIN_ROUTE_BRANCH_PERMISSIONS,
)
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
        self.principal = {
            "id": 1, "displayName": "Test purchaser", "isSuperAdmin": True, "canAccessAdmin": True,
        }

        @app.before_request
        def set_current_user():
            g.current_user = self.principal

        app.register_blueprint(stock_inbounds_bp)
        app.register_blueprint(purchase_orders_bp)
        app.register_blueprint(purchase_returns_bp)
        app.register_blueprint(supplier_finance_bp)
        self.client = app.test_client()

    def set_role(self, *permissions):
        self.principal.update(
            isSuperAdmin=False, permissions=permissions, storeIds=[1], warehouseIds=[1],
        )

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
                "orderedQty": 1000,
                "actualPurchaseQty": 1000,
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
        initial_remaining = self.client.get(f"/api/purchase-orders/{order_id}/available-inbound").get_json()
        self.assertEqual(initial_remaining["items"][0]["remainingQty"], 1000)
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

        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"], ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"])
        self.assertEqual(self.client.get(f"/api/purchase-orders/{order_id}/available-inbound").status_code, 403)
        create_batch("First receipt", 500, "B-1", "purchase-inbound-first", expected_status=403)
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
        first = create_batch("First receipt", 500, "B-1", "purchase-inbound-first")
        first_inbound_id = first.get_json()["id"]
        self.assertEqual(first.get_json()["stockIn"]["status"], "reviewed")
        replay = create_batch(
            "First receipt", 500, "B-1", "purchase-inbound-first", expected_status=200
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
        self.assertEqual(received, 500)
        self.assertEqual(movement_count, 1)
        self.assertEqual(payable_count, 1)

        second_receipt = self.client.get(f"/api/purchase-orders/{order_id}/available-inbound").get_json()
        self.assertEqual(second_receipt["status"], "partial")
        self.assertEqual(second_receipt["items"][0]["remainingQty"], 500)
        self.assertEqual(second_receipt["inboundDocumentNo"], first.get_json()["stockIn"]["documentNo"])
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"],
                      ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["stock_inbound"])
        duplicate_audit = self.client.post(
            f"/api/stock-inbounds/{first_inbound_id}/audit", json={}
        )
        self.assertEqual(duplicate_audit.status_code, 409, duplicate_audit.get_json())

        second = create_batch("Second receipt", 500, "B-2", "purchase-inbound-second")
        self.assertEqual(second.get_json()["stockIn"]["status"], "reviewed")
        self.assertEqual(self.client.get(f"/api/purchase-orders/{order_id}/available-inbound").status_code, 409)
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
        self.assertEqual(received, 1000)
        self.assertEqual(stock, 1000)
        self.assertEqual(movement_count, 2)
        self.assertEqual(payable_count, 2)

        self.principal["isSuperAdmin"] = True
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
        self.assertEqual(stock_after_return, 998)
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
        self.assertEqual(restored_stock, 1000)
        self.assertEqual(
            reversal_movements,
            [
                ("purchase_return", "out", "purchase-return", 2),
                ("purchase_return", "in", "purchase-return-reversal", 2),
            ],
        )

    def create_independent_inbound(self, **overrides):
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
                "expectedQty": 1000,
                "receivedQty": 5,
                "unitPrice": 4,
                "batchNo": "B-1",
                "unit": "kg",
            }],
            **overrides,
        })
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["stockIn"]

    def test_independent_inbound_posts_only_after_procurement_audit_and_becomes_order(self):
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"],
                      ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["stock_inbound"])
        inbound = self.create_independent_inbound()
        self.assertEqual(inbound["status"], "draft")
        self.assertEqual(inbound["financialStatus"], "pending_supplier")
        item = inbound["items"][0]
        self.assertIsNone(item["expectedQty"])
        inbound_id = inbound["id"]
        audit_url = f"/api/purchase-orders/inbound/{inbound_id}/audit"
        self.assertEqual(self.client.post(audit_url, json={}).status_code, 403)
        self.assertEqual(self.client.post(f"/api/stock-inbounds/{inbound_id}/audit", json={}).status_code, 409)
        self.assertEqual(self.client.put(f"/api/stock-inbounds/{inbound_id}", json={
            "version": inbound["version"], "settlementType": "none",
        }).status_code, 400)

        with db_module.get_db() as conn:
            stock_before_procurement = conn.execute(
                "SELECT COALESCE(SUM(quantity), 0) FROM stock_balances WHERE product_type = 'raw-material'"
            ).fetchone()[0]
            payable_before_procurement = conn.execute(
                "SELECT COUNT(*) FROM supplier_account_transactions WHERE source_type = 'stock_inbound'"
            ).fetchone()[0]
        self.assertEqual(stock_before_procurement, 0)
        self.assertEqual(payable_before_procurement, 0)

        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"], ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"])
        listed = self.client.get("/api/purchase-orders?status=pending").get_json()
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["inboundId"], inbound_id)
        self.assertEqual(listed[0]["status"], "pending")
        self.assertEqual(listed[0]["receivedQuantity"], 0)
        self.assertFalse(listed[0]["hasInbound"])
        self.assertEqual(listed[0]["items"][0]["warehouseReceivedQty"], 5)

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
        self.assertEqual(self.client.post(audit_url, json={
            **payload, "items": [{**payload["items"][0], "receivedQty": 6}],
        }).status_code, 400)
        audited = self.client.post(
            audit_url,
            headers={"Idempotency-Key": "independent-procurement-audit"},
            json=payload,
        )
        self.assertEqual(audited.status_code, 200, audited.get_json())
        order = audited.get_json()["purchaseOrder"]
        self.assertIsNotNone(order["auditedAt"])
        self.assertEqual(order["status"], "completed")
        self.assertEqual(order["sourceType"], "purchase-order")
        self.assertEqual(order["confirmedPayable"], 20)
        self.assertEqual(order["originInboundNo"], inbound["documentNo"])
        self.assertEqual(order["receivedQuantity"], 5)
        self.assertEqual(order["items"][0]["remainingQty"], 0)
        self.assertEqual(self.client.get("/api/purchase-orders").get_json()[0]["orderId"], order["orderId"])
        self.assertEqual(self.client.get(f"/api/purchase-orders/inbound/{inbound_id}").get_json()["orderId"], order["orderId"])
        linked = self.client.get(f"/api/stock-inbounds/{inbound_id}").get_json()
        self.assertEqual(linked["purchaseOrderId"], order["orderId"])
        self.assertEqual(linked["documentSource"], "purchase-order")
        self.assertEqual(linked["status"], "reviewed")
        self.assertEqual(linked["items"][0]["purchaseOrderItemId"], order["items"][0]["orderItemId"])

        replay = self.client.post(
            audit_url,
            headers={"Idempotency-Key": "independent-procurement-audit"},
            json=payload,
        )
        self.assertEqual(replay.status_code, 200, replay.get_json())
        self.assertEqual(replay.get_json()["purchaseOrder"]["orderId"], order["orderId"])
        self.assertEqual(self.client.post(audit_url, json=payload).status_code, 409)
        with db_module.get_db() as conn:
            stock_after_procurement = conn.execute(
                "SELECT SUM(quantity) FROM stock_balances WHERE product_type = 'raw-material'"
            ).fetchone()[0]
            payable_links = [tuple(row) for row in conn.execute(
                "SELECT purchase_order_id, purchase_order_item_id FROM supplier_account_transactions "
                "WHERE source_type = 'stock_inbound'"
            )]
        self.assertEqual(stock_after_procurement, 5)
        self.assertEqual(payable_links, [(order["orderId"], order["items"][0]["orderItemId"])])

    def test_legacy_posted_independent_receipt_can_convert_without_posting_again(self):
        inbound = self.create_independent_inbound()
        with db_module.get_db() as conn:
            receipt = conn.execute("SELECT * FROM stock_inbounds WHERE id = ?", (inbound["id"],)).fetchone()
            items = [dict(row) for row in conn.execute(
                "SELECT * FROM stock_inbound_items WHERE inbound_id = ?", (inbound["id"],),
            )]
            _post_items(conn, receipt, items)
            conn.execute("UPDATE stock_inbounds SET status = 'posted', posted_at = '2026-12-14' WHERE id = ?",
                         (inbound["id"],))
        self.assertEqual(self.client.get("/api/purchase-orders?status=pending").get_json()[0]["status"], "pending")
        result = self.client.post(f"/api/purchase-orders/inbound/{inbound['id']}/audit", json={
            "version": inbound["version"], "settlementType": "none",
            "items": [{"inboundItemId": inbound["items"][0]["id"]}],
        })
        self.assertEqual(result.status_code, 200, result.get_json())
        self.assertEqual(result.get_json()["purchaseOrder"]["estimatedAmount"], 0)
        self.assertEqual(result.get_json()["purchaseOrder"]["payableCount"], 0)
        with db_module.get_db() as conn:
            self.assertEqual(conn.execute("SELECT SUM(quantity) FROM stock_balances").fetchone()[0], 5)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT posted_at FROM stock_inbounds WHERE id = ?",
                                          (inbound["id"],)).fetchone()[0], "2026-12-14")

    def test_warehouse_application_appears_in_order_queue_and_waits_for_receipt_after_audit(self):
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
        created = self.client.post("/api/purchase-inbound-applications", json={
            "orderDate": "2026-12-14", "storeId": 1, "status": "pending",
            "items": [{"productId": 9, "productType": "raw-material", "orderedQty": 1000, "warehouseId": 1}],
        })
        self.assertEqual(created.status_code, 201, created.get_json())
        application = created.get_json()["purchaseOrder"]
        order_id = application["orderId"]
        item_id = application["items"][0]["orderItemId"]
        self.assertEqual(self.client.get(f"/api/purchase-orders/{order_id}/available-inbound").status_code, 409)

        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"], ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"])
        orders = self.client.get("/api/purchase-orders").get_json()
        self.assertEqual([(order["orderId"], order["sourceType"], order["status"]) for order in orders],
                         [(order_id, "inbound-application", "pending")])
        audited = self.client.post(f"/api/purchase-orders/{order_id}/audit", json={
            "version": application["version"],
            "items": [{
                "orderItemId": item_id, "productId": 9, "productType": "raw-material",
                "warehouseId": 1, "orderedQty": 1000, "actualPurchaseQty": 1000,
                "supplierId": 1, "unitPrice": 4,
            }],
        })
        self.assertEqual(audited.status_code, 200, audited.get_json())
        self.assertEqual(audited.get_json()["purchaseOrder"]["status"], "approved")
        self.assertEqual(audited.get_json()["purchaseOrder"]["receivedQuantity"], 0)
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
        available = self.client.get(f"/api/purchase-orders/{order_id}/available-inbound").get_json()
        self.assertEqual(available["items"][0]["remainingQty"], 1000)

    def test_independent_procurement_audit_rolls_back_if_payment_fails(self):
        inbound = self.create_independent_inbound(postOnSave=False)
        with db_module.get_db() as conn:
            account_id = conn.execute(
                """INSERT INTO bank_accounts (store_id, account_name, account_number, bank_name, balance)
                   VALUES (1, 'Test account', '123', 'Test bank', 2)""",
            ).lastrowid
        url = f"/api/purchase-orders/inbound/{inbound['id']}/audit"
        payload = {
            "version": inbound["version"], "currentPayment": 5, "paymentMethod": "bank_transfer",
            "paymentAccountId": account_id, "paymentAmount": 15, "otherFees": 1,
            "items": [{"inboundItemId": inbound["items"][0]["id"], "supplierId": 1, "unitPrice": 4, "taxRate": 0}],
        }
        headers = {"Idempotency-Key": "procurement-audit-rollback"}
        failed = self.client.post(url, json=payload, headers=headers)
        self.assertEqual(failed.status_code, 409, failed.get_json())
        with db_module.get_db() as conn:
            for table in ("purchase_orders", "stock_movements", "stock_balances", "supplier_account_transactions",
                          "bank_account_transactions", "supplier_finance_operations"):
                self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0, table)
            untouched = conn.execute("SELECT status, purchase_order_id, version FROM stock_inbounds").fetchone()
            self.assertEqual(tuple(untouched), ("draft", None, inbound["version"]))
            conn.execute("UPDATE bank_accounts SET balance = 10 WHERE id = ?", (account_id,))
        success = self.client.post(url, json=payload, headers=headers)
        self.assertEqual(success.status_code, 200, success.get_json())
        order = success.get_json()["purchaseOrder"]
        self.assertEqual(order["confirmedPayable"], 16)
        self.assertEqual(order["allocatedAmount"], 5)
        self.assertEqual(order["unpaidAmount"], 11)
        with db_module.get_db() as conn:
            payment = conn.execute(
                "SELECT source_type, source_id, delta_cents FROM bank_account_transactions",
            ).fetchone()
            self.assertEqual(tuple(payment), ("purchase_order_payment", order["orderId"], -500))


if __name__ == "__main__":
    unittest.main()
