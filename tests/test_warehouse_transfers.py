import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.warehouse_transfers import (
    _audit_transfer, _create_transfer, _ensure_schema, _get_transfer_row, warehouse_transfers_bp,
)
from routes.stock_inbounds import stock_inbounds_bp
from utils import db
from utils.base_schema import initialize_base_schema
from utils.document_numbers import save_document_number_rules
from utils.system_settings import ATTRIBUTE_STOCK_MERGED_KEY, set_setting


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
        db_patch = patch.multiple(db, DB_PATH=str(self.path), **schema_flags)
        db_patch.start()
        self.addCleanup(db_patch.stop)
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

    def _client(self, user=None):
        app = Flask(__name__)
        app.testing = True

        @app.before_request
        def set_user():
            g.current_user = user if user is not None else {
                "id": 1, "displayName": "管理员", "username": "admin",
                "canAccessAdmin": True, "isSuperAdmin": True,
            }

        app.register_blueprint(warehouse_transfers_bp)
        return app.test_client()

    def _audit_saved_transfer(self, client, transfer):
        self.assertEqual(transfer["status"], "draft")
        response = client.post(
            f"/api/warehouse-transfers/{transfer['id']}/audit", json={"version": transfer["version"]}
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["transfer"]

    def _audit_in_transaction(self, conn, transfer):
        with Flask(__name__).test_request_context():
            g.current_user = self.user
            return _audit_transfer(conn, _get_transfer_row(conn, transfer["id"]))

    def _ledger(self, document_no):
        with db.get_db() as conn:
            balances = conn.execute(
                "SELECT warehouse_id, quantity FROM stock_balances "
                "WHERE product_type = 'finished-product' AND product_id = 1 ORDER BY warehouse_id"
            ).fetchall()
            movements = conn.execute(
                "SELECT source_type, movement_type, warehouse_id, quantity FROM stock_movements "
                "WHERE source_document_no = ? ORDER BY id", (document_no,)
            ).fetchall()
        return [tuple(row) for row in balances], [tuple(row) for row in movements]

    def test_transfer_list_includes_item_count(self):
        client = self._client()
        created = client.post("/api/warehouse-transfers", json=self._payload())
        self.assertEqual(created.status_code, 201, created.get_json())

        summary = client.get("/api/warehouse-transfers").get_json()["items"][0]
        self.assertEqual(summary["itemCount"], 1)

    def test_draft_audit_reverse_reaudit_and_delete_leave_a_complete_history(self):
        client = self._client()
        response = client.post("/api/warehouse-transfers", json=self._payload(postStock=True))
        self.assertEqual(response.status_code, 201, response.get_json())
        draft = response.get_json()["transfer"]
        base = f"/api/warehouse-transfers/{draft['id']}"
        self.assertEqual(self._ledger(draft["documentNo"]), ([(1, 10), (2, 2)], []))
        posted = self._audit_saved_transfer(client, draft)
        movements = [("warehouse_transfer", "out", 1, 4), ("warehouse_transfer", "in", 2, 4)]
        self.assertEqual(self._ledger(draft["documentNo"]), ([(1, 6), (2, 6)], movements))
        repeated = client.post(base + "/audit", json={"version": draft["version"]})
        self.assertEqual(repeated.status_code, 200, repeated.get_json())
        self.assertEqual(self._ledger(draft["documentNo"])[1], movements)

        response = client.post(base + "/un-audit", json={"version": posted["version"]})
        self.assertEqual(response.status_code, 200, response.get_json())
        reversed_document = response.get_json()["transfer"]
        reversal = [
            ("warehouse_transfer_reversal", "in", 1, 4),
            ("warehouse_transfer_reversal", "out", 2, 4),
        ]
        self.assertEqual(reversed_document["status"], "draft")
        self.assertEqual(self._ledger(draft["documentNo"]), ([(1, 10), (2, 2)], movements + reversal))
        duplicate = client.post(base + "/un-audit", json={"version": posted["version"]})
        self.assertEqual(duplicate.status_code, 200, duplicate.get_json())
        posted_again = self._audit_saved_transfer(client, reversed_document)
        stale = client.post(base + "/un-audit", json={"version": posted["version"]})
        self.assertEqual(stale.status_code, 409, stale.get_json())
        response = client.post(base + "/un-audit", json={"version": posted_again["version"]})
        self.assertEqual(response.status_code, 200, response.get_json())
        reversed_again = response.get_json()["transfer"]
        deleted = client.post(base + "/delete", json={"version": reversed_again["version"]})
        self.assertEqual(deleted.status_code, 200, deleted.get_json())
        self.assertEqual(self._ledger(draft["documentNo"]), ([(1, 10), (2, 2)], (movements + reversal) * 2))
        self.assertTrue(client.get(base).get_json()["transfer"]["isDeleted"])

    def test_archiving_a_posted_transfer_does_not_reverse_its_inventory(self):
        client = self._client()
        draft = client.post("/api/warehouse-transfers", json=self._payload()).get_json()["transfer"]
        posted = self._audit_saved_transfer(client, draft)
        recorded_ledger = self._ledger(posted["documentNo"])
        base = f"/api/warehouse-transfers/{posted['id']}"
        deleted = client.post("/api/warehouse-transfers/bulk-delete", json={
            "ids": [posted["id"]], "versions": {str(posted["id"]): posted["version"]},
        })
        self.assertEqual(deleted.status_code, 200, deleted.get_json())
        self.assertEqual(deleted.get_json()["deletedCount"], 1)
        self.assertEqual(client.get("/api/warehouse-transfers").get_json()["items"], [])
        history = client.get(base).get_json()["transfer"]
        self.assertTrue(history["isDeleted"])
        self.assertEqual(history["status"], "posted")
        cannot_reverse = client.post(base + "/un-audit", json={"version": history["version"]})
        self.assertEqual(cannot_reverse.status_code, 409, cannot_reverse.get_json())
        self.assertEqual(self._ledger(posted["documentNo"]), recorded_ledger)
        retry = client.post("/api/warehouse-transfers", json=self._payload())
        self.assertEqual(retry.status_code, 409, retry.get_json())

    def test_entry_permission_cannot_audit_reverse_or_archive_a_posted_transfer(self):
        operator = self._client({
            **self.user, "canAccessAdmin": True, "permissions": [
                "admin.route.inventory.transfers", "admin.inventory.transfer.create",
                "admin.inventory.transfer.delete",
            ],
        })
        created = operator.post("/api/warehouse-transfers", json=self._payload())
        self.assertEqual(created.status_code, 201, created.get_json())
        draft = created.get_json()["transfer"]
        base = f"/api/warehouse-transfers/{draft['id']}"
        denied = operator.post(base + "/audit", json={"version": draft["version"]})
        self.assertEqual(denied.status_code, 403, denied.get_json())

        posted = self._audit_saved_transfer(self._client(), draft)
        for action in ("un-audit", "delete"):
            denied = operator.post(base + "/" + action, json={"version": posted["version"]})
            self.assertEqual(denied.status_code, 403, denied.get_json())
        self.assertEqual(self._ledger(posted["documentNo"])[0], [(1, 6), (2, 6)])

    def test_audit_and_reverse_revalidate_live_stock_and_leave_no_partial_movements(self):
        client = self._client()
        draft = client.post("/api/warehouse-transfers", json=self._payload()).get_json()["transfer"]
        base = f"/api/warehouse-transfers/{draft['id']}"
        with db.get_db() as conn:
            conn.execute("UPDATE stock_balances SET quantity = 3 WHERE warehouse_id = 1")
        failed_audit = client.post(base + "/audit", json={"version": draft["version"]})
        self.assertEqual(failed_audit.status_code, 409, failed_audit.get_json())
        self.assertEqual(self._ledger(draft["documentNo"]), ([(1, 3), (2, 2)], []))
        self.assertEqual(client.get(base).get_json()["transfer"]["status"], "draft")

        with db.get_db() as conn:
            conn.execute("UPDATE stock_balances SET quantity = 10 WHERE warehouse_id = 1")
        posted = self._audit_saved_transfer(client, draft)
        with db.get_db() as conn:
            conn.execute("UPDATE stock_balances SET quantity = 3 WHERE warehouse_id = 2")
        before = self._ledger(draft["documentNo"])
        failed_reverse = client.post(base + "/un-audit", json={"version": posted["version"]})
        self.assertEqual(failed_reverse.status_code, 409, failed_reverse.get_json())
        self.assertEqual(self._ledger(draft["documentNo"]), before)
        self.assertEqual(client.get(base).get_json()["transfer"]["status"], "posted")

    def test_audit_uses_the_saved_physical_allocation_instead_of_reallocating_a_lot(self):
        client = self._client()
        with db.get_db() as conn:
            conn.execute(
                """INSERT INTO stock_balances (
                    product_type, product_id, variant_id, warehouse_id, store_id,
                    bin_code, batch_no, quantity
                ) VALUES ('finished-product', 1, 9, 1, 1, 'A-01', 'B-1', 5)"""
            )
        draft = client.post("/api/warehouse-transfers", json=self._payload(items=[{"balanceId": 1, "quantity": 4}])).get_json()["transfer"]
        with db.get_db() as conn:
            conn.execute("UPDATE stock_balances SET quantity = 2 WHERE id = 1")
            conn.execute("UPDATE stock_balances SET quantity = 13 WHERE variant_id = 9")
        base = f"/api/warehouse-transfers/{draft['id']}"
        response = client.post(base + "/audit", json={"version": draft["version"]})
        self.assertEqual(response.status_code, 409, response.get_json())
        self.assertEqual(self._ledger(draft["documentNo"])[1], [])
        self.assertEqual(client.get(base).get_json()["transfer"]["status"], "draft")

    def test_reverse_requires_the_same_attribute_stock_mode_as_audit(self):
        client = self._client()
        draft = client.post("/api/warehouse-transfers", json=self._payload()).get_json()["transfer"]
        posted = self._audit_saved_transfer(client, draft)
        with db.get_db() as conn:
            set_setting(ATTRIBUTE_STOCK_MERGED_KEY, "0", conn=conn)
        base = f"/api/warehouse-transfers/{draft['id']}"
        before = self._ledger(draft["documentNo"])
        response = client.post(base + "/un-audit", json={"version": posted["version"]})
        self.assertEqual(response.status_code, 409, response.get_json())
        self.assertEqual(response.get_json().get("code"), "TRANSFER_STOCK_MODE_CHANGED")
        self.assertEqual(self._ledger(draft["documentNo"]), before)
        self.assertEqual(client.get(base).get_json()["transfer"]["status"], "posted")

    def test_legacy_posted_schema_is_upgraded_without_losing_identity_and_movements(self):
        with db.get_db() as conn:
            conn.execute("""
                CREATE TABLE warehouse_transfers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, document_no TEXT NOT NULL UNIQUE,
                    store_id INTEGER NOT NULL, source_warehouse_id INTEGER NOT NULL,
                    destination_warehouse_id INTEGER NOT NULL, document_date TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('posted', 'cancelled')),
                    remark TEXT, created_by TEXT, request_key TEXT UNIQUE, created_at TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE warehouse_transfer_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, transfer_id INTEGER NOT NULL
                    REFERENCES warehouse_transfers(id) ON DELETE CASCADE, line_no INTEGER NOT NULL,
                    product_type TEXT NOT NULL, product_id INTEGER NOT NULL,
                    variant_id INTEGER NOT NULL DEFAULT 0, bin_code TEXT NOT NULL, batch_no TEXT NOT NULL,
                    quantity REAL NOT NULL, unit_price REAL NOT NULL, UNIQUE (transfer_id, line_no)
                )
            """)
            conn.execute("""
                INSERT INTO warehouse_transfers VALUES
                    (41, 'DB-LEGACY', 1, 1, 2, '2026-12-22', 'posted', '历史备注',
                     '旧制单人', 'old-request', '2026-12-22 12:00:00')
            """)
            conn.execute("""
                INSERT INTO warehouse_transfer_items VALUES
                    (71, 41, 1, 'finished-product', 1, 0, 'A-01', 'B-1', 4, 5)
            """)
            conn.execute("UPDATE stock_balances SET quantity = 6")
            conn.executemany("""
                INSERT INTO stock_movements (
                    movement_type, receipt_type, source_type, source_document_id, source_document_no,
                    source_item_id, product_type, product_id, warehouse_id, store_id,
                    bin_code, batch_no, quantity, unit_price, total_amount
                ) VALUES (?, 'finished-product', 'warehouse_transfer', 41, 'DB-LEGACY',
                          71, 'finished-product', 1, ?, 1, 'A-01', 'B-1', 4, 5, 20)
            """, [("out", 1), ("in", 2)])

        client = self._client()
        base = "/api/warehouse-transfers/41"
        legacy = client.get(base).get_json()["transfer"]
        self.assertEqual((legacy["id"], legacy["status"], legacy["remark"]), (41, "posted", "历史备注"))
        self.assertEqual((legacy["items"][0]["id"], legacy["items"][0]["remark"]), (71, ""))
        reversed_result = client.post(base + "/un-audit", json={"version": legacy["version"]})
        self.assertEqual(reversed_result.status_code, 200, reversed_result.get_json())
        self.assertEqual(self._ledger("DB-LEGACY")[0], [(1, 10), (2, 2)])
        draft = client.post("/api/warehouse-transfers", json=self._payload()).get_json()["transfer"]
        self.assertGreater(draft["id"], 41)
        self.assertGreater(draft["items"][0]["id"], 71)

    def test_posts_two_traceable_movements_and_preserves_total_quantity(self):
        with db.get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            transfer, created = _create_transfer(conn, self.user, self._payload())
            self.assertTrue(created)
            self.assertEqual(transfer["status"], "draft")
            self.assertEqual(transfer["items"][0]["productName"], "商品甲")
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM stock_movements WHERE source_type='warehouse_transfer'"
            ).fetchone()[0], 0)
            self.assertEqual(self._audit_in_transaction(conn, transfer)["status"], "posted")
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
            with self.assertRaisesRegex(PermissionError, "无权操作调出或调入仓库"):
                _create_transfer(conn, self.user, self._payload(destinationWarehouseId=3))
            with self.assertRaisesRegex(ValueError, "同一门店"):
                _create_transfer(
                    conn, {**self.user, "warehouseIds": [1, 2, 3]}, self._payload(destinationWarehouseId=3)
                )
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
            self.assertEqual(self._audit_in_transaction(conn, transfer)["status"], "posted")
            with self.assertRaisesRegex(ValueError, "销售预占"):
                _create_transfer(conn, self.user, self._payload(
                    requestKey="second-request", items=[{"balanceId": 1, "quantity": 5}]
                ))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM warehouse_transfers").fetchone()[0], 1)

    def test_transfer_balance_picker_returns_both_product_types_with_specs_and_units(self):
        with db.get_db() as conn:
            set_setting(ATTRIBUTE_STOCK_MERGED_KEY, "0", conn=conn)
            db._ensure_raw_material_products_schema(conn)
            unit_id = conn.execute("INSERT INTO units (name) VALUES ('公斤')").lastrowid
            conn.execute(
                "UPDATE products SET unit_id=?, specification='型号甲', enable_attributes=1, "
                "attribute_combinations=? WHERE id=1",
                (unit_id, json.dumps([{"id": 9, "name": "属性甲"}, {"id": 10, "name": "属性乙"}])),
            )
            conn.execute(
                "UPDATE stock_balances SET variant_id=9 WHERE product_type='finished-product' AND product_id=1"
            )
            conn.execute(
                "UPDATE stock_movements SET variant_id=9 WHERE product_type='finished-product' AND product_id=1"
            )
            conn.execute(
                """INSERT INTO stock_balances (
                       product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no, quantity
                   ) VALUES ('finished-product', 1, 10, 1, 1, 'A-01', 'B-1', 7)"""
            )
            conn.execute(
                "INSERT INTO raw_material_products (id, code, name, specification, unit_id, enabled, warehouse_id, store_ids) "
                "VALUES (1, 'RM-1', '原料甲', '型号乙', ?, 1, 1, '[1]')",
                (unit_id,),
            )
            conn.execute(
                "INSERT INTO stock_balances (product_type, product_id, variant_id, warehouse_id, store_id, "
                "bin_code, batch_no, quantity) VALUES ('raw-material', 1, 0, 1, 1, 'R-01', 'R-B1', 7)"
            )

        client = self._client()
        response = client.get("/api/warehouse-transfer-balances?storeId=1&warehouseId=1")
        self.assertEqual(response.status_code, 200, response.get_json())
        loaded = response.get_json()
        self.assertIs(loaded["attributeStockMerged"], False)
        items = loaded["items"]
        self.assertEqual({item["productType"] for item in items}, {"finished-product", "raw-material"})
        finished = next(item for item in items if item["productType"] == "finished-product")
        raw = next(item for item in items if item["productType"] == "raw-material")
        self.assertEqual(
            [(item["variantId"], item["variantName"], item["quantity"]) for item in items
             if item["productType"] == "finished-product"],
            [(9, "属性甲", 10), (10, "属性乙", 7)],
        )
        self.assertEqual(finished["variantName"], "属性甲")
        self.assertEqual(finished["specification"], "型号甲")
        self.assertEqual(finished["unit"], "公斤")
        self.assertEqual(raw["productCode"], "RM-1")

        rejected = client.post("/api/warehouse-transfers", json=self._payload(
            attributeStockMerged=False, items=[{"balanceId": finished["balanceId"], "quantity": 11}],
        ))
        self.assertEqual(rejected.status_code, 400, rejected.get_json())

        response = client.post("/api/warehouse-transfers", json=self._payload(
            attributeStockMerged=False,
            remark="整单调拨说明",
            items=[
                {"balanceId": finished["balanceId"], "quantity": 4, "remark": "首行搬运说明"},
                {"balanceId": raw["balanceId"], "quantity": 2},
            ],
        ))
        self.assertEqual(response.status_code, 201, response.get_json())
        self._audit_saved_transfer(client, response.get_json()["transfer"])
        document = response.get_json()["transfer"]
        self.assertEqual(document["remark"], "整单调拨说明")
        self.assertEqual([line["remark"] for line in document["items"]], ["首行搬运说明", ""])
        result = client.get(f"/api/warehouse-transfers/{document['id']}")
        self.assertEqual(result.status_code, 200, result.get_json())
        persisted_document = result.get_json()["transfer"]
        self.assertEqual(persisted_document["remark"], "整单调拨说明")
        lines = persisted_document["items"]
        self.assertEqual([line["remark"] for line in lines], ["首行搬运说明", ""])
        self.assertEqual(
            [(line["productType"], line["specification"], line["variantName"], line["unit"], line["quantity"]) for line in lines],
            [("finished-product", "型号甲", "属性甲", "公斤", 4), ("raw-material", "型号乙", "", "公斤", 2)],
        )
        with db.get_db() as conn:
            balances = conn.execute(
                "SELECT product_type, warehouse_id, variant_id, quantity "
                "FROM stock_balances ORDER BY product_type, warehouse_id, variant_id"
            ).fetchall()
            self.assertEqual([tuple(row) for row in balances], [
                ("finished-product", 1, 9, 6), ("finished-product", 1, 10, 7), ("finished-product", 2, 9, 6),
                ("raw-material", 1, 0, 5), ("raw-material", 2, 0, 2),
            ])

    def test_legacy_transfer_lines_get_an_empty_remark_after_schema_upgrade(self):
        payload = self._payload(remark="历史单据备注")
        with db.get_db() as conn:
            original, _ = _create_transfer(conn, self.user, payload)
            conn.execute("ALTER TABLE warehouse_transfer_items DROP COLUMN remark")

        with db.get_db() as conn:
            existing, created = _create_transfer(conn, self.user, payload)

        self.assertFalse(created)
        self.assertEqual(existing["id"], original["id"])
        self.assertEqual(existing["remark"], "历史单据备注")
        self.assertEqual(existing["items"][0]["quantity"], 4)
        self.assertEqual(existing["items"][0]["remark"], "")

    def test_merged_stock_moves_net_lot_quantity_and_preserves_actual_allocations_and_cost(self):
        with db.get_db() as conn:
            set_setting(ATTRIBUTE_STOCK_MERGED_KEY, "1", conn=conn)
            conn.execute(
                "UPDATE warehouses SET categories = ? WHERE id = 1",
                (json.dumps([{"id": 17, "name": "调出分类"}]),),
            )
            conn.execute(
                "UPDATE products SET enable_attributes = 1, attribute_combinations = ?, "
                "warehouse_categories = ? WHERE id = 1",
                (json.dumps([
                    {"id": 9, "name": "属性甲", "enabled": True},
                    {"id": 10, "name": "已停用属性", "enabled": False},
                ]), json.dumps({"1": [17]})),
            )
            legacy_id = conn.execute(
                """INSERT INTO stock_balances (
                       product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no, quantity
                   ) VALUES ('finished-product', 1, 9, 1, 1, 'A-01', 'B-1', 9)"""
            ).lastrowid
            conn.execute(
                """INSERT INTO stock_balances (
                       product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no, quantity
                   ) VALUES ('finished-product', 1, 10, 1, 1, 'A-01', 'B-1', -5),
                            ('finished-product', 1, 9, 1, 1, 'A-02', 'B-2', 2)"""
            )
            conn.execute(
                """INSERT INTO stock_movements (
                       movement_type, receipt_type, source_type, source_document_id, source_document_no,
                       product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no,
                       quantity, unit_price, total_amount
                   ) VALUES ('in', 'finished-product', 'stock_inbound', 8, 'RK-8', 'finished-product', 1, 9,
                             1, 1, 'A-01', 'B-1', 9, 8, 72)"""
            )
            conn.execute(
                "INSERT INTO orders (id, title, status, store_id, warehouse_id, order_number) "
                "VALUES (1, '测试销售单', 'pending', 1, 1, 'SO-1')"
            )
            conn.execute("INSERT INTO sales_order_stock (order_id) VALUES (1)")
            conn.execute(
                "INSERT INTO sales_stock_reservations (order_id, product_id, variant_id, store_id, warehouse_id, quantity) "
                "VALUES (1, 1, 0, 1, 1, 3), (1, 1, 9, 1, 1, 1)"
            )

        client = self._client()
        picker_url = "/api/warehouse-transfer-balances?storeId=1&warehouseId=1"
        response = client.get(picker_url)
        self.assertEqual(response.status_code, 200, response.get_json())
        loaded = response.get_json()
        self.assertIs(loaded["attributeStockMerged"], True)
        self.assertEqual(
            [(item["variantId"], item["batchNo"], item["binCode"], item["quantity"]) for item in loaded["items"]],
            [(0, "B-1", "A-01", 14), (0, "B-2", "A-02", 2)],
        )
        balance = loaded["items"][0]
        self.assertEqual(balance["balanceId"], 1)
        self.assertEqual(balance["attributeOptions"], [])
        self.assertEqual(balance["attributeSpecification"], "")
        self.assertEqual((balance["productCode"], balance["modelCode"]), ("P-1", "P-1"))
        self.assertEqual(balance["categoryName"], "调出分类")

        def post(items):
            return client.post("/api/warehouse-transfers", json=self._payload(attributeStockMerged=True, items=items))

        item = {"balanceId": balance["balanceId"], "quantity": 12, "remark": "整批搬运"}
        invalid_attribute = post([{**item, "selectedVariantId": 9}])
        self.assertEqual(invalid_attribute.status_code, 400, invalid_attribute.get_json())
        overdraw = post([{**item, "quantity": 8}, {"balanceId": legacy_id, "quantity": 7}])
        self.assertEqual(overdraw.status_code, 400, overdraw.get_json())
        self.assertIn("超过", overdraw.get_json()["message"])
        reservation_conflict = post([{**item, "quantity": 13}])
        self.assertEqual(reservation_conflict.status_code, 400, reservation_conflict.get_json())
        self.assertIn("销售预占", reservation_conflict.get_json()["message"])

        response = post([item])
        self.assertEqual(response.status_code, 201, response.get_json())
        self._audit_saved_transfer(client, response.get_json()["transfer"])
        transfer_id = response.get_json()["transfer"]["id"]
        response = client.get(f"/api/warehouse-transfers/{transfer_id}")
        self.assertEqual(response.status_code, 200, response.get_json())
        line = response.get_json()["transfer"]["items"][0]
        self.assertEqual((line["variantId"], line["selectedVariantId"]), (0, 0))
        self.assertEqual(line["attributeSpecification"], "")
        self.assertEqual(line["categoryName"], "调出分类")
        self.assertEqual((line["quantity"], line["unitPrice"], line["remark"]), (12, 5.5, "整批搬运"))
        refreshed = client.get(picker_url).get_json()["items"][0]
        self.assertEqual((refreshed["balanceId"], refreshed["quantity"]), (1, 2))

        with db.get_db() as conn:
            balances = conn.execute(
                "SELECT warehouse_id, batch_no, variant_id, quantity FROM stock_balances "
                "ORDER BY warehouse_id, batch_no, variant_id"
            ).fetchall()
            self.assertEqual([tuple(row) for row in balances], [
                (1, "B-1", 0, 0), (1, "B-1", 9, 7), (1, "B-1", 10, -5), (1, "B-2", 9, 2),
                (2, "B-1", 0, 12), (2, "B-1", 9, 2),
            ])
            movements = conn.execute(
                "SELECT movement_type, warehouse_id, variant_id, quantity, unit_price, total_amount, source_item_id "
                "FROM stock_movements WHERE source_type = 'warehouse_transfer' ORDER BY warehouse_id, variant_id"
            ).fetchall()
            self.assertEqual([tuple(row) for row in movements], [
                ("out", 1, 0, 10, 5, 50, line["id"]), ("out", 1, 9, 2, 8, 16, line["id"]),
                ("in", 2, 0, 10, 5, 50, line["id"]), ("in", 2, 9, 2, 8, 16, line["id"]),
            ])

    def test_merged_raw_material_balance_can_be_selected_without_a_shared_physical_row(self):
        with db.get_db() as conn:
            conn.execute(
                "INSERT INTO raw_material_products (id, code, name) VALUES (1, 'RM-1', '原料甲')"
            )
            first_id = conn.execute(
                """INSERT INTO stock_balances (
                       product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no, quantity
                   ) VALUES ('raw-material', 1, 9, 1, 1, 'A-01', 'B-1', 3)"""
            ).lastrowid
            second_id = conn.execute(
                """INSERT INTO stock_balances (
                       product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no, quantity
                   ) VALUES ('raw-material', 1, 10, 1, 1, 'A-01', 'B-1', 4)"""
            ).lastrowid
        client = self._client()
        loaded = client.get("/api/warehouse-transfer-balances?storeId=1&warehouseId=1").get_json()
        raw = [item for item in loaded["items"] if item["productType"] == "raw-material"]
        self.assertEqual([(item["balanceId"], item["variantId"], item["quantity"]) for item in raw], [(first_id, 0, 7)])
        response = client.post("/api/warehouse-transfers", json=self._payload(
            attributeStockMerged=True,
            items=[{"balanceId": second_id, "quantity": 2}, {"balanceId": first_id, "quantity": 4}],
        ))
        self.assertEqual(response.status_code, 201, response.get_json())
        self._audit_saved_transfer(client, response.get_json()["transfer"])
        lines = response.get_json()["transfer"]["items"]
        self.assertEqual([(line["variantId"], line["quantity"]) for line in lines], [(0, 2), (0, 4)])
        with db.get_db() as conn:
            stock = conn.execute(
                "SELECT warehouse_id, variant_id, quantity FROM stock_balances "
                "WHERE product_type = 'raw-material' ORDER BY warehouse_id, variant_id"
            ).fetchall()
            self.assertEqual([tuple(row) for row in stock], [(1, 9, 0), (1, 10, 1), (2, 9, 3), (2, 10, 3)])

    def test_mode_change_rejects_stale_draft_but_keeps_idempotency_and_history(self):
        client = self._client()
        empty_picker_url = "/api/warehouse-transfer-balances?storeId=2&warehouseId=3"
        self.assertEqual(client.get(empty_picker_url).get_json(), {
            "success": True, "attributeStockMerged": True, "items": [],
        })
        payload = self._payload(attributeStockMerged=True)
        response = client.post("/api/warehouse-transfers", json=payload)
        self.assertEqual(response.status_code, 201, response.get_json())
        self._audit_saved_transfer(client, response.get_json()["transfer"])
        transfer_id = response.get_json()["transfer"]["id"]
        with db.get_db() as conn:
            # A document created before shared inventory stopped storing a selected variant.
            conn.execute(
                "UPDATE warehouse_transfer_items SET selected_variant_id = 9, selected_variant_name = '历史属性' "
                "WHERE transfer_id = ?",
                (transfer_id,),
            )
            set_setting(ATTRIBUTE_STOCK_MERGED_KEY, "0", conn=conn)

        self.assertEqual(client.get(empty_picker_url).get_json(), {
            "success": True, "attributeStockMerged": False, "items": [],
        })
        changed = client.post("/api/warehouse-transfers", json={**payload, "requestKey": "stale-draft"})
        self.assertEqual(changed.status_code, 409, changed.get_json())
        self.assertEqual(changed.get_json()["code"], "TRANSFER_STOCK_MODE_CHANGED")
        self.assertIs(changed.get_json()["attributeStockMerged"], False)
        retry = client.post("/api/warehouse-transfers", json=payload)
        self.assertEqual(retry.status_code, 200, retry.get_json())
        self.assertEqual(retry.get_json()["transfer"]["id"], transfer_id)
        self.assertIs(retry.get_json()["created"], False)
        line = client.get(f"/api/warehouse-transfers/{transfer_id}").get_json()["transfer"]["items"][0]
        self.assertEqual((line["variantId"], line["selectedVariantId"], line["attributeSpecification"]), (0, 9, "历史属性"))
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM warehouse_transfers").fetchone()[0], 1)
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM stock_movements WHERE source_type='warehouse_transfer'").fetchone()[0],
                2,
            )

    def test_quantity_at_display_precision_moves_the_actual_balance_without_overdrawing(self):
        with db.get_db() as conn:
            conn.execute("UPDATE stock_balances SET quantity = 0.3 - 0.2 WHERE id = 1")
            actual_quantity = conn.execute("SELECT quantity FROM stock_balances WHERE id = 1").fetchone()[0]
            self.assertLess(actual_quantity, 0.1)
        client = self._client()
        balance = client.get("/api/warehouse-transfer-balances?storeId=1&warehouseId=1").get_json()["items"][0]
        self.assertEqual(balance["quantity"], 0.1)
        response = client.post("/api/warehouse-transfers", json=self._payload(
            attributeStockMerged=True, items=[{"balanceId": balance["balanceId"], "quantity": balance["quantity"]}],
        ))
        self.assertEqual(response.status_code, 201, response.get_json())
        self._audit_saved_transfer(client, response.get_json()["transfer"])
        self.assertEqual(response.get_json()["transfer"]["items"][0]["quantity"], 0.1)
        with db.get_db() as conn:
            remaining = conn.execute("SELECT quantity FROM stock_balances WHERE id = 1").fetchone()[0]
            moved = conn.execute(
                "SELECT quantity FROM stock_movements WHERE source_type = 'warehouse_transfer' AND movement_type = 'out'"
            ).fetchone()[0]
            self.assertEqual((remaining, moved), (0, actual_quantity))

    def test_transfer_document_date_is_used_in_stock_movement_history(self):
        with db.get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            transfer, _ = _create_transfer(conn, self.user, self._payload(documentDate="2026-12-02"))
            self._audit_in_transaction(conn, transfer)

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

    def test_saved_numbering_rule_applies_to_new_transfers_only(self):
        with db.get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            original, _ = _create_transfer(conn, self.user, self._payload())
            self.assertEqual(original["documentNo"], "DBT20261224000001")
            save_document_number_rules(conn, [
                {
                    "type": "warehouse_transfer", "prefix": "CK", "digits": 2,
                    "mode": "total", "dateParts": ["month"],
                },
            ])
            replay, created = _create_transfer(conn, self.user, self._payload())
            self.assertFalse(created)
            self.assertEqual(replay["documentNo"], original["documentNo"])
            new, created = _create_transfer(
                conn, self.user, self._payload(documentDate="2026-12-25", requestKey="count-2"),
            )
            self.assertTrue(created)
            self.assertEqual(new["documentNo"], "CK1202")


if __name__ == "__main__":
    unittest.main()
