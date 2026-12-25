import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.warehouse_transfers import _create_transfer, _ensure_schema, warehouse_transfers_bp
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

    def test_transfer_balance_picker_returns_both_product_types_with_specs_and_units(self):
        with db.get_db() as conn:
            db._ensure_raw_material_products_schema(conn)
            unit_id = conn.execute("INSERT INTO units (name) VALUES ('公斤')").lastrowid
            conn.execute(
                "UPDATE products SET unit_id=?, specification='型号甲', enable_attributes=1, "
                "attribute_combinations='[{\"id\": 9, \"name\": \"属性甲\"}]' WHERE id=1",
                (unit_id,),
            )
            conn.execute(
                "UPDATE stock_balances SET variant_id=9 WHERE product_type='finished-product' AND product_id=1"
            )
            conn.execute(
                "UPDATE stock_movements SET variant_id=9 WHERE product_type='finished-product' AND product_id=1"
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

        app = Flask(__name__)
        app.testing = True

        @app.before_request
        def set_user():
            g.current_user = {
                "id": 1, "displayName": "管理员", "username": "admin",
                "canAccessAdmin": True, "isSuperAdmin": True,
            }

        app.register_blueprint(warehouse_transfers_bp)
        client = app.test_client()
        response = client.get("/api/warehouse-transfer-balances?storeId=1&warehouseId=1")
        self.assertEqual(response.status_code, 200, response.get_json())
        items = response.get_json()["items"]
        self.assertEqual({item["productType"] for item in items}, {"finished-product", "raw-material"})
        finished = next(item for item in items if item["productType"] == "finished-product")
        raw = next(item for item in items if item["productType"] == "raw-material")
        self.assertEqual(finished["variantName"], "属性甲")
        self.assertEqual(finished["specification"], "型号甲")
        self.assertEqual(finished["unit"], "公斤")
        self.assertEqual(raw["productCode"], "RM-1")

        response = client.post("/api/warehouse-transfers", json=self._payload(
            remark="整单调拨说明",
            items=[
                {"balanceId": finished["balanceId"], "quantity": 4, "remark": "首行搬运说明"},
                {"balanceId": raw["balanceId"], "quantity": 2},
            ],
        ))
        self.assertEqual(response.status_code, 201, response.get_json())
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
                "SELECT product_type, warehouse_id, quantity FROM stock_balances ORDER BY product_type, warehouse_id"
            ).fetchall()
            self.assertEqual([tuple(row) for row in balances], [
                ("finished-product", 1, 6), ("finished-product", 2, 6),
                ("raw-material", 1, 5), ("raw-material", 2, 2),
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

    def test_merged_stock_keeps_selected_attribute_on_document_and_moves_shared_inventory(self):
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

        app = Flask(__name__)
        app.testing = True

        @app.before_request
        def set_user():
            g.current_user = {"id": 1, "isSuperAdmin": True, "canAccessAdmin": True}

        app.register_blueprint(warehouse_transfers_bp)
        client = app.test_client()
        response = client.get("/api/warehouse-transfer-balances?storeId=1&warehouseId=1")
        self.assertEqual(response.status_code, 200, response.get_json())
        balance = response.get_json()["items"][0]
        self.assertEqual(balance["variantId"], 0)
        self.assertEqual(balance["attributeOptions"], [{"variantId": 9, "name": "属性甲"}])
        self.assertEqual((balance["productCode"], balance["modelCode"]), ("P-1", "P-1"))
        self.assertEqual(balance["categoryName"], "调出分类")

        item = {"balanceId": balance["balanceId"], "quantity": 4}
        rejected = client.post("/api/warehouse-transfers", json=self._payload(items=[
            {**item, "selectedVariantId": 10},
        ]))
        self.assertEqual(rejected.status_code, 400, rejected.get_json())

        response = client.post("/api/warehouse-transfers", json=self._payload(items=[
            {**item, "selectedVariantId": 9},
        ]))
        self.assertEqual(response.status_code, 201, response.get_json())
        transfer_id = response.get_json()["transfer"]["id"]
        response = client.get(f"/api/warehouse-transfers/{transfer_id}")
        self.assertEqual(response.status_code, 200, response.get_json())
        line = response.get_json()["transfer"]["items"][0]
        self.assertEqual((line["variantId"], line["selectedVariantId"]), (0, 9))
        self.assertEqual((line["attributeSpecification"], line["variantName"]), ("属性甲", "属性甲"))
        self.assertEqual(line["categoryName"], "调出分类")

        with db.get_db() as conn:
            balances = conn.execute(
                "SELECT warehouse_id, variant_id, quantity FROM stock_balances ORDER BY warehouse_id"
            ).fetchall()
            self.assertEqual([tuple(row) for row in balances], [(1, 0, 6), (2, 0, 6)])
            movements = conn.execute(
                "SELECT movement_type, warehouse_id, variant_id, quantity FROM stock_movements "
                "WHERE source_type = 'warehouse_transfer' ORDER BY warehouse_id"
            ).fetchall()
            self.assertEqual([tuple(row) for row in movements], [("out", 1, 0, 4), ("in", 2, 0, 4)])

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
