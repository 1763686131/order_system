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
from routes.purchase_invoices import purchase_invoices_bp
from routes.purchase_returns import purchase_returns_bp
from routes.supplier_finance import supplier_finance_bp
from utils.permission_catalog import (
    ADMIN_AUDIT_NOTIFICATION_PERMISSIONS,
    ADMIN_PURCHASE_ORDER_PERMISSIONS,
    ADMIN_ROUTE_BRANCH_PERMISSIONS,
)
from utils.base_schema import initialize_base_schema
from utils.purchase_invoice_orders import order_source_options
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
                variant_id INTEGER NOT NULL DEFAULT 0,
                warehouse_id INTEGER NOT NULL, store_id INTEGER NOT NULL,
                bin_code TEXT NOT NULL DEFAULT '', batch_no TEXT NOT NULL DEFAULT '',
                quantity REAL NOT NULL, updated_at TEXT,
                UNIQUE(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
            );
            CREATE TABLE stock_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                movement_type TEXT NOT NULL, receipt_type TEXT NOT NULL,
                source_type TEXT NOT NULL DEFAULT 'legacy',
                source_document_id INTEGER NOT NULL, source_document_no TEXT NOT NULL,
                source_item_id INTEGER, product_type TEXT NOT NULL,
                product_id INTEGER NOT NULL, warehouse_id INTEGER NOT NULL,
                variant_id INTEGER NOT NULL DEFAULT 0,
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
        invoice_db_patcher = patch("routes.purchase_invoices.get_db", db_module.get_db)
        invoice_db_patcher.start()
        self.addCleanup(invoice_db_patcher.stop)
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
        app.register_blueprint(purchase_invoices_bp)
        app.register_blueprint(purchase_returns_bp)
        app.register_blueprint(supplier_finance_bp)
        self.client = app.test_client()

    def set_role(self, *permissions):
        permissions = list(permissions)
        if ADMIN_ROUTE_BRANCH_PERMISSIONS['purchase']['inbound'] in permissions:
            permissions.extend([
                'admin.inventory.stock_inbound.create', 'admin.inventory.stock_inbound.edit',
                'admin.inventory.stock_inbound.delete', 'admin.purchase.order.create',
                'admin.purchase.order.edit', 'admin.purchase.order.delete',
            ])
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


    def purchase_order_for_flow(self, **overrides):
        data = {
            "orderDate": "2026-12-15", "storeId": 1, "supplierId": 1, "status": "pending",
            "items": [{
                "productType": "raw-material", "productId": 9, "productName": "Test material",
                "warehouseId": 1, "unit": "kg", "orderedQty": 1000,
                "actualPurchaseQty": 1000, "supplierId": 1, "unitPrice": 4,
            }],
            **overrides,
        }
        response = self.client.post("/api/purchase-orders", json=data)
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["purchaseOrder"]

    def purchase_batch(self, order, quantity, **overrides):
        return {
            "documentDate": "2026-12-15", "type": "raw-material", "purchaseOrderId": order["orderId"],
            "purchaseOrderVersion": order["version"], "storeId": 1, "warehouseId": 1,
            "items": [{
                "purchaseOrderItemId": order["items"][0]["orderItemId"],
                "productType": "raw-material", "productId": 9, "productName": "Test material",
                "warehouseId": 1, "unit": "kg", "receivedQty": quantity,
                "batchNo": f"Batch-{order['version']}", "expectedQty": 1000,
            }],
            **overrides,
        }

    def partial_receipt(self, quantity=500):
        order = self.purchase_order_for_flow()
        url = f"/api/purchase-orders/{order['orderId']}"
        approved = self.client.post(url + "/audit", json={"version": order["version"]}).get_json()["purchaseOrder"]
        receipt = self.client.post("/api/stock-inbounds", json=self.purchase_batch(approved, quantity))
        self.assertEqual(receipt.status_code, 201, receipt.get_json())
        return url, self.client.get(url + "/available-inbound").get_json()

    def assert_stock_and_payable(self, stock, payable):
        with db_module.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COALESCE(SUM(quantity),0) FROM stock_balances").fetchone()[0], stock)
            self.assertEqual(conn.execute(
                "SELECT COALESCE(SUM(amount_excluding_tax_cents + tax_amount_cents),0) "
                "FROM supplier_account_transactions WHERE source_type = 'stock_inbound'"
            ).fetchone()[0], payable * 100)

    def test_draft_payment_is_booked_on_approval_and_reversed_only_once(self):
        with db_module.get_db() as conn:
            account = conn.execute("""INSERT INTO bank_accounts
                (store_id, account_name, account_number, bank_name, balance)
                VALUES (1, 'Test', '123', 'Bank', 1000)""").lastrowid

        def payment_state():
            with db_module.get_db() as conn:
                return tuple(conn.execute(
                    "SELECT balance, (SELECT COUNT(*) FROM bank_account_transactions) FROM bank_accounts WHERE id=?",
                    (account,),
                ).fetchone())

        order = self.purchase_order_for_flow(status="draft", paymentMethod="bank_transfer",
                                             paymentAccountId=account, currentPayment=100)
        self.assertEqual(order["paidAmount"], 0)
        self.assertEqual(payment_state(), (1000, 0))
        url = f"/api/purchase-orders/{order['orderId']}"
        updated = self.client.put(url, json={"version": order["version"], "status": "pending", "currentPayment": 120})
        self.assertEqual(updated.status_code, 200, updated.get_json())
        self.assertEqual(payment_state(), (1000, 0))
        request = {"version": updated.get_json()["purchaseOrder"]["version"]}
        for _ in range(2):
            approved = self.client.post(url + "/audit", json=request)
            self.assertEqual(approved.status_code, 200, approved.get_json())
            self.assertEqual(approved.get_json()["purchaseOrder"]["paidAmount"], 120)
            self.assertEqual(payment_state(), (880, 1))
        reverse = self.client.delete(url + "/audit", json={"version": approved.get_json()["purchaseOrder"]["version"]})
        self.assertEqual(reverse.status_code, 200, reverse.get_json())
        self.assertEqual(payment_state(), (1000, 2))
        failed = self.purchase_order_for_flow(paymentMethod="bank_transfer", paymentAccountId=account, currentPayment=1200)
        failure_url = f"/api/purchase-orders/{failed['orderId']}"
        self.assertEqual(self.client.post(failure_url + "/audit", json={}).status_code, 409)
        self.assertEqual(self.client.get(failure_url).get_json()["status"], "pending")
        self.assertEqual(payment_state(), (1000, 2))

    def test_pending_legacy_payment_not_duplicated_on_approval(self):
        with db_module.get_db() as conn:
            account = conn.execute("""INSERT INTO bank_accounts
                (store_id, account_name, account_number, bank_name, balance)
                VALUES (1, 'Test', '123', 'Bank', 900)""").lastrowid
        order = self.purchase_order_for_flow(paymentMethod="bank_transfer", paymentAccountId=account, currentPayment=100)
        with db_module.get_db() as conn:
            conn.execute("""INSERT INTO bank_account_transactions
                (bank_account_id, store_id, business_date, source_type, source_id, document_no,
                 document_version, delta_cents, balance_after_cents, created_by, created_at)
                VALUES (?, 1, '2026-12-15', 'purchase_order_payment', ?, ?, ?, -10000, 90000, 'old', '2026-12-15')""",
                         (account, order["orderId"], order["orderNo"], order["version"]))
        result = self.client.post(f"/api/purchase-orders/{order['orderId']}/audit", json={})
        self.assertEqual(result.status_code, 200, result.get_json())
        with db_module.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM bank_account_transactions").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT balance FROM bank_accounts WHERE id=?", (account,)).fetchone()[0], 900)

    def test_over_receipt_needs_current_version_and_reason(self):
        url, order = self.partial_receipt()
        self.assertEqual(order["items"][0]["remainingQty"], 500)
        data = self.purchase_batch(order, 550)
        for options in ({}, {"confirmOverReceipt": True, "overReceiptReason": " "},
                        {"confirmOverReceipt": True, "overReceiptReason": "extra", "purchaseOrderVersion": None},
                        {"confirmOverReceipt": True, "overReceiptReason": "extra", "purchaseOrderVersion": order["version"] - 1}):
            response = self.client.post("/api/stock-inbounds", json={**data, **options})
            self.assertEqual(response.status_code, 409, response.get_json())
        self.assert_stock_and_payable(500, 2000)
        data.update(confirmOverReceipt=True, overReceiptReason="extra", idempotencyKey="confirm-extra-receipt")
        for _ in range(2):
            receipt = self.client.post("/api/stock-inbounds", json=data)
            self.assertIn(receipt.status_code, (200, 201), receipt.get_json())
            self.assertEqual(receipt.get_json()["stockIn"]["overReceiptReason"], "extra")
        self.assert_stock_and_payable(1050, 4200)
        self.assertEqual(self.client.get(url).get_json()["status"], "completed")

    def test_one_over_received_line_does_not_cover_another_short_line(self):
        item = {
            "productType": "raw-material", "productId": 9, "productName": "Test material",
            "warehouseId": 1, "unit": "kg", "orderedQty": 50, "actualPurchaseQty": 50,
            "supplierId": 1, "unitPrice": 4,
        }
        order = self.purchase_order_for_flow(items=[item, item])
        url = f"/api/purchase-orders/{order['orderId']}"
        approved = self.client.post(url + "/audit", json={"version": order["version"]}).get_json()["purchaseOrder"]
        batch = self.purchase_batch(approved, 75, confirmOverReceipt=True, overReceiptReason="supplier extras")
        first = batch["items"][0]
        first["expectedQty"] = 50
        batch["items"].append({
            **first, "purchaseOrderItemId": approved["items"][1]["orderItemId"],
            "batchNo": "Second-line", "receivedQty": 25,
        })
        receipt = self.client.post("/api/stock-inbounds", json=batch)
        self.assertEqual(receipt.status_code, 201, receipt.get_json())
        partial = self.client.get(url).get_json()
        self.assertEqual((partial["status"], partial["fulfillmentProgress"]), ("partial", 75))
        self.assertEqual(partial["items"][0]["overReceivedQty"], 25)
        self.assertEqual(partial["items"][1]["remainingQty"], 25)
        self.assert_stock_and_payable(100, 400)

    def test_short_close_role_split_and_partial_payable(self):
        url, order = self.partial_receipt(980)
        endpoint = url + "/short-close"
        warehouse = ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"]
        buyer = (ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"], ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"])
        request = {"version": order["version"], "action": "request", "reason": "discontinued"}
        self.set_role(*buyer)
        self.assertEqual(self.client.post(endpoint, json=request).status_code, 403)
        self.set_role(warehouse)
        first = self.client.post(endpoint, json=request)
        self.assertEqual(first.status_code, 200, first.get_json())
        pending = first.get_json()["purchaseOrder"]
        self.assertEqual(pending["shortClosure"]["status"], "pending")
        self.assertEqual(self.client.post(endpoint, json=request).status_code, 409)
        self.assertEqual(self.client.get(url + "/available-inbound").status_code, 409)
        self.assertEqual(self.client.post("/api/stock-inbounds", json=self.purchase_batch(pending, 20)).status_code, 409)
        self.assertEqual(self.client.post(endpoint, json={"action": "approve", "version": pending["version"]}).status_code, 403)
        self.set_role(*buyer)
        declined = self.client.post(endpoint, json={"action": "decline", "reason": "check", "version": pending["version"]})
        self.assertEqual(declined.status_code, 200, declined.get_json())
        self.set_role(warehouse)
        available = self.client.get(url + "/available-inbound").get_json()
        self.assertEqual(available["shortClosure"]["declineReason"], "check")
        response = self.client.post(endpoint, json={**request, "version": available["version"]})
        self.assertEqual(response.status_code, 200, response.get_json())
        self.set_role(*buyer)
        approval = {"action": "approve", "version": response.get_json()["purchaseOrder"]["version"]}
        result = self.client.post(endpoint, json=approval)
        self.assertEqual(result.status_code, 200, result.get_json())
        closed = result.get_json()["purchaseOrder"]
        self.assertEqual((closed["status"], closed["shortClosure"]["status"]), ("completed", "closed"))
        self.assertEqual(closed["shortClosure"]["history"][-1]["declineReason"], "check")
        self.assertEqual((closed["items"][0]["orderedQty"], closed["items"][0]["remainingQty"]), (1000, 20))
        self.assertEqual(closed["fulfillmentProgress"], 98)
        self.assertEqual(closed["estimatedAmount"], 3920)
        with self.client.application.test_request_context(), db_module.get_db() as conn:
            g.current_user = self.principal
            source, = order_source_options(conn, 1, 1, closed["orderId"])
            self.assertEqual(source["availableAmount"], 3920)
            self.assertEqual(source["amountIncludingTax"], 3920)
        self.assertEqual(self.client.post(endpoint, json=approval).status_code, 409)
        self.set_role(warehouse)
        self.assertEqual(self.client.get(url + "/available-inbound").status_code, 409)
        self.assert_stock_and_payable(980, 3920)

    def test_unmatched_advance_invoice_blocks_short_close(self):
        url, order = self.partial_receipt(980)
        invoice_data = {
            "storeId": 1, "supplierId": 1, "invoiceDate": "2026-12-15",
            "invoiceNo": "INV-ADVANCE-1", "invoiceType": "standard",
            "amountExcludingTax": 4000, "taxAmount": 0,
            "allocations": [{
                "sourceType": "purchase_order", "purchaseOrderItemId": order["items"][0]["orderItemId"],
                "amountExcludingTax": 4000, "taxAmount": 0, "quantity": 1000,
            }],
        }
        created = self.client.post("/api/purchase-invoices", json=invoice_data)
        self.assertEqual(created.status_code, 201, created.get_json())
        invoice = created.get_json()["invoice"]
        invoice_url = f"/api/purchase-invoices/{invoice['id']}"
        confirmed = self.client.post(invoice_url + "/confirm", json={"version": invoice["version"]})
        self.assertEqual(confirmed.status_code, 200, confirmed.get_json())
        current = self.client.get(url).get_json()
        self.assertEqual(current["advanceBilledAmount"], 80)
        endpoint = url + "/short-close"
        request = self.client.post(endpoint, json={
            "action": "request", "version": current["version"], "reason": "discontinued",
        })
        self.assertEqual(request.status_code, 200, request.get_json())
        approval = {"action": "approve", "version": request.get_json()["purchaseOrder"]["version"]}
        self.assertEqual(self.client.post(endpoint, json=approval).status_code, 409)
        self.assertEqual(self.client.get(url).get_json()["shortClosure"]["status"], "pending")
        reversed_invoice = self.client.post(invoice_url + "/reverse-confirm", json={
            "version": confirmed.get_json()["invoice"]["version"],
        })
        self.assertEqual(reversed_invoice.status_code, 200, reversed_invoice.get_json())
        closed = self.client.post(endpoint, json=approval)
        self.assertEqual(closed.status_code, 200, closed.get_json())
        self.assertEqual(closed.get_json()["purchaseOrder"]["advanceBilledAmount"], 0)
        self.assert_stock_and_payable(980, 3920)

    def test_reject_correct_and_approve_independent_receipt(self):
        receipt = self.create_independent_inbound()
        url = f"/api/purchase-orders/inbound/{receipt['id']}"
        correction = {"version": receipt["version"], "itemId": receipt["items"][0]["id"], "reason": "Wrong batch"}
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
        self.assertEqual(self.client.post(url + "/reject", json=correction).status_code, 403)
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"], ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"])
        returned = self.client.post(url + "/reject", json=correction)
        self.assertEqual(returned.status_code, 200, returned.get_json())
        listed = self.client.get("/api/purchase-orders").get_json()[0]
        self.assertEqual(listed["status"], "rejected")
        self.assertTrue(listed["reviewHistory"][0]["lines"][0]["flagged"])
        self.assertEqual(self.client.post(url + "/audit", json={}).status_code, 409)
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
        returned_list = self.client.get("/api/stock-inbounds?businessType=purchase&status=rejected")
        self.assertEqual([row["id"] for row in returned_list.get_json()], [receipt["id"]])
        updated = self.client.put(f"/api/stock-inbounds/{receipt['id']}", json={
            "version": listed["version"], "documentNo": "NEW", "status": "draft",
            "items": [{**receipt["items"][0], "receivedQty": 7, "batchNo": "B-2"}],
        })
        self.assertEqual(updated.status_code, 200, updated.get_json())
        saved = updated.get_json()["stockIn"]
        self.assertEqual(saved["documentNo"], receipt["documentNo"])
        self.assert_stock_and_payable(0, 0)
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"], ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"])
        data = {"version": receipt["version"], "settlementType": "pending_supplier",
                "items": [{"inboundItemId": saved["items"][0]["id"], "supplierId": 1, "unitPrice": 4, "taxRate": 0}]}
        self.assertEqual(self.client.post(url + "/audit", json=data).status_code, 409)
        result = self.client.post(url + "/audit", json={**data, "version": saved["version"]})
        self.assertEqual(result.status_code, 200, result.get_json())
        self.assertEqual(result.get_json()["purchaseOrder"]["reviewHistory"][0]["lines"][0]["batchNo"], "B-1")
        self.assert_stock_and_payable(7, 28)

    def test_reject_and_resubmit_application_with_history(self):
        item = {"productId": 9, "productType": "raw-material", "orderedQty": 1000, "warehouseId": 1}
        data = {"orderDate": "2026-12-15", "storeId": 1, "status": "pending", "items": [item]}
        app = self.client.post("/api/purchase-inbound-applications", json=data).get_json()["purchaseOrder"]
        url = f"/api/purchase-orders/{app['orderId']}"
        self.assertEqual(self.client.post(url + "/reject", json={"version": app["version"]}).status_code, 400)
        returned = self.client.post(url + "/reject", json={"version": app["version"], "reason": "wrong quantity"})
        self.assertEqual(returned.status_code, 200, returned.get_json())
        self.set_role(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
        rejected = self.client.get(url).get_json()
        self.assertEqual(rejected["status"], "rejected")
        data.update(version=rejected["version"], items=[{**item, "orderedQty": 800}])
        updated = self.client.put(f"/api/purchase-inbound-applications/{app['orderId']}", json=data)
        self.assertEqual(updated.status_code, 200, updated.get_json())
        saved = updated.get_json()["purchaseOrder"]
        self.assertEqual((saved["orderNo"], saved["status"]), (app["orderNo"], "pending"))
        self.assertEqual(saved["reviewHistory"][0]["lines"][0]["quantity"], 1000)
        self.assertEqual(saved["items"][0]["orderedQty"], 800)
        self.assert_stock_and_payable(0, 0)

    def test_returned_application_restarts_procurement_after_taxed_audit(self):
        warehouse = ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"]
        buyer = (ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"], ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"],
                 ADMIN_PURCHASE_ORDER_PERMISSIONS["reverse_audit"])
        self.set_role(warehouse)
        item = {"productId": 9, "productType": "raw-material", "orderedQty": 1000, "warehouseId": 1}
        data = {"orderDate": "2026-12-15", "storeId": 1, "status": "pending", "items": [item]}
        applications = "/api/purchase-inbound-applications"
        app = self.client.post(applications, json=data).get_json()["purchaseOrder"]
        url = f"/api/purchase-orders/{app['orderId']}"
        self.set_role(*buyer)
        priced = {**item, "orderItemId": app["items"][0]["orderItemId"], "supplierId": 1,
                  "actualPurchaseQty": 950, "taxIncludedPrice": 11.3, "taxRate": 13}
        approved = self.client.post(url + "/audit", json={
            "version": app["version"], "invoiceRequired": True, "items": [priced],
            "otherFees": 15, "paymentAmount": 10000, "purchaser": "Buyer",
        })
        self.assertEqual(approved.status_code, 200, approved.get_json())
        reversed_order = self.client.delete(url + "/audit", json={
            "version": approved.get_json()["purchaseOrder"]["version"],
        })
        self.assertEqual(reversed_order.status_code, 200, reversed_order.get_json())
        returned = self.client.post(url + "/reject", json={
            "version": reversed_order.get_json()["purchaseOrder"]["version"], "reason": "correct quantity",
        })
        self.assertEqual(returned.status_code, 200, returned.get_json())

        self.set_role(warehouse)
        rejected = self.client.get(url).get_json()
        self.assertTrue(rejected["invoiceRequired"])
        # Older clients also send the now-hidden buyer fields with the edited row.
        edited = {**rejected["items"][0], "orderedQty": 800}
        update_url = f"{applications}/{app['orderId']}"
        payload = {**data, "version": rejected["version"], "items": [edited], "invoiceRequired": True,
                   "currentPayment": 100, "paymentMethod": "bank_transfer", "paymentAccountId": 999}
        saved = self.client.put(update_url, json=payload)
        self.assertEqual(saved.status_code, 200, saved.get_json())
        pending = saved.get_json()["purchaseOrder"]
        self.assertEqual((pending["orderId"], pending["orderNo"], pending["status"]),
                         (app["orderId"], app["orderNo"], "pending"))
        self.assertEqual(pending["reviewHistory"][0]["reason"], "correct quantity")
        self.assertEqual(pending["totalQuantity"], 800)
        for key in ("invoiceRequired", "supplierId", "purchaser", "paymentAmount", "otherFees",
                    "currentPayment", "paymentMethod", "paymentAccountId", "totalAmount"):
            self.assertEqual(pending[key], app[key], key)
        line, = pending["items"]
        self.assertEqual((line["orderedQty"], line["effectivePurchaseQty"]), (800, 800))
        for key in ("actualPurchaseQty", "supplierId", "unitPrice", "taxIncludedPrice", "taxRate", "amount"):
            self.assertEqual(line[key], app["items"][0][key], key)
        self.assertEqual(self.client.put(update_url, json=payload).status_code, 409)

        self.set_role(*buyer)
        audit = {"version": pending["version"], "invoiceRequired": True, "items": [{
            **item, "orderedQty": 800, "actualPurchaseQty": 800, "supplierId": 1,
            "orderItemId": line["orderItemId"], "taxRate": 13,
        }]}
        missing_price = self.client.post(url + "/audit", json=audit)
        self.assertEqual(missing_price.status_code, 400, missing_price.get_json())
        self.assertIn("含税单价", missing_price.get_json()["message"])
        audit["items"][0]["taxIncludedPrice"] = 5.65
        result = self.client.post(url + "/audit", json=audit)
        self.assertEqual(result.status_code, 200, result.get_json())
        self.assertEqual(result.get_json()["purchaseOrder"]["status"], "approved")
        self.assertEqual(result.get_json()["purchaseOrder"]["items"][0]["taxIncludedAmount"], 4520)
        self.assert_stock_and_payable(0, 0)


if __name__ == "__main__":
    unittest.main()
