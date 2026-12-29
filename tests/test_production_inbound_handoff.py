import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.material_outbounds import material_outbounds_bp
from routes.stock_inbounds import stock_inbounds_bp
from utils import db
from utils.base_schema import initialize_base_schema


STOCK_IN = "admin.route.inventory.stock_in"
EDIT = "admin.inventory.stock_inbound.edit"
AUDIT = "admin.inventory.stock_inbound.audit"
OUTBOUND = "admin.route.inventory.material_outbounds"
OUTBOUND_EDIT = "admin.inventory.material_outbound.edit"
TOUCH_CREATE = {"id": 93, "displayName": "Touch worker", "permissions": ["touch.material.create"],
                "storeIds": [1], "warehouseIds": [1]}


class ProductionInboundHandoffTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="production-inbound-test-")
        self.addCleanup(temp.cleanup)
        path = str(Path(temp.name) / "handoff.sqlite")
        flags = {name: False for name, value in vars(db).items()
                 if name.endswith("_schema_ready") and isinstance(value, bool)}
        patcher = patch.multiple(db, DB_PATH=path, **flags)
        patcher.start()
        self.addCleanup(patcher.stop)
        initialize_base_schema(path)

        with db.get_db() as conn:
            conn.executescript("""
                INSERT INTO stores (id, name) VALUES (1, 'Production'), (2, 'Other store');
                INSERT INTO warehouses (id, name, store_id) VALUES
                    (1, 'Materials', 1), (2, 'Finished', 1), (3, 'Other store warehouse', 2), (4, 'Alternate', 1);
                INSERT INTO raw_material_products (id, code, name) VALUES (1, 'RM-01', 'Raw material');
                INSERT INTO products (id, code, name, store_ids) VALUES (1, 'FG-01', 'Finished good', '[1]');
                INSERT INTO stock_balances (product_type, product_id, warehouse_id, store_id, batch_no, quantity)
                    VALUES ('raw-material', 1, 1, 1, 'RAW-1', 40);
                UPDATE material_outbound_settings SET default_store_id = 1, default_warehouse_id = 1,
                    default_product_id = 1, allowed_product_ids = '[1]' WHERE id = 1;
            """)
            self.editor = self.add_recipient(conn, "editor", [STOCK_IN, EDIT], 1, 2)
            self.auditor = self.add_recipient(conn, "auditor", [STOCK_IN, AUDIT], 1, 2)
            self.other_warehouse = self.add_recipient(conn, "other_warehouse", [STOCK_IN, AUDIT], 1, 4)
            self.other_store = self.add_recipient(conn, "other_store", [STOCK_IN, EDIT], 2, 3)
            self.purchase_reader = self.add_recipient(conn, "purchase_reader", ["admin.route.purchase.inbound", EDIT], 1, 2)
            self.outbound_approver = self.add_recipient(conn, "outbound_approver", [OUTBOUND,
                "admin.inventory.material_outbound.audit", "admin.inventory.material_outbound.delete_approve"], 1, 1)
            self.outbound_editor = self.add_recipient(conn, "outbound_editor", [OUTBOUND, OUTBOUND_EDIT], 1, 1)
        self.admin = {"id": 1, "displayName": "Test administrator", "isSuperAdmin": True, "canAccessAdmin": True}
        self.principal = self.admin
        app = Flask(__name__)
        app.config["TESTING"] = True

        @app.before_request
        def set_current_user():
            g.current_user = self.principal

        app.register_blueprint(material_outbounds_bp)
        app.register_blueprint(stock_inbounds_bp)
        self.client = app.test_client()

    def add_recipient(self, conn, name, permissions, store, warehouse):
        user_id = conn.execute("INSERT INTO users (username, display_name, password_hash) VALUES (?, ?, '!')",
                               (name, name)).lastrowid
        employee_id = conn.execute("""INSERT INTO employees (user_id, employee_no, display_name, account_status)
            VALUES (?, ?, ?, 'active')""", (user_id, name, name)).lastrowid
        role = conn.execute("INSERT INTO roles (code, name, can_access_admin) VALUES (?, ?, 1)", (name, name)).lastrowid
        conn.execute("INSERT INTO employee_roles (employee_id, role_id) VALUES (?, ?)", (employee_id, role))
        conn.execute("INSERT INTO role_stores (role_id, store_id) VALUES (?, ?)", (role, store))
        conn.execute("INSERT INTO role_warehouses (role_id, warehouse_id) VALUES (?, ?)", (role, warehouse))
        for permission in permissions:
            cursor = conn.execute("INSERT INTO role_permissions (role_id, permission_id) SELECT ?, id FROM permissions WHERE code = ?",
                                  (role, permission))
            self.assertEqual(cursor.rowcount, 1, permission)
        return {"id": user_id, "employeeId": employee_id, "displayName": name, "canAccessAdmin": True,
                "permissions": permissions, "storeIds": [store], "warehouseIds": [warehouse]}

    def call(self, method, path, status=200, **kwargs):
        response = self.client.open("/api" + path, method=method, **kwargs)
        self.assertEqual(response.status_code, status, response.get_json())
        return response.get_json()

    def create_outbound(self, *, touch=False, quantity=4, **fields):
        if touch:
            payload = {"productId": 1, "quantity": quantity, "remark": "raw note", **fields}
            return self.call("POST", "/material-outbounds", 201, json=payload)["materialOutbound"]
        payload = {"storeId": 1, "warehouseId": 1, "documentDate": "2026-12-20", "remark": "raw note",
                   "items": [{"productId": 1, "quantity": quantity}], **fields}
        return self.call("POST", "/material-outbounds/admin", 201, json=payload)["materialOutbound"]

    def generate(self, outbound, **payload):
        return self.call("POST", f"/material-outbounds/{outbound['id']}/audit", json=payload)

    def legacy_touch_draft(self, quantity):
        outbound = self.create_outbound()
        with db.get_db() as conn:
            conn.execute("UPDATE material_outbounds SET source = 'touch', produced_quantity = ? WHERE id = ?",
                         (quantity, outbound["id"]))
        return outbound

    def outbound_edit(self, outbound, **fields):
        return {"items": [{"id": row["id"], "productId": row["productId"], "quantity": row["quantity"]}
                          for row in outbound["items"]], **fields}

    def fill(self, inbound_id, *, expect=200, **fields):
        body = {"warehouseId": 2, "status": "draft", "remark": "finished note",
                "items": [{"productId": 1, "receivedQty": 3, "batchNo": "FIN-01", "remark": "line note"}], **fields}
        return self.call("PUT", f"/stock-inbounds/{inbound_id}", expect, json=body)

    def balance(self, product_type):
        with db.get_db() as conn:
            return conn.execute("SELECT COALESCE(SUM(quantity), 0) FROM stock_balances WHERE product_type = ?",
                                (product_type,)).fetchone()[0]

    def notices(self, inbound_id):
        with db.get_db() as conn:
            return conn.execute("""SELECT recipient_employee_id, document_type, title, status, target_json
                FROM notifications WHERE document_id = ? AND document_type IN ('production_inbound', 'production_inbound_completion')
                ORDER BY id""", (str(inbound_id),)).fetchall()

    def test_touch_handoff_permissions_and_staged_notifications(self):
        self.principal = TOUCH_CREATE
        outbound = self.create_outbound(touch=True, producedQuantity=25.5, remark="白管")
        self.assertEqual((outbound["touchProducedQuantity"], outbound["remark"], outbound["items"][0]["remark"]),
                         (25.5, "白管", "白管"))
        with db.get_db() as conn:
            self.assertEqual([r["tag"] for r in conn.execute("SELECT tag FROM material_remark_tags")], ["白管"])
        self.principal = {"id": 94, "displayName": "Touch approver", "permissions": ["touch.material.audit"],
                          "storeIds": [1], "warehouseIds": [1]}
        audit_path = f"/material-outbounds/{outbound['id']}/audit"
        result = self.generate(outbound, finishedLinked=True, finishedQuantity=99, producedQuantity=999)
        inbound_id = result["finishedInboundId"]
        self.assertTrue(inbound_id)
        self.assertEqual(result["materialOutbound"]["finishedInboundNo"], result["finishedInboundNo"])
        self.assertEqual((result["materialOutbound"]["touchProducedQuantity"], result["materialOutbound"]["actualProducedQuantity"]),
                         (25.5, 0))
        self.call("POST", audit_path, 409, json={"finishedLinked": True})
        self.assertEqual(self.balance("raw-material"), 36)
        self.assertEqual(self.balance("finished-product"), 0)

        path = f"/stock-inbounds/{inbound_id}"
        self.call("GET", path, 403)
        self.principal = self.editor  # Access to the target store, not the raw-material warehouse.
        shell = self.call("GET", path)
        self.assertEqual((shell["status"], shell["needsCompletion"], shell["warehouseId"], shell["items"]),
                         ("draft", True, None, []))
        self.assertEqual(shell["remark"], "白管｜成品数量：25.5 kg")
        self.assertEqual(shell["documentDate"], outbound["documentDate"])
        self.assertEqual(shell["sourceMaterialOutboundNo"], outbound["documentNo"])
        self.assertEqual([r["id"] for r in self.call("GET", "/stock-inbounds?businessType=production")], [inbound_id])
        notices = self.notices(inbound_id)
        self.assertEqual([(r["recipient_employee_id"], r["title"]) for r in notices],
                         [(self.editor["employeeId"], "生产完工入库单待补齐")])
        expected_target = {
            "name": "admin-inventory-finished-product-inbounds",
            "query": {"documentId": str(inbound_id), "documentNo": shell["documentNo"]},
        }
        self.assertEqual(json.loads(notices[0]["target_json"]), expected_target)

        self.principal = self.other_store
        self.assertEqual(self.call("GET", "/stock-inbounds?businessType=production"), [])
        self.call("GET", path, 403)
        self.principal = self.purchase_reader
        self.assertEqual(self.call("GET", "/stock-inbounds?businessType=production"), [])
        self.call("PUT", path, 403, json={})
        self.principal = self.auditor
        self.call("POST", path + "/audit", 409, json={})
        self.principal = self.editor
        self.fill(inbound_id, expect=400, items=[])
        self.fill(inbound_id, expect=403, warehouseId=4)
        self.fill(inbound_id, expect=403, items=[{"productId": 1, "receivedQty": 3, "warehouseId": 4, "batchNo": "ALT"}])
        self.fill(inbound_id, expect=400, documentNo="WRONG-NUMBER")
        submitted = self.fill(inbound_id, version=shell["version"])["stockIn"]
        self.assertEqual((submitted["status"], submitted["needsCompletion"], submitted["totalQuantity"]), ("draft", False, 3))
        self.assertEqual(self.balance("finished-product"), 0)
        notices = self.notices(inbound_id)
        self.assertEqual([(r["recipient_employee_id"], r["title"], r["status"]) for r in notices], [
            (self.editor["employeeId"], "生产完工入库单待补齐", "handled"),
            (self.auditor["employeeId"], "生产完工入库单待审核", "unread"),
        ])
        self.assertEqual(json.loads(notices[1]["target_json"]), expected_target)
        self.principal = self.other_warehouse
        self.assertEqual(self.call("GET", "/stock-inbounds?businessType=production"), [])
        self.call("GET", path, 403)
        self.call("POST", path + "/audit", 403, json={})
        self.principal = self.auditor
        self.call("POST", path + "/audit", json={"version": submitted["version"]})
        self.assertEqual(self.balance("finished-product"), 3)
        self.assertTrue(all(r["status"] == "handled" for r in self.notices(inbound_id)))
        self.principal = self.admin
        updated = self.call("GET", f"/material-outbounds/{outbound['id']}")
        self.assertEqual((updated["touchProducedQuantity"], updated["actualProducedQuantity"], updated["producedQuantity"]),
                         (25.5, 3, 3))

    def test_touch_create_requires_positive_finite_quantity_and_remark_is_optional(self):
        self.principal = TOUCH_CREATE
        payload = {"productId": 1, "quantity": 4}
        path = "/material-outbounds"
        self.call("POST", path, 400, json=payload)
        for invalid in (None, "", 0, -1, True, "not a number", "NaN", "Infinity", "1e999", "1e-999", []):
            with self.subTest(invalid=invalid):
                self.call("POST", path, 400, json={**payload, "producedQuantity": invalid})
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM material_outbounds").fetchone()[0], 0)

        outbound = self.create_outbound(touch=True, producedQuantity=8, remark="")
        self.principal = self.admin
        inbound_id = self.generate(outbound)["finishedInboundId"]
        self.assertEqual(self.call("GET", f"/stock-inbounds/{inbound_id}")["remark"], "成品数量：8 kg")
        self.assertEqual(self.balance("finished-product"), 0)

    def test_legacy_touch_drafts_reuse_valid_quantity_or_require_authorized_correction(self):
        outbound = self.legacy_touch_draft(12.25)
        path = f"/material-outbounds/{outbound['id']}"
        self.assertEqual(self.call("GET", path)["touchProducedQuantity"], 12.25)
        created = self.generate(outbound)["finishedInboundId"]
        self.assertEqual(self.call("GET", f"/stock-inbounds/{created}")["remark"], "raw note｜成品数量：12.25 kg")
        self.assertEqual(self.call("GET", path)["touchProducedQuantity"], 12.25)

        missing = self.legacy_touch_draft(0)
        path = f"/material-outbounds/{missing['id']}"
        with db.get_db() as conn:
            conn.execute("UPDATE material_outbound_items SET remark = 'different line note' WHERE outbound_id = ?",
                         (missing["id"],))
        self.assertIsNone(self.call("GET", path)["touchProducedQuantity"])
        self.principal = self.outbound_approver
        payload = self.outbound_edit(missing, producedQuantity=3.5)
        self.call("PUT", path, 403, json=payload)
        for linked in (True, False):
            with self.subTest(linked=linked):
                denied = self.call("POST", path + "/audit", 409, json={"finishedLinked": linked, "producedQuantity": 10})
                self.assertIn("成品数量", denied["message"])
        self.assertEqual(self.balance("raw-material"), 36)
        self.assertEqual(self.balance("finished-product"), 0)
        self.principal = self.admin
        self.assertEqual([item["id"] for item in self.call("GET", "/stock-inbounds?businessType=production")], [created])
        self.principal = self.outbound_editor
        self.call("PUT", path, 400, json={**payload, "producedQuantity": 0})
        edited = self.call("PUT", path, json=payload)["materialOutbound"]
        self.assertEqual((edited["touchProducedQuantity"], edited["remark"]), (3.5, "raw note"))
        edited = self.call("PUT", path, json=self.outbound_edit(edited, remark="new raw note"))["materialOutbound"]
        self.assertEqual((edited["touchProducedQuantity"], edited["remark"]), (3.5, "new raw note"))
        self.principal = self.outbound_approver
        result = self.generate(missing, finishedLinked=False)
        self.assertEqual(result["materialOutbound"]["touchProducedQuantity"], 3.5)
        self.assertIsNone(result["finishedInboundId"])
        self.assertEqual(self.balance("raw-material"), 32)

    def test_touch_remarks_fit_in_linked_inbound_and_cleared_remarks_survive_reaudit(self):
        outbound = self.create_outbound(touch=True, producedQuantity=25.5, remark="白" * 200)
        raw = f"/material-outbounds/{outbound['id']}"
        inbound_id = self.generate(outbound)["finishedInboundId"]
        path = f"/stock-inbounds/{inbound_id}"
        remark = "白" * 200 + "｜成品数量：25.5 kg"
        self.assertEqual(self.call("GET", path)["remark"], remark)
        notes = self.fill(inbound_id, remark=remark)["stockIn"]["remark"]
        self.assertEqual(notes, remark)
        self.assertEqual(self.fill(inbound_id, remark="新" * 501)["stockIn"]["remark"], "新" * 500)
        self.fill(inbound_id, remark="")
        self.call("DELETE", raw + "/audit")
        self.call("PUT", raw, json=self.outbound_edit(outbound, producedQuantity=99, remark="成品改报"))
        self.assertEqual(self.generate(outbound)["finishedInboundId"], inbound_id)
        resumed = self.call("GET", path)
        self.assertEqual((resumed["remark"], resumed["items"][0]["receivedQty"], resumed["needsCompletion"]), ("", 3, True))
        self.assertEqual(self.balance("finished-product"), 0)

    def test_legacy_linked_quantity_from_past_audit_is_not_treated_as_touch_declaration(self):
        outbound = self.create_outbound()
        raw = f"/material-outbounds/{outbound['id']}"
        inbound_id = self.generate(outbound)["finishedInboundId"]
        self.fill(inbound_id, remark="history note")
        with db.get_db() as conn:
            conn.execute("UPDATE material_outbounds SET source = 'touch', produced_quantity = 24 WHERE id = ?",
                         (outbound["id"],))
        self.assertIsNone(self.call("GET", raw)["touchProducedQuantity"])
        self.call("DELETE", raw + "/audit")
        self.assertIsNone(self.call("GET", raw)["touchProducedQuantity"])
        self.call("POST", raw + "/audit", 409, json={"finishedLinked": True})
        self.call("PUT", raw, json=self.outbound_edit(outbound, producedQuantity=12))
        self.assertEqual(self.generate(outbound)["finishedInboundId"], inbound_id)
        self.assertEqual(self.call("GET", f"/stock-inbounds/{inbound_id}")["remark"], "history note")

    def test_unlinked_outbound_and_atomic_failure(self):
        outbound = self.create_outbound(finishedLinked=False, finishedProductId=999)
        result = self.generate(outbound, finishedLinked=False)
        self.assertIsNone(result["finishedInboundId"])
        self.assertEqual(self.balance("raw-material"), 36)
        self.assertEqual(self.call("GET", "/stock-inbounds?businessType=production"), [])

        outbound = self.create_outbound()
        path = f"/material-outbounds/{outbound['id']}/audit"
        self.call("POST", path, 400, json={"finishedLinked": "false"})
        with patch("routes.material_outbounds.create_audit_notifications", side_effect=RuntimeError("test rollback")):
            self.call("POST", path, 500, json={"finishedLinked": True})
        self.assertEqual(self.balance("raw-material"), 36)
        self.assertEqual(self.call("GET", "/stock-inbounds?businessType=production"), [])
        self.assertEqual(self.call("GET", f"/material-outbounds/{outbound['id']}")["status"], "draft")
        self.assertTrue(self.generate(outbound)["finishedInboundId"])

    def test_reverse_reapprove_and_delete_keep_history(self):
        outbound = self.create_outbound()
        raw = f"/material-outbounds/{outbound['id']}"
        generated = self.generate(outbound)
        inbound_id = generated["finishedInboundId"]
        inbound = f"/stock-inbounds/{inbound_id}"
        delivery = [
            {"productId": 1, "receivedQty": 3, "warehouseId": 2, "batchNo": "FIN-01", "remark": "line note"},
            {"productId": 1, "receivedQty": 2, "warehouseId": 4, "batchNo": "FIN-02", "remark": "alternate warehouse"},
        ]
        first = self.fill(inbound_id, documentDate="2026-12-21", items=delivery)["stockIn"]
        self.call("POST", inbound + "/audit", json={})
        with db.get_db() as conn:
            inventory = conn.execute("""SELECT warehouse_id, quantity FROM stock_balances
                WHERE product_type = 'finished-product' ORDER BY warehouse_id""").fetchall()
            self.assertEqual([tuple(row) for row in inventory], [(2, 3), (4, 2)])
        self.call("DELETE", raw + "/audit", 409)
        self.call("DELETE", inbound + "/audit")
        self.assertEqual(self.balance("finished-product"), 0)
        self.call("DELETE", raw + "/audit")
        self.assertEqual(self.balance("raw-material"), 40)
        self.call("PUT", raw, 400, json={"storeId": 2, "warehouseId": 3, "productId": 1, "quantity": 4})
        self.fill(inbound_id, expect=409)
        self.call("DELETE", inbound, 409)
        self.call("POST", inbound + "/restart", 409, json={})

        self.assertIsNone(self.generate(outbound, finishedLinked=False)["finishedInboundId"])
        self.assertEqual(self.call("GET", inbound)["status"], "cancelled")
        self.call("DELETE", raw + "/audit")
        self.assertEqual(self.generate(outbound, finishedLinked=True)["finishedInboundId"], inbound_id)
        resumed = self.call("GET", inbound)
        self.assertEqual((resumed["documentNo"], resumed["documentDate"], resumed["remark"], resumed["needsCompletion"]),
                         (first["documentNo"], first["documentDate"], first["remark"], True))
        self.assertEqual((resumed["warehouseId"], resumed["items"][0]["batchNo"], resumed["items"][0]["receivedQty"]), (2, "FIN-01", 3))
        self.assertEqual([line["warehouseId"] for line in resumed["items"]], [2, 4])
        self.call("POST", inbound + "/audit", 409, json={})

        self.call("DELETE", raw + "/audit")
        with db.get_db() as conn:
            conn.execute("UPDATE warehouses SET status = 'inactive' WHERE id = 4")
        self.assertEqual(self.generate(outbound)["finishedInboundId"], inbound_id)
        reassigned = self.call("GET", inbound)
        self.assertIsNone(reassigned["warehouseId"])
        self.assertEqual([line["warehouseId"] for line in reassigned["items"]], [None, None])
        self.assertEqual(reassigned["items"][0]["remark"], "line note")
        self.call("POST", "/material-outbounds/deletion-requests", json={"ids": [outbound["id"]], "reviewedIds": [outbound["id"]]})
        self.call("POST", "/material-outbounds/deletion-approvals", json={"ids": [outbound["id"]]})
        self.call("GET", raw, 404)
        history = self.call("GET", inbound)
        self.assertEqual((history["status"], history["sourceMaterialOutboundNo"]), ("cancelled", outbound["documentNo"]))
        self.assertEqual(self.balance("raw-material"), 40)
        self.assertTrue(all(r["status"] == "handled" for r in self.notices(inbound_id)))
        self.call("POST", inbound + "/restart", 409, json={})

    def test_old_outbound_hints_are_not_used_and_manual_receipts_still_work(self):
        outbound = self.create_outbound()
        with db.get_db() as conn:
            conn.execute("UPDATE material_outbounds SET produced_quantity = 6, finished_product_id = 1 WHERE id = ?", (outbound["id"],))
            conn.execute("UPDATE material_outbound_items SET finished_quantity = 6, finished_product_id = 1 WHERE outbound_id = ?", (outbound["id"],))
            conn.execute("INSERT INTO raw_material_products (id, code, name) VALUES (2, 'RM-02', 'Replacement raw material')")
            conn.execute("""INSERT INTO stock_balances (product_type, product_id, warehouse_id, store_id, batch_no, quantity)
                         VALUES ('raw-material', 2, 1, 1, 'RAW-2', 15)""")
        raw = f"/material-outbounds/{outbound['id']}"
        raw_edit = {"storeId": 1, "warehouseId": 1}
        line_id = outbound["items"][0]["id"]
        self.call("PUT", raw, json={**raw_edit, "items": [{"id": line_id, "productId": 1, "quantity": 5}]})
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT finished_quantity FROM material_outbound_items WHERE id = ?",
                                          (line_id,)).fetchone()[0], 6)
        self.call("PUT", raw, json={**raw_edit, "producedQuantity": 999, "items": [{"id": line_id, "productId": 2, "quantity": 4}]})
        generated = self.generate(outbound, finishedLinked=True)
        self.assertEqual(generated["materialOutbound"]["declaredProducedQuantity"], 6)
        self.assertIsNone(generated["materialOutbound"]["touchProducedQuantity"])
        shell = self.call("GET", f"/stock-inbounds/{generated['finishedInboundId']}")
        self.assertEqual((shell["items"], shell["remark"]), ([], ""))
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT finished_quantity FROM material_outbound_items WHERE outbound_id = ?",
                                          (outbound["id"],)).fetchone()[0], 0)
            archived = json.loads(conn.execute("SELECT legacy_finished_lines FROM material_outbounds WHERE id = ?",
                                               (outbound["id"],)).fetchone()[0])
            self.assertEqual([(row["id"], row["finished_product_id"], row["finished_quantity"]) for row in archived],
                             [(line_id, 1, 6)])

        body = {"type": "finished-product", "documentDate": "2026-12-20", "storeId": 1, "warehouseId": 2,
                "items": [{"productId": 1, "receivedQty": 7, "batchNo": "MANUAL"}]}
        self.call("POST", "/stock-inbounds", 400, json={**body, "sourceMaterialOutboundId": outbound["id"]})
        manual = self.call("POST", "/stock-inbounds", 201, json={**body, "remark": "手" * 201})["stockIn"]
        self.assertEqual((manual["sourceMaterialOutboundId"], manual["needsCompletion"], manual["status"]), (None, False, "draft"))
        self.assertEqual(manual["remark"], "手" * 200)
        self.assertEqual(self.balance("finished-product"), 0)
        self.call("POST", f"/stock-inbounds/{manual['id']}/audit", json={})
        self.assertEqual(self.balance("finished-product"), 7)

    def test_legacy_linked_draft_keeps_previously_entered_items(self):
        outbound = self.create_outbound()
        inbound_id = self.generate(outbound)["finishedInboundId"]
        path = f"/stock-inbounds/{inbound_id}"
        with db.get_db() as conn:
            conn.execute("UPDATE stock_inbounds SET needs_completion = 0, warehouse_id = 2 WHERE id = ?", (inbound_id,))
            conn.execute("""INSERT INTO stock_inbound_items (inbound_id, line_no, product_type, product_id, warehouse_id,
                         product_name, received_qty, batch_no) VALUES (?, 1, 'finished-product', 1, 2, 'Finished good', 5, '')""", (inbound_id,))
        legacy = self.call("GET", path)
        self.assertTrue(legacy["needsCompletion"])
        self.assertEqual(legacy["items"][0]["receivedQty"], 5)
        self.call("POST", path + "/audit", 409, json={})
        self.fill(inbound_id, items=[{"productId": 1, "receivedQty": 5, "batchNo": "LEGACY-BATCH"}])
        self.call("POST", path + "/audit", json={})
        self.assertEqual(self.balance("finished-product"), 5)


if __name__ == "__main__":
    unittest.main()
