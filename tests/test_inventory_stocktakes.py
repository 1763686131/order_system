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
from utils.document_numbers import save_document_number_rules
from utils.permission_catalog import ADMIN_AUDIT_NOTIFICATION_PERMISSIONS, ADMIN_ROUTE_BRANCH_PERMISSIONS
from utils.system_settings import ALLOW_NEGATIVE_STOCK_KEY, ATTRIBUTE_STOCK_MERGED_KEY, set_setting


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
            scope = request.headers.get("Test-Scope")
            if scope in ("warehouse-1", "entry-only"):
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
                        'admin.inventory.stocktake.create', 'admin.inventory.stocktake.edit',
                        'admin.inventory.stocktake.delete',
                        *(['admin.inventory.stocktake.audit', 'admin.inventory.stocktake.reverse_audit'] if scope == "warehouse-1" else []),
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
                "INSERT INTO inventory (product_id, stock, min_stock, max_stock) VALUES (?, ?, 0, 0) "
                "ON CONFLICT(product_id) DO UPDATE SET stock = stock + excluded.stock",
                (product, quantity),
            )

    def _movement(self, movement_type, quantity, *, product=1, variant=0, warehouse=1, store=1, bin_code="", batch_no=""):
        with db.get_db() as conn:
            conn.execute(
                """
                INSERT INTO stock_movements (
                    movement_type, receipt_type, source_type, source_document_id,
                    source_document_no, product_type, product_id, variant_id,
                    warehouse_id, store_id, bin_code, batch_no, quantity, created_at
                ) VALUES (?, 'finished-product', 'test', 900, 'TEST-900',
                    'finished-product', ?, ?, ?, ?, ?, ?, ?, '2026-12-24 10:00:00')
                """,
                (movement_type, product, variant, warehouse, store, bin_code, batch_no, quantity),
            )
            sign = 1 if movement_type == "in" else -1
            conn.execute(
                "UPDATE stock_balances SET quantity = quantity + ? WHERE product_type='finished-product' "
                "AND product_id=? AND variant_id=? AND warehouse_id=? AND store_id=? AND bin_code=? AND batch_no=?",
                (sign * quantity, product, variant, warehouse, store, bin_code, batch_no),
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

    def _seed_raw(self, quantity):
        with db.get_db() as conn:
            db._ensure_raw_material_products_schema(conn)
            unit_id = conn.execute("INSERT INTO units (name) VALUES ('千克')").lastrowid
            conn.execute(
                """
                INSERT INTO raw_material_products (id, code, name, specification, unit_id, warehouse_id, store_ids, enabled)
                VALUES (1, 'RM-001', '原料甲', '粉末', ?, 1, '[1]', 1)
                """,
                (unit_id,),
            )
            conn.execute(
                """
                INSERT INTO stock_balances (product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no, quantity)
                VALUES ('raw-material', 1, 0, 1, 1, 'A-02', 'RM-B1', ?)
                """,
                (quantity,),
            )

    def _options(self, **query):
        return self._options_response(**query)["data"]

    def _options_response(self, **query):
        response = self.client.get("/api/inventory-stocktakes/options", query_string={"storeId": 1, "warehouseId": 1, **query})
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def _set_stock_mode(self, merged):
        with db.get_db() as conn:
            set_setting(ATTRIBUTE_STOCK_MERGED_KEY, "1" if merged else "0", conn=conn)

    def _enable_product_variants(self):
        with db.get_db() as conn:
            conn.execute(
                "UPDATE products SET enable_attributes=1, attribute_combinations=? WHERE id=1",
                ('[{"id": 12, "name": "红色"}, {"id": 13, "name": "蓝色"}]',),
            )

    def _selected_payload(self, *items, request_key="selected-count-1", posted=False):
        return {
            "storeId": 1,
            "warehouseId": 1,
            "documentDate": "2026-12-24",
            "requestKey": request_key,
            "remark": "年末抽盘",
            "items": list(items),
            "postStock": posted,
        }

    def test_picker_includes_real_batch_and_zero_book_catalog_in_same_warehouse(self):
        self._seed_finished(-4, bin_code="A-01", batch_no="FG-B1")
        self._seed_raw(7)
        options = self._options()
        by_product = {(option["productType"], option["productId"], option["batchNo"]): option for option in options}
        finished = by_product[("finished-product", 1, "FG-B1")]
        self.assertEqual((finished["binCode"], finished["bookQuantity"]), ("A-01", -4))
        self.assertIsNotNone(finished["balanceId"])
        zero = by_product[("finished-product", 2, "")]
        self.assertEqual(zero["bookQuantity"], 0)
        self.assertIsNone(zero["balanceId"])
        raw_options = self._options(productType="raw-material", search="RM-B1")
        self.assertEqual(len(raw_options), 1)
        self.assertEqual(
            (raw_options[0]["productName"], raw_options[0]["specification"], raw_options[0]["unit"], raw_options[0]["bookQuantity"]),
            ("原料甲", "粉末", "千克", 7),
        )
        response = self.client.get(
            "/api/inventory-stocktakes/options?storeId=1&warehouseId=2",
            headers={"Test-Scope": "warehouse-1"},
        )
        self.assertEqual(response.status_code, 403)

    def _review(self, record, *, reverse=False):
        action = "un-audit" if reverse else "audit"
        response = self.client.post(
            f"/api/inventory-stocktakes/{record['id']}/{action}",
            json={"version": record["version"]},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["stocktake"]

    def test_selected_save_is_idempotent_and_only_audit_posts_entered_rows(self):
        self._seed_finished(100)
        self._seed_finished(18, product=2)
        self._seed_raw(7)
        by_product = {(option["productType"], option["productId"]): option for option in self._options()}
        payload = self._selected_payload(
            {**by_product["finished-product", 1], "countedQuantity": 97, "remark": "外箱破损"},
            {**by_product["raw-material", 1], "countedQuantity": 0},
        )
        response = self.client.post("/api/inventory-stocktakes", json=payload)
        self.assertEqual(response.status_code, 201, response.get_json())
        draft = response.get_json()["stocktake"]
        self.assertEqual(draft["status"], "draft")
        self.assertEqual(self._balance(), 100)
        self.assertTrue(all(item["appliedDifference"] is None for item in draft["items"]))
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements").fetchone()[0], 0)
        posted = self._review(draft)
        self.assertEqual(posted["status"], "audited")
        self.assertEqual(posted["remark"], "年末抽盘")
        self.assertEqual(
            [(item["productType"], item["snapshotQuantity"], item["countedQuantity"], item["appliedDifference"], item["remark"])
             for item in posted["items"]],
            [("finished-product", 100, 97, -3, "外箱破损"), ("raw-material", 7, 0, -7, "")],
        )
        retry = self.client.post("/api/inventory-stocktakes", json=payload)
        self.assertEqual(retry.status_code, 200, retry.get_json())
        self.assertEqual(retry.get_json()["stocktake"]["id"], posted["id"])
        changed = self.client.post("/api/inventory-stocktakes", json={**payload, "remark": "别的备注"})
        self.assertEqual(changed.status_code, 409, changed.get_json())
        self.assertEqual(changed.get_json()["code"], "STOCKTAKE_REQUEST_KEY_REUSED")
        self.assertEqual(self._balance(), 97)
        self.assertEqual(self._balance(product=2), 18)
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT quantity FROM stock_balances WHERE product_type='raw-material'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements WHERE source_type='stocktake'").fetchone()[0], 2)

    def test_new_stocktakes_respect_saved_numbering_and_retries_keep_original_numbers(self):
        self._seed_finished(10)
        option = next(option for option in self._options() if option["productId"] == 1)
        item = {**option, "countedQuantity": 10}
        original_payload = self._selected_payload(item, posted=False)
        original = self._create(**original_payload)
        self.assertEqual(original["documentNo"], "PD20261224-000001")

        with db.get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            save_document_number_rules(conn, [
                {"type": "inventory_stocktake", "prefix": "PDCK", "digits": 2, "mode": "daily"},
            ])

        retry = self.client.post("/api/inventory-stocktakes", json=original_payload)
        self.assertEqual(retry.status_code, 200, retry.get_json())
        self.assertEqual(retry.get_json()["stocktake"]["documentNo"], original["documentNo"])
        self.assertEqual(self._create(**dict(original_payload, requestKey="count-2"))["documentNo"], "PDCK20261224-01")
        self.assertEqual(self._create(**dict(original_payload, requestKey="count-3"))["documentNo"], "PDCK20261224-02")
        self.assertEqual(
            self._create(**dict(original_payload, requestKey="count-4", documentDate="2026-12-25"))["documentNo"],
            "PDCK20261225-01",
        )

    def test_selected_save_rejects_stale_book_without_saving_any_line(self):
        self._seed_finished(100)
        options = {option["productId"]: option for option in self._options()}
        self._movement("out", 10)
        payload = self._selected_payload(
            {**options[2], "countedQuantity": 5},
            {**options[1], "countedQuantity": 97},
        )
        response = self.client.post("/api/inventory-stocktakes", json=payload)
        self.assertEqual(response.status_code, 409, response.get_json())
        response_body = response.get_json()
        self.assertEqual(response_body["code"], "STOCKTAKE_BOOK_CHANGED")
        self.assertEqual((response_body["productId"], response_body["currentBookQuantity"]), (1, 90))
        self.assertEqual(self.client.get("/api/inventory-stocktakes").get_json()["items"], [])
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements WHERE source_type='stocktake'").fetchone()[0], 0)
            self.assertIsNone(conn.execute("SELECT quantity FROM stock_balances WHERE product_id=2").fetchone())

    def test_entry_only_user_saves_complete_document_then_auditor_posts(self):
        self._seed_finished(10)
        option = next(option for option in self._options() if option["productId"] == 1)
        payload = self._selected_payload({**option, "countedQuantity": 8, "remark": "初盘"}, posted=True)
        headers = {"Test-Scope": "entry-only"}
        denied = self.client.post("/api/inventory-stocktakes", json=payload, headers=headers)
        self.assertEqual(denied.status_code, 409, denied.get_json())
        self.assertEqual(self.client.get("/api/inventory-stocktakes").get_json()["items"], [])

        draft = self.client.post("/api/inventory-stocktakes", json={**payload, "postStock": False}, headers=headers)
        self.assertEqual(draft.status_code, 201, draft.get_json())
        record = draft.get_json()["stocktake"]
        self.assertEqual(record["status"], "draft")
        self.assertEqual(self._balance(), 10)
        summary = self.client.get("/api/inventory-stocktakes", headers=headers).get_json()["items"][0]
        self.assertEqual((summary["itemCount"], summary["countedItemCount"]), (1, 1))
        self.assertEqual(summary["varianceByUnit"], [{"unit": "", "gain": 0, "loss": 2.0}])

        self._movement("in", 3)
        post_data = {
            "version": record["version"],
            "items": [{"itemId": record["items"][0]["id"], "remark": "复核无误"}],
            "postStock": True,
        }
        denied_put = self.client.put(f"/api/inventory-stocktakes/{record['id']}/items", json=post_data, headers=headers)
        self.assertEqual(denied_put.status_code, 409, denied_put.get_json())
        approved = self.client.put(
            f"/api/inventory-stocktakes/{record['id']}/items",
            json={**post_data, "postStock": False}, headers=headers,
        )
        self.assertEqual(approved.status_code, 200, approved.get_json())
        saved = approved.get_json()["stocktake"]
        self.assertEqual(saved["status"], "draft")
        self.assertEqual(self._balance(), 13)
        denied_audit = self.client.post(
            f"/api/inventory-stocktakes/{record['id']}/audit",
            json={"version": saved["version"]}, headers=headers,
        )
        self.assertEqual(denied_audit.status_code, 403, denied_audit.get_json())
        completed = self._review(saved)
        self.assertEqual(completed["status"], "audited")
        self.assertEqual(completed["items"][0]["remark"], "复核无误")
        self.assertEqual(self._balance(), 11)

    def test_overlapping_documents_require_recount_after_first_adjusts_same_stock(self):
        self._seed_finished(10)
        draft = self._create()
        draft = self._save_counts(draft, (draft["items"][0], 8))
        option = next(option for option in self._options() if option["productId"] == 1)
        other = self._create(**self._selected_payload({**option, "countedQuantity": 8}))
        self._review(other)
        result = self.client.post(
            f"/api/inventory-stocktakes/{draft['id']}/audit",
            json={"version": draft["version"]},
        )
        self.assertEqual(result.status_code, 409, result.get_json())
        self.assertEqual(result.get_json()["code"], "STOCKTAKE_ALREADY_ADJUSTED")
        self.assertEqual(self._balance(), 8)
        recount = self.client.put(
            f"/api/inventory-stocktakes/{draft['id']}/items",
            json={
                "items": [{"itemId": draft["items"][0]["id"], "countedQuantity": 8, "bookQuantity": 8, "recount": True}],
                "version": draft["version"],
            },
        )
        self.assertEqual(recount.status_code, 200, recount.get_json())
        audited = self._review(recount.get_json()["stocktake"])
        self.assertEqual(audited["items"][0]["appliedDifference"], 0)
        self.assertEqual(self._balance(), 8)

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

    def test_posted_delete_leaves_inventory_and_source_movements_intact(self):
        self._seed_finished(10)
        option = next(option for option in self._options() if option["productId"] == 1)
        draft = self._create(**self._selected_payload({**option, "countedQuantity": 8, "remark": "外箱破损"}))
        audited = self._review(draft)
        route = f"/api/inventory-stocktakes/{audited['id']}"
        deletion = {"ids": [audited["id"]], "versions": {str(audited["id"]): audited["version"]}}
        for path in (route + "/un-audit", "/api/inventory-stocktakes/bulk-delete"):
            denied = self.client.post(path, json=deletion, headers={"Test-Scope": "entry-only"})
            self.assertEqual(denied.status_code, 403, denied.get_json())
        removed = self.client.post("/api/inventory-stocktakes/bulk-delete", json=deletion)
        self.assertEqual(removed.status_code, 200, removed.get_json())
        self.assertEqual(self._balance(), 8)
        self.assertEqual(self.client.get("/api/inventory-stocktakes").get_json()["items"], [])
        archived = self.client.get(route).get_json()["stocktake"]
        self.assertTrue(archived["isDeleted"])
        self.assertEqual((archived["status"], archived["items"][0]["remark"]), ("audited", "外箱破损"))
        self.assertEqual(
            self.client.post(route + "/un-audit", json={"version": archived["version"]}).status_code, 409
        )
        with db.get_db() as conn:
            movements = conn.execute(
                "SELECT movement_type, source_type, source_document_no, quantity FROM stock_movements"
            ).fetchall()
            self.assertEqual([tuple(m) for m in movements], [("out", "stocktake", audited["documentNo"], 2)])

    def test_reverse_keeps_later_movements_and_delete_does_not_repeat_reversal(self):
        self._seed_finished(10)
        option = next(option for option in self._options() if option["productId"] == 1)
        draft = self._create(**self._selected_payload({**option, "countedQuantity": 8}))
        audited = self._review(draft)
        self._movement("in", 3)
        reversed_record = self._review(audited, reverse=True)
        self.assertEqual(reversed_record["status"], "draft")
        self.assertIsNone(reversed_record["items"][0]["appliedDifference"])
        self.assertEqual(self._balance(), 13)
        self._review(audited, reverse=True)
        self.assertEqual(self._balance(), 13)
        audited_again = self._review(reversed_record)
        self.assertEqual(self._balance(), 11)
        reversed_again = self._review(audited_again, reverse=True)
        removed = self.client.post("/api/inventory-stocktakes/bulk-delete", json={
            "ids": [reversed_again["id"]], "versions": {str(reversed_again["id"]): reversed_again["version"]},
        })
        self.assertEqual(removed.status_code, 200, removed.get_json())
        self.assertEqual(self._balance(), 13)
        with db.get_db() as conn:
            self.assertEqual(conn.execute("SELECT stock FROM inventory WHERE product_id=1").fetchone()[0], 13)
            movements = conn.execute(
                "SELECT movement_type, source_type, quantity, created_at FROM stock_movements WHERE source_document_no=? ORDER BY id",
                (draft["documentNo"],),
            ).fetchall()
            self.assertEqual([tuple(m)[:3] for m in movements], [
                ("out", "stocktake", 2), ("in", "stocktake_reversal", 2),
                ("out", "stocktake", 2), ("in", "stocktake_reversal", 2),
            ])
            self.assertEqual(len({movement["created_at"] for movement in movements}), 4)

    def test_reverse_is_atomic_when_consumed_gain_would_make_a_lot_negative(self):
        with db.get_db() as conn:
            set_setting(ALLOW_NEGATIVE_STOCK_KEY, "0", conn=conn)
        self._seed_finished(10)
        self._seed_finished(10, product=2)
        options = {option["productId"]: option for option in self._options()}
        draft = self._create(**self._selected_payload(
            {**options[1], "countedQuantity": 8},
            {**options[2], "countedQuantity": 14},
        ))
        audited = self._review(draft)
        self._movement("out", 12, product=2)
        response = self.client.post(
            f"/api/inventory-stocktakes/{audited['id']}/un-audit", json={"version": audited["version"]},
        )
        self.assertEqual(response.status_code, 409, response.get_json())
        self.assertEqual((self._balance(1), self._balance(2)), (8, 2))
        with db.get_db() as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM stock_movements WHERE source_type='stocktake_reversal'"
            ).fetchone()[0], 0)
        self.assertEqual(
            self.client.get(f"/api/inventory-stocktakes/{audited['id']}").get_json()["stocktake"]["status"], "audited"
        )

    def test_count_rows_include_product_code_variant_name_and_unit(self):
        self._set_stock_mode(False)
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

    def test_merged_count_uses_one_product_balance_per_lot_and_preserves_later_movements(self):
        self._enable_product_variants()
        self._seed_finished(3, bin_code="A-01", batch_no="B-1")
        self._seed_finished(7, variant=12, bin_code="A-01", batch_no="B-1")
        self._seed_finished(5, variant=13, bin_code="A-01", batch_no="B-1")
        self._seed_finished(2, variant=13, bin_code="A-02", batch_no="B-1")
        options = self._options_response(productType="finished-product")
        self.assertIs(options["attributeStockMerged"], True)
        self.assertIs(self._options_response(productType="raw-material")["attributeStockMerged"], True)
        self.assertEqual(self._options_response(productType="raw-material")["data"], [])
        buckets = [option for option in options["data"] if option["productId"] == 1]
        self.assertEqual(
            [(option["binCode"], option["variantId"], option["bookQuantity"]) for option in buckets],
            [("A-01", 0, 15), ("A-02", 0, 2)],
        )
        self.assertTrue(all(not option["attributeOptions"] for option in buckets))

        include_variant = self.client.post("/api/inventory-stocktakes", json={
            **self._selected_payload({**buckets[0], "selectedVariantId": 12, "countedQuantity": 13}),
            "attributeStockMerged": True,
        })
        self.assertEqual(include_variant.status_code, 409, include_variant.get_json())
        draft = self._create(**{
            **self._selected_payload({**buckets[0], "countedQuantity": 13}, posted=False),
            "attributeStockMerged": True,
        })
        self.assertEqual(draft["items"][0]["snapshotQuantity"], 15)
        self.assertEqual(draft["items"][0]["variantName"], "")

        self._movement("in", 4, variant=12, bin_code="A-01", batch_no="B-1")
        audit = self.client.post(
            f"/api/inventory-stocktakes/{draft['id']}/audit",
            json={"version": draft["version"], "attributeStockMerged": True},
        )
        self.assertEqual(audit.status_code, 200, audit.get_json())
        item = audit.get_json()["stocktake"]["items"][0]
        self.assertEqual((item["variantId"], item["selectedVariantId"], item["appliedDifference"]), (0, 0, -2))
        with db.get_db() as conn:
            balances = conn.execute(
                "SELECT bin_code, variant_id, quantity FROM stock_balances ORDER BY bin_code, variant_id"
            ).fetchall()
            self.assertEqual([tuple(row) for row in balances], [
                ("A-01", 0, 1), ("A-01", 12, 11), ("A-01", 13, 5), ("A-02", 13, 2),
            ])

    def test_split_count_only_adjusts_the_selected_attribute(self):
        self._set_stock_mode(False)
        self._enable_product_variants()
        self._seed_finished(7, variant=12)
        self._seed_finished(5, variant=13)
        options = self._options_response(productType="finished-product")
        self.assertIs(options["attributeStockMerged"], False)
        buckets = [option for option in options["data"] if option["productId"] == 1]
        self.assertEqual(
            [(option["variantId"], option["bookQuantity"], option["variantName"]) for option in buckets],
            [(12, 7, "红色"), (13, 5, "蓝色")],
        )
        draft = self._create(**{
            **self._selected_payload({**buckets[1], "countedQuantity": 4}),
            "attributeStockMerged": False,
        })
        document = self._review(draft)
        self.assertIs(document["documentAttributeStockMerged"], False)
        self.assertEqual((document["items"][0]["variantId"], document["items"][0]["appliedDifference"]), (13, -1))
        with db.get_db() as conn:
            balances = conn.execute("SELECT variant_id, quantity FROM stock_balances ORDER BY variant_id").fetchall()
            self.assertEqual([tuple(row) for row in balances], [(12, 7), (13, 4)])

    def test_mode_change_blocks_stale_create_and_rejects_reinterpreting_saved_counts(self):
        self._seed_finished(10)
        option = self._options()[0]
        payload = self._selected_payload({**option, "countedQuantity": 9}, posted=False)
        draft = self._create(**{**payload, "attributeStockMerged": True})
        self._set_stock_mode(False)

        stale = self.client.post("/api/inventory-stocktakes", json={
            **payload, "requestKey": "stale-form", "attributeStockMerged": True,
        })
        self.assertEqual(stale.status_code, 409, stale.get_json())
        self.assertEqual(stale.get_json()["code"], "STOCKTAKE_MODE_CHANGED")
        self.assertIs(stale.get_json()["attributeStockMerged"], False)

        result = self.client.get(f"/api/inventory-stocktakes/{draft['id']}")
        stored = result.get_json()["stocktake"]
        self.assertIs(stored["attributeStockMerged"], False)
        self.assertIs(stored["documentAttributeStockMerged"], True)
        audit = self.client.post(
            f"/api/inventory-stocktakes/{draft['id']}/audit",
            json={"version": draft["version"], "attributeStockMerged": False},
        )
        self.assertEqual(audit.status_code, 409, audit.get_json())
        self.assertEqual(audit.get_json()["code"], "STOCKTAKE_MODE_CHANGED")
        self.assertEqual(self._balance(), 10)

    def test_old_variant_draft_can_be_completed_under_its_original_scope(self):
        self._set_stock_mode(False)
        self._enable_product_variants()
        self._seed_finished(7, variant=12)
        self._seed_finished(5, variant=13)
        draft = self._create()
        draft = self._save_counts(draft, (draft["items"][0], 6), (draft["items"][1], 5))
        with db.get_db() as conn:
            conn.execute("ALTER TABLE inventory_stocktakes DROP COLUMN attribute_stock_merged")

        self._set_stock_mode(True)
        response = self.client.get(f"/api/inventory-stocktakes/{draft['id']}")
        self.assertEqual(response.status_code, 200, response.get_json())
        historic = response.get_json()["stocktake"]
        self.assertIs(historic["documentAttributeStockMerged"], False)
        self.assertEqual([(i["variantId"], i["snapshotQuantity"]) for i in historic["items"]], [(12, 7), (13, 5)])
        path = f"/api/inventory-stocktakes/{draft['id']}/audit"
        audit = self.client.post(path, json={"version": draft["version"], "attributeStockMerged": True})
        self.assertEqual(audit.status_code, 409, audit.get_json())
        self.assertEqual(audit.get_json()["code"], "STOCKTAKE_MODE_CHANGED")

        self._set_stock_mode(False)
        audit = self.client.post(path, json={"version": draft["version"], "attributeStockMerged": False})
        self.assertEqual(audit.status_code, 200, audit.get_json())
        with db.get_db() as conn:
            balances = conn.execute("SELECT variant_id, quantity FROM stock_balances ORDER BY variant_id").fetchall()
            self.assertEqual([tuple(row) for row in balances], [(12, 6), (13, 5)])

    def test_draft_can_add_finished_and_raw_products_not_in_snapshot(self):
        with db.get_db() as conn:
            db._ensure_raw_material_products_schema(conn)
            conn.execute(
                "INSERT INTO raw_material_products (id, code, name, enabled) VALUES (1, 'RM-001', '原料甲', 1)"
            )
        stocktake = self._create()
        response = self.client.put(
            f"/api/inventory-stocktakes/{stocktake['id']}/items",
            json={
                "version": stocktake["version"],
                "items": [],
                "newItems": [
                    {"productType": "finished-product", "productId": 2, "countedQuantity": 8},
                    {"productType": "raw-material", "productId": 1, "countedQuantity": 12},
                ],
            },
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        saved = response.get_json()["stocktake"]
        self.assertEqual(
            {(item["productType"], item["productId"], item["countedQuantity"]) for item in saved["items"]},
            {("finished-product", 2, 8), ("raw-material", 1, 12)},
        )

        audit = self.client.post(
            f"/api/inventory-stocktakes/{stocktake['id']}/audit",
            json={"version": saved["version"]},
        )
        self.assertEqual(audit.status_code, 200, audit.get_json())
        with db.get_db() as conn:
            quantities = {
                (row["product_type"], row["product_id"]): row["quantity"]
                for row in conn.execute(
                    "SELECT product_type, product_id, quantity FROM stock_balances WHERE product_id IN (1, 2)"
                )
            }
        self.assertEqual(quantities[("finished-product", 2)], 8)
        self.assertEqual(quantities[("raw-material", 1)], 12)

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
