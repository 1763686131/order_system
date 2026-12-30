from contextlib import contextmanager
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.material_outbounds import material_outbounds_bp
from routes.settings import settings_bp
from routes.stock_inbounds import _post_items, stock_inbounds_bp
import utils.db as db_module


class MaterialOutboundStockHistoryTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.ensure_schema(self.conn)
        self.conn.executescript("""
            CREATE TABLE system_settings (
                setting_key TEXT PRIMARY KEY, setting_value TEXT NOT NULL,
                updated_at TEXT
            );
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
                total_amount REAL, created_at TEXT, reversal_of_movement_id INTEGER UNIQUE
            );
            CREATE TABLE inventory_document_workflow (
                id INTEGER PRIMARY KEY AUTOINCREMENT, document_type TEXT, document_id INTEGER,
                action TEXT, actor_id INTEGER, actor TEXT, reason TEXT, version INTEGER,
                snapshot_json TEXT, created_at TEXT
            );
            CREATE TABLE stores (id INTEGER PRIMARY KEY, name TEXT, status TEXT);
            CREATE TABLE warehouses (id INTEGER PRIMARY KEY, name TEXT, store_id INTEGER);
            CREATE TABLE stock_inbounds (
                id INTEGER PRIMARY KEY, document_no TEXT, document_date TEXT,
                store_id INTEGER, remark TEXT, created_at TEXT
            );
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY, order_number TEXT, date TEXT,
                created_at TEXT, remark TEXT
            );
            CREATE TABLE return_orders (
                id INTEGER PRIMARY KEY, return_number TEXT, return_date TEXT,
                created_at TEXT, remark TEXT
            );
            CREATE TABLE purchase_returns (
                id INTEGER PRIMARY KEY, document_no TEXT, business_date TEXT,
                created_at TEXT, remark TEXT
            );
            INSERT INTO stores VALUES (1, 'Store A', 'active'), (2, 'Store B', 'inactive');
            INSERT INTO warehouses VALUES (1, 'Warehouse A', 1), (2, 'Warehouse B', 1);
        """)
        for name in ("create_audit_notifications", "complete_audit_notifications",
                     "broadcast_material_outbound_event"):
            patcher = patch("routes.material_outbounds." + name)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch("routes.material_outbounds.get_db", self.get_db)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch("routes.stock_inbounds.get_db", self.get_db)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch("routes.settings.get_db", self.get_db)
        patcher.start()
        self.addCleanup(patcher.stop)
        app = Flask(__name__)
        app.config["TESTING"] = True

        @app.before_request
        def set_current_user():
            g.current_user = {
                "id": 1, "displayName": "Reviewer",
                "isSuperAdmin": True, "canAccessAdmin": True,
            }

        app.register_blueprint(material_outbounds_bp)
        app.register_blueprint(stock_inbounds_bp)
        app.register_blueprint(settings_bp)
        self.client = app.test_client()

    def ensure_schema(self, conn):
        with patch.object(db_module, "_material_outbound_schema_ready", False):
            db_module._ensure_material_outbound_schema(conn)

    @contextmanager
    def get_db(self):
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def add_stock(self, quantity, product=1, warehouse=1, store=1, batch=""):
        self.conn.execute("""
            INSERT INTO stock_balances (
                product_type, product_id, warehouse_id, store_id,
                bin_code, batch_no, quantity, updated_at
            ) VALUES ('raw-material', ?, ?, ?, '', ?, ?, '2026-11-01 08:00:00')
            ON CONFLICT(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
            DO UPDATE SET quantity = stock_balances.quantity + excluded.quantity
        """, (product, warehouse, store, batch, quantity))
        self.conn.commit()

    def draft(self, items):
        cursor = self.conn.execute("""
            INSERT INTO material_outbounds (
                document_no, document_date, store_id, warehouse_id,
                status, total_quantity, finished_linked, source
            ) VALUES (?, '2026-11-13', 1, 1, 'draft', ?, 0, 'admin')
        """, (f"TEST-{self.conn.total_changes}", sum(qty for _, qty in items)))
        document_id = cursor.lastrowid
        for line, (product, quantity) in enumerate(items, start=1):
            self.conn.execute("""
                INSERT INTO material_outbound_items (
                    outbound_id, line_no, product_id, product_name, unit, quantity
                ) VALUES (?, ?, ?, ?, 'kg', ?)
            """, (document_id, line, product, f"Material {product}", quantity))
        self.conn.commit()
        return document_id

    def audit(self, document_id, expected=200):
        response = self.client.post(
            f"/api/material-outbounds/{document_id}/audit",
            json={"purpose": "material-only", "stockAfter": 9999, "items": [{"stockAfter": 9999}]},
        )
        self.assertEqual(response.status_code, expected, response.get_json())
        return response.get_json()

    def set_negative_stock(self, enabled):
        response = self.client.put("/api/settings/parameters", json={"allowNegativeRawMaterial": enabled})
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertIs(response.get_json()["data"]["allowNegativeRawMaterial"], enabled)

    def document(self, document_id):
        response = self.client.get(f"/api/material-outbounds/{document_id}", query_string={"view": "admin"})
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def snapshots(self, document_id):
        return [(item["stockBefore"], item["stockAfter"])
                for item in self.document(document_id)["items"]]

    def balance(self, product=1):
        return self.conn.execute("""
            SELECT COALESCE(SUM(quantity), 0) FROM stock_balances
            WHERE product_type = 'raw-material' AND product_id = ?
              AND warehouse_id = 1 AND store_id = 1
        """, (product,)).fetchone()[0]

    def movements(self, **params):
        response = self.client.get(
            "/api/stock-movements",
            query_string={"type": "raw-material", "productId": 1, **params},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def post_receipt(self, document_no, quantity, batch):
        cursor = self.conn.execute(
            "INSERT INTO stock_inbounds (document_no, document_date, store_id, remark) VALUES (?, '2026-11-26', 1, '')",
            (document_no,),
        )
        _post_items(
            self.conn,
            {"id": cursor.lastrowid, "document_no": document_no, "receipt_type": "raw-material",
             "store_id": 1, "warehouse_id": 1},
            [{"id": cursor.lastrowid, "product_id": 1, "received_qty": quantity,
              "bin_code": "", "batch_no": batch, "unit_price": 0, "tax_rate": 0, "total_amount": 0}],
        )
        self.conn.commit()

    def test_movement_detail_groups_fifo_and_reconciles_next_receipt(self):
        self.add_stock(10, batch="first")
        self.add_stock(90, batch="second")
        self.add_stock(500, warehouse=2)
        self.add_stock(700, store=2)
        first = self.draft([(1, 20), (1, 30)])
        self.audit(first)
        self.post_receipt("LATER-RECEIPT", 50, batch="later receipt")
        second = self.draft([(1, 10)])
        self.audit(second)
        rows = self.movements(warehouseId=1, storeId=1)
        self.assertEqual(len(rows), 3)
        # The late-posted receipt is dated after both usage documents.
        self.assertEqual(rows[0]["documentNo"], "LATER-RECEIPT")
        self.assertEqual(rows[0]["balanceAfter"], 90)
        self.assertEqual(rows[1]["sourceDocumentId"], second)
        self.assertEqual(rows[1]["balanceAfter"], 40)
        self.assertEqual(rows[2]["sourceDocumentId"], first)
        self.assertEqual(rows[2]["quantity"], 50)
        self.assertEqual(rows[2]["balanceAfter"], 50)
        self.assertEqual(self.movements(limit=1)[0]["balanceAfter"], 90)
        self.assertEqual(self.movements(warehouseId=2), [])

    def test_movement_detail_reconciles_old_batch_restored_by_reversal(self):
        self.post_receipt("OLD-BATCH", 1817.5, batch="older")
        reversed_outbound = self.draft([(1, 1817.5)])
        self.audit(reversed_outbound)
        self.post_receipt("RK20261126065", 3870, batch="newer")
        for quantity in (500, 400, 500, 762):
            latest = self.draft([(1, quantity)])
            self.audit(latest)
        self.assertEqual(self.snapshots(latest), [(2470, 1708)])

        with patch("routes.material_outbounds._now", return_value="2026-12-31 12:00:00"):
            response = self.client.delete(f"/api/material-outbounds/{reversed_outbound}/audit")
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self.balance(), 3525.5)
        # The document still records its original audit result, but the detail
        # ledger must reconcile to today's stock after the rollback.
        self.assertEqual(self.snapshots(latest), [(2470, 1708)])
        rows = self.movements(warehouseId=1, storeId=1)
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[0]["sourceType"], "material_outbound_reversal")
        self.assertEqual(rows[0]["balanceAfter"], 3525.5)
        self.assertEqual(rows[0]["quantity"], 1817.5)
        originals = [row for row in rows if row["sourceDocumentId"] == reversed_outbound
                     and row["sourceType"] == "material_outbound"]
        self.assertEqual([(row["movementType"], row["quantity"]) for row in originals], [("out", 1817.5)])
        for newer, older in zip(rows, rows[1:]):
            change = newer["quantity"] if newer["movementType"] == "in" else -newer["quantity"]
            self.assertEqual(newer["balanceAfter"] - change, older["balanceAfter"])
        self.assertEqual(self.movements(limit=1)[0]["balanceAfter"], 3525.5)

    def test_movement_detail_reconstructs_legacy_balances_by_location(self):
        self.add_stock(80)
        self.add_stock(40, warehouse=2)
        self.add_stock(999, store=2)
        self.add_stock(1000, product=2)
        self.conn.executescript("""
            INSERT INTO stock_inbounds (id, document_no, document_date, store_id, remark) VALUES
                (1, 'RECEIPT', '2026-11-01', 1, 'Receipt note');
            INSERT INTO stock_movements (
                movement_type, receipt_type, source_document_id, source_document_no,
                product_type, product_id, warehouse_id, store_id, quantity, created_at
            ) VALUES
                ('in', 'raw-material', 1, 'RECEIPT', 'raw-material', 1, 1, 1, 100, '2026-11-01 08:00:00'),
                ('in', 'raw-material', 2, 'OTHER-WAREHOUSE', 'raw-material', 1, 2, 1, 40, '2026-11-02 08:00:00'),
                ('out', 'raw-material', 3, 'LEGACY', 'raw-material', 1, 1, 1, 20, '2026-11-03 08:00:00'),
                ('in', 'raw-material', 4, 'INACTIVE-STORE', 'raw-material', 1, 1, 2, 999, '2026-11-04 08:00:00'),
                ('in', 'raw-material', 5, 'OTHER-MATERIAL', 'raw-material', 2, 1, 1, 1000, '2026-11-05 08:00:00');
        """)
        rows = {row["documentNo"]: row for row in self.movements()}
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows["RECEIPT"]["balanceAfter"], 100)
        self.assertEqual(rows["RECEIPT"]["documentDate"], "2026-11-01")
        self.assertEqual(rows["RECEIPT"]["remark"], "Receipt note")
        self.assertEqual(rows["LEGACY"]["balanceAfter"], 80)
        self.assertEqual(rows["OTHER-WAREHOUSE"]["balanceAfter"], 40)
        self.assertEqual(rows["INACTIVE-STORE"]["balanceAfter"], 999)
        visible = self.movements(activeStoresOnly=1)
        self.assertEqual(len(visible), 3)
        self.assertNotIn("INACTIVE-STORE", [row["documentNo"] for row in visible])
        self.assertEqual(
            [(row["documentNo"], row["balanceAfter"]) for row in self.movements(storeId=1, warehouseId=1, limit=1)],
            [("LEGACY", 80)],
        )

    def test_movement_detail_keeps_zero_balance_and_separates_return_ids(self):
        self.add_stock(100)
        document_id = self.draft([(1, 100)])
        self.audit(document_id)
        self.post_receipt("LATER-RECEIPT", 25, batch="later receipt")
        self.conn.execute(
            "UPDATE material_outbounds SET remark = 'Production', produced_quantity = 75 WHERE id = ?",
            (document_id,),
        )
        self.conn.execute("""
            INSERT INTO stock_movements (
                movement_type, receipt_type, source_document_id, source_document_no,
                source_item_id, product_type, product_id, warehouse_id, store_id, quantity, created_at
            ) VALUES ('out', 'purchase-return', ?, 'RETURN', 1, 'raw-material', 1, 1, 1, 5, '2099-11-01')
        """, (document_id,))
        self.add_stock(-5, batch="later receipt")
        rows = self.movements()
        outbound = next(row for row in rows if row["movementType"] == "out" and row["receiptType"] == "raw-material")
        returned = next(row for row in rows if row["receiptType"] == "purchase-return")
        self.assertEqual(outbound["balanceAfter"], 0)
        self.assertEqual(outbound["producedQuantity"], 75)
        self.assertEqual(outbound["remark"], "Production")
        self.assertEqual(returned["balanceAfter"], 20)
        self.assertIsNone(returned["producedQuantity"])
        self.assertEqual(returned["remark"], "")

    def test_history_survives_receipts_later_audits_and_reversal(self):
        self.add_stock(100)
        self.add_stock(500, warehouse=2)
        self.add_stock(700, store=2)
        first = self.draft([(1, 20)])
        response = self.audit(first)
        self.assertEqual(response["materialOutbound"]["items"][0]["stockAfter"], 80)
        self.add_stock(50, batch="later receipt")
        second = self.draft([(1, 30)])
        self.audit(second)
        self.assertEqual(self.balance(), 100)
        self.assertEqual(self.snapshots(first), [(100, 80)])
        self.assertEqual(self.snapshots(second), [(130, 100)])
        self.audit(first, expected=409)
        response = self.client.delete(f"/api/material-outbounds/{first}/audit")
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self.balance(), 120)
        self.assertEqual(self.snapshots(second), [(130, 100)])
        records = self.client.get("/api/material-outbounds").get_json()
        self.assertEqual(next(row for row in records if row["id"] == second)["items"][0]["stockAfter"], 100)

    def test_each_line_keeps_its_own_balance_across_fifo_batches(self):
        self.add_stock(10, batch="first")
        self.add_stock(90, batch="second")
        self.add_stock(15, product=2)
        document_id = self.draft([(1, 20), (1, 30), (2, 5)])
        self.audit(document_id)
        self.assertEqual(self.snapshots(document_id), [(100, 80), (80, 50), (15, 10)])
        self.assertEqual(self.balance(), 50)
        first_item_id = self.document(document_id)["items"][0]["id"]
        self.assertEqual(self.conn.execute(
            "SELECT COUNT(*) FROM stock_movements WHERE source_item_id = ?",
            (first_item_id,),
        ).fetchone()[0], 2)

    def test_zero_balance_is_saved_even_after_empty_batches_are_removed(self):
        self.add_stock(100)
        document_id = self.draft([(1, 100)])
        self.audit(document_id)
        self.assertEqual(self.snapshots(document_id), [(100, 0)])
        self.assertEqual(self.balance(), 0)
        self.add_stock(25)
        self.assertEqual(self.snapshots(document_id), [(100, 0)])

    def test_reverse_clears_snapshots_and_reaudit_uses_new_stock(self):
        self.add_stock(100)
        document_id = self.draft([(1, 20)])
        self.audit(document_id)
        self.add_stock(50)
        response = self.client.delete(f"/api/material-outbounds/{document_id}/audit")
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self.document(document_id)["status"], "draft")
        self.assertEqual(self.snapshots(document_id), [(None, None)])
        self.assertEqual(self.balance(), 150)
        self.audit(document_id)
        self.assertEqual(self.snapshots(document_id), [(150, 130)])
        self.assertEqual(self.client.delete(f"/api/material-outbounds/{document_id}/audit").status_code, 200)
        self.assertEqual(self.balance(), 150)
        movements = self.conn.execute("""
            SELECT id, source_type, quantity, reversal_of_movement_id FROM stock_movements ORDER BY id
        """).fetchall()
        self.assertEqual([(row[1], row[2], row[3]) for row in movements], [
            ("material_outbound", 20, None), ("material_outbound_reversal", 20, movements[0][0]),
            ("material_outbound", 20, None), ("material_outbound_reversal", 20, movements[2][0]),
        ])
        self.assertEqual([event["action"] for event in self.document(document_id)["workflowEvents"]],
                         ["audited", "reversed", "audited", "reversed"])

    def test_delete_rejection_and_approval_leave_trace_and_preserve_stock_snapshots(self):
        self.add_stock(30, batch="original batch")
        document_id = self.draft([(1, 10)])
        self.audit(document_id)
        request_path = "/api/material-outbounds/deletion-requests"
        approve_path = "/api/material-outbounds/deletion-approvals"
        rejection_path = f"/api/material-outbounds/{document_id}/deletion-rejection"
        body = {"ids": [document_id], "reviewedIds": [document_id]}
        self.assertEqual(self.client.post(request_path, json=body).get_json()["requestedCount"], 1)
        self.assertIsNotNone(self.document(document_id)["deleteRequestedAt"])
        self.assertEqual(self.client.post(rejection_path, json={"reason": " "}).status_code, 400)
        self.assertEqual(self.client.post(rejection_path, json={"reason": "仍需领料"}).status_code, 200)
        record = self.document(document_id)
        self.assertIsNone(record["deleteRequestedAt"])
        self.assertEqual(record["deletionRejectionReason"], "仍需领料")
        self.assertEqual(self.balance(), 20)

        self.assertEqual(self.client.post(request_path, json=body).status_code, 200)
        approval = self.client.post(approve_path, json={"ids": [document_id]})
        self.assertEqual(approval.status_code, 200, approval.get_json())
        self.assertEqual(approval.get_json()["voidedCount"], 1)
        record = self.document(document_id)
        self.assertEqual((record["status"], record["voidedBy"]), ("cancelled", "Reviewer"))
        self.assertIsNotNone(record["voidedAt"])
        self.assertFalse(record["canRequestDeletion"])
        self.assertEqual(self.snapshots(document_id), [(30, 20)])
        self.assertEqual(self.balance(), 30)
        self.assertEqual([event["action"] for event in record["workflowEvents"]],
                         ["audited", "deletion_requested", "deletion_rejected", "deletion_requested", "voided"])
        self.assertEqual(self.client.post(f"/api/material-outbounds/{document_id}/restart").status_code, 409)
        self.assertEqual(self.client.delete(f"/api/material-outbounds/{document_id}").status_code, 409)

    def test_previously_reversed_draft_archives_without_another_stock_change(self):
        self.add_stock(30, batch="retained")
        document_id = self.draft([(1, 10)])
        self.audit(document_id)
        self.assertEqual(self.client.delete(f"/api/material-outbounds/{document_id}/audit").status_code, 200)
        result = self.client.post("/api/material-outbounds/deletion-requests", json={"ids": [document_id], "reviewedIds": []})
        self.assertEqual((result.get_json()["voidedCount"], result.get_json()["deletedCount"]), (1, 0))
        self.assertEqual(self.balance(), 30)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM stock_movements").fetchone()[0], 2)
        self.assertIsNotNone(self.document(document_id)["voidedAt"])

    def test_failed_later_line_rolls_back_deductions_and_snapshots(self):
        self.set_negative_stock(False)
        self.add_stock(100)
        document_id = self.draft([(1, 20), (1, 90)])
        self.audit(document_id, expected=409)
        self.assertEqual(self.balance(), 100)
        self.assertEqual(self.snapshots(document_id), [(None, None), (None, None)])
        self.assertEqual(self.document(document_id)["status"], "draft")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM stock_movements").fetchone()[0], 0)

    def test_negative_stock_defaults_on_and_keeps_fifo_shortfall_and_history_reversible(self):
        response = self.client.get("/api/settings/parameters")
        self.assertIs(response.get_json()["data"]["allowNegativeRawMaterial"], True)
        self.add_stock(4, batch="first")
        self.add_stock(2, batch="second")
        self.add_stock(50, warehouse=2)
        self.add_stock(70, store=2)
        document_id = self.draft([(1, 8), (1, 2), (2, 3)])
        self.audit(document_id)
        self.audit(document_id, expected=409)
        self.assertEqual(self.snapshots(document_id), [(6, -2), (-2, -4), (0, -3)])
        self.assertEqual(self.balance(), -4)
        self.assertEqual(self.balance(product=2), -3)
        unaffected = self.conn.execute("""
            SELECT quantity FROM stock_balances WHERE warehouse_id=2 OR store_id=2 ORDER BY id
        """).fetchall()
        self.assertEqual([row[0] for row in unaffected], [50, 70])
        flows = self.conn.execute("""
            SELECT product_id, batch_no, quantity FROM stock_movements
            WHERE source_type='material_outbound' ORDER BY id
        """).fetchall()
        self.assertEqual([tuple(row) for row in flows], [
            (1, "first", 4), (1, "second", 2), (1, "", 2), (1, "", 2), (2, "", 3),
        ])
        ledger = self.movements(warehouseId=1, storeId=1)
        self.assertEqual([(row["quantity"], row["balanceAfter"]) for row in ledger], [(10, -4)])
        self.set_negative_stock(False)
        self.assertEqual(self.balance(), -4)
        self.post_receipt("REPLENISH", 3, batch="later")
        self.assertEqual(self.balance(), -1)
        response = self.client.delete(f"/api/material-outbounds/{document_id}/audit")
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self.balance(), 9)
        self.assertEqual(self.balance(product=2), 0)
        self.assertEqual(self.snapshots(document_id), [(None, None), (None, None), (None, None)])
        restored = self.conn.execute("""
            SELECT batch_no, quantity FROM stock_balances WHERE product_id=1 AND warehouse_id=1 AND store_id=1
        """).fetchall()
        self.assertEqual(dict(restored), {"first": 4, "second": 2, "": 0, "later": 3})

    def test_switch_is_rechecked_at_audit_and_failed_negative_posting_rolls_back(self):
        document_id = self.draft([(1, 5)])
        self.set_negative_stock(False)
        self.audit(document_id, expected=409)
        self.assertEqual(self.document(document_id)["status"], "draft")
        self.assertEqual(self.balance(), 0)
        self.set_negative_stock(True)
        with patch("routes.material_outbounds.complete_audit_notifications", side_effect=RuntimeError("fail")):
            self.audit(document_id, expected=500)
        self.assertEqual(self.snapshots(document_id), [(None, None)])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM stock_movements").fetchone()[0], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM stock_balances").fetchone()[0], 0)
        self.audit(document_id)
        self.assertEqual(self.balance(), -5)

    def test_disabled_switch_uses_net_stock_after_replenishment(self):
        first = self.draft([(1, 10)])
        self.audit(first)
        self.post_receipt("PARTIAL-REPLENISH", 12, batch="later")
        self.assertEqual(self.balance(), 2)
        second = self.draft([(1, 3)])
        self.set_negative_stock(False)
        self.audit(second, expected=409)
        self.assertEqual(self.balance(), 2)
        enough = self.draft([(1, 2)])
        self.audit(enough)
        self.assertEqual(self.snapshots(enough), [(2, 0)])
        self.assertEqual(self.balance(), 0)

    def test_negative_switch_overrides_insufficient_draft_rule_on_admin_and_touch_inputs(self):
        self.conn.executescript("""
            ALTER TABLE warehouses ADD COLUMN status TEXT DEFAULT 'active';
            CREATE TABLE units (id INTEGER PRIMARY KEY, name TEXT);
            CREATE TABLE raw_material_products (
                id INTEGER PRIMARY KEY, name TEXT, code TEXT, specification TEXT,
                enabled INTEGER DEFAULT 1, unit_id INTEGER
            );
            INSERT INTO units VALUES (1, 'kg');
            INSERT INTO raw_material_products VALUES (1, 'Material 1', 'M1', '', 1, 1);
            UPDATE material_outbound_settings SET default_store_id=1, default_warehouse_id=1,
                default_product_id=1, allowed_product_ids='[1]', allow_insufficient_draft=0 WHERE id=1;
        """)
        from routes.material_outbounds import _resolve_draft_items, _resolve_draft_values, _settings_row
        payload = {
            "storeId": 1, "warehouseId": 1, "productId": 1, "quantity": 5,
            "items": [{"productId": 1, "quantity": 5}], "finishedLinked": False,
        }
        values = _resolve_draft_values(self.conn, payload)
        items = _resolve_draft_items(self.conn, payload, values, _settings_row(self.conn))
        self.assertEqual(items[0]["quantity"], 5)
        self.conn.commit()
        response = self.client.post("/api/material-outbounds/admin", json=payload)
        self.assertEqual(response.status_code, 201, response.get_json())
        self.set_negative_stock(False)
        response = self.client.post("/api/material-outbounds/admin", json=payload)
        self.assertEqual(response.status_code, 400, response.get_json())
        with self.assertRaisesRegex(ValueError, "库存不足"):
            _resolve_draft_values(self.conn, payload)

    def test_minimum_ledger_quantity_posts_or_blocks_without_rounding_away(self):
        document_id = self.draft([(1, 0.0000001)])
        self.set_negative_stock(False)
        self.audit(document_id, expected=409)
        self.set_negative_stock(True)
        self.audit(document_id)
        self.assertAlmostEqual(self.balance(), -0.0000001, places=8)
        self.assertAlmostEqual(self.snapshots(document_id)[0][1], -0.0000001, places=8)

    def test_error_after_posting_rolls_back_snapshots(self):
        self.add_stock(100)
        document_id = self.draft([(1, 20)])
        with patch("routes.material_outbounds.complete_audit_notifications", side_effect=RuntimeError("fail")):
            self.audit(document_id, expected=500)
        self.assertEqual(self.balance(), 100)
        self.assertEqual(self.snapshots(document_id), [(None, None)])

    def test_failed_reverse_preserves_the_reviewed_snapshot(self):
        self.add_stock(100)
        document_id = self.draft([(1, 20)])
        self.audit(document_id)
        with patch("routes.material_outbounds.create_audit_notifications", side_effect=RuntimeError("fail")):
            response = self.client.delete(f"/api/material-outbounds/{document_id}/audit")
        self.assertEqual(response.status_code, 500, response.get_json())
        self.assertEqual(self.balance(), 80)
        self.assertEqual(self.snapshots(document_id), [(100, 80)])
        self.assertEqual(self.document(document_id)["status"], "reviewed")

    def test_schema_upgrade_preserves_old_records_without_inventing_history(self):
        legacy = sqlite3.connect(":memory:")
        self.addCleanup(legacy.close)
        legacy.row_factory = sqlite3.Row
        legacy.executescript("""
            CREATE TABLE material_outbounds (
                id INTEGER PRIMARY KEY, document_no TEXT, document_date TEXT,
                status TEXT, source TEXT, produced_quantity REAL
            );
            INSERT INTO material_outbounds VALUES (1, 'LEGACY-1', '2026-11-12', 'reviewed', 'touch', 12.5);
            CREATE TABLE material_outbound_items (
                id INTEGER PRIMARY KEY, outbound_id INTEGER, line_no INTEGER,
                product_id INTEGER, product_code TEXT, product_name TEXT,
                specification TEXT, unit TEXT, quantity REAL, remark TEXT
            );
            INSERT INTO material_outbound_items VALUES
                (7, 1, 1, 1, 'M1', 'Existing material', '', 'kg', 20, 'Keep remark');
        """)
        self.ensure_schema(legacy)
        self.ensure_schema(legacy)
        outbound = legacy.execute("SELECT produced_quantity, touch_produced_quantity FROM material_outbounds").fetchone()
        self.assertEqual(tuple(outbound), (12.5, None))
        item = dict(legacy.execute("SELECT * FROM material_outbound_items WHERE id = 7").fetchone())
        self.assertEqual(item["quantity"], 20)
        self.assertEqual(item["remark"], "Keep remark")
        self.assertIsNone(item["stock_before"])
        self.assertIsNone(item["stock_after"])


if __name__ == "__main__":
    unittest.main()
