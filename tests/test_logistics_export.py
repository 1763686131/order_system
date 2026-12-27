from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.logistics_shipments import logistics_shipments_bp
from utils import db
from utils.logistics_export import (
    DEFAULT_EXPORT_SETTINGS,
    EXPORT_COLUMNS,
    TEMPLATE_PATH,
    build_logistics_workbook,
    normalize_export_settings,
)
from utils.permission_catalog import ADMIN_ROUTE_BRANCH_PERMISSIONS


NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _cell_text(cell):
    if cell.get("t") == "inlineStr":
        return "".join(node.text or "" for node in cell.findall(".//m:t", NS))
    return cell.findtext("m:v", default="", namespaces=NS)


class LogisticsExportTests(unittest.TestCase):
    def test_settings_are_limited_to_supported_fields_and_leave_one_visible(self):
        normalized = normalize_export_settings({
            "columnOrder": ["customer", "unknown", "customer"],
            "hiddenKeys": [key for key, _ in EXPORT_COLUMNS],
            "goodsNameMode": "first",
            "addressLength": "6",
        })

        self.assertEqual(normalized["columnOrder"][0], "customer")
        self.assertEqual(len(normalized["columnOrder"]), len(EXPORT_COLUMNS))
        self.assertLess(len(normalized["hiddenKeys"]), len(EXPORT_COLUMNS))
        self.assertEqual(normalized["goodsNameMode"], "first")
        self.assertEqual(normalized["addressLength"], 6)

    def test_workbook_preserves_template_and_aggregates_shipment_rows(self):
        settings = normalize_export_settings({
            **DEFAULT_EXPORT_SETTINGS,
            "hiddenKeys": ["remark"],
            "addressLength": 6,
        })
        order = {
            "date": "2026-12-08",
            "shipped_date": "2026-12-07",
            "order_client": "Sample customer",
            "order_goods": json.dumps([
                {"goods_name": "Resin", "quantity": 1200},
                {"goods_name": "Hardener", "quantity": 300},
            ]),
            "receiver_address": "Zhejiang Hangzhou sample address",
            "shipping_method": 3,
            "logistics_no": "浙ABC123",
            "freight_costs": json.dumps([
                {"type": "freight", "note": "运费", "amount": 780},
                {"type": "other", "note": "装卸费", "amount": 100},
            ]),
            "receipt_img_url": "/receipt.jpg",
            "remark": "sample remark",
        }
        output = build_logistics_workbook(
            [order], settings, "Sample author", "2026年12月7日-2026年12月8日"
        )

        with ZipFile(output) as archive, ZipFile(TEMPLATE_PATH) as template:
            sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            original = ET.fromstring(template.read("xl/worksheets/sheet1.xml"))
            rows = {
                int(row.get("r")): row
                for row in sheet.findall(".//m:sheetData/m:row", NS)
            }
            cells = {
                cell.get("r"): cell
                for row in sheet.findall(".//m:sheetData/m:row", NS)
                for cell in row.findall("m:c", NS)
            }
            columns = sheet.findall(".//m:cols/m:col", NS)

            self.assertEqual(_cell_text(cells["A1"]), "运费记录单")
            self.assertEqual(_cell_text(cells["B2"]), "制单人：  Sample author")
            self.assertEqual(
                _cell_text(cells["G2"]), "日期：2026年12月7日-2026年12月8日    共 1 单"
            )
            self.assertEqual(_cell_text(cells["C3"]), "订单日期")
            self.assertEqual(_cell_text(cells["D3"]), "客户名称")
            self.assertEqual(_cell_text(cells["E3"]), "物品名称")
            self.assertEqual(_cell_text(cells["F4"]), "1500")
            self.assertEqual(_cell_text(cells["G4"]), "Zhejia")
            self.assertEqual(_cell_text(cells["E4"]), "Resin、Hardener")
            self.assertEqual(_cell_text(cells["J4"]), "780")
            self.assertEqual(_cell_text(cells["I5"]), "装卸费")
            self.assertEqual(_cell_text(cells["J5"]), "100")
            self.assertEqual(_cell_text(cells["H5"]), "")
            self.assertEqual(_cell_text(cells["I4"]), "浙ABC123")
            self.assertEqual(_cell_text(cells["H4"]), "专车")
            self.assertEqual(_cell_text(cells["L4"]), "")
            self.assertEqual(columns[11].get("hidden"), "1")
            self.assertEqual(columns[1].get("width"), columns[2].get("width"))
            self.assertEqual(cells["B4"].get("s"), cells["C4"].get("s"))
            self.assertEqual(
                ET.tostring(sheet.find("m:pageMargins", NS)),
                ET.tostring(original.find("m:pageMargins", NS)),
            )
            self.assertEqual(
                ET.tostring(sheet.find("m:pageSetup", NS)),
                ET.tostring(original.find("m:pageSetup", NS)),
            )
            self.assertNotIn(b"sample remark", archive.read("xl/worksheets/sheet1.xml"))
            self.assertIn("运费记录单".encode("utf-8"), archive.read("xl/worksheets/sheet1.xml"))
            self.assertNotIn(b"Sample customer", archive.read("xl/sharedStrings.xml"))
            self.assertGreaterEqual(len(rows), 27)


class LogisticsExportSettingsApiTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        with patch.object(db, "_export_templates_schema_ready", False):
            db._ensure_export_templates_schema(self.conn)
        self.conn.executescript("""
            CREATE TABLE logistics_export_settings (
                user_id INTEGER PRIMARY KEY, settings_json TEXT NOT NULL, updated_at TEXT
            );
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY, type INTEGER, store_id INTEGER, date TEXT,
                shipped_date TEXT, order_client TEXT, order_goods TEXT,
                goods_name TEXT, goods_weight TEXT, receiver_address TEXT,
                shipping_method INTEGER, shipping_custom TEXT, logistics_no TEXT,
                freight_costs TEXT, receipt_img_url TEXT, remark TEXT
            );
            CREATE TABLE logistics_shipments (
                id INTEGER PRIMARY KEY, store_id INTEGER, created_at TEXT,
                shipment_no TEXT, sender_name TEXT, receiver_address TEXT,
                goods_description TEXT, remark TEXT, shipping_method INTEGER,
                shipping_custom TEXT, carrier_name TEXT, tracking_number TEXT,
                freight_costs TEXT, receipt_img_url TEXT
            );
            INSERT INTO orders VALUES (
                21, 1, 1, '2026-12-08', '2026-12-08', 'Sample customer',
                '[{"goods_name":"Resin","quantity":1200}]', 'Resin', '1200kg',
                'Sample address', 3, '', '浙ABC123',
                '[{"type":"freight","note":"运费","amount":780}]',
                '/receipt.jpg', 'Sample note'
            );
        """)
        patcher = patch("routes.logistics_shipments.get_db", self.get_db)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.user = {
            "id": 51,
            "username": "sample",
            "displayName": "Sample author",
            "canAccessAdmin": True,
            "isSuperAdmin": True,
            "allStores": True,
            "permissions": [
                ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["logistics"],
                "touch.order.read",
            ],
        }
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="logistics-export-test")

        @app.before_request
        def set_current_user():
            g.current_user = self.user

        app.register_blueprint(logistics_shipments_bp)
        self.client = app.test_client()

    @contextmanager
    def get_db(self):
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def test_export_requires_action_permission(self):
        self.user.update(isSuperAdmin=False, permissions=[
            ADMIN_ROUTE_BRANCH_PERMISSIONS['sales']['logistics'], 'touch.order.read',
        ])
        self.assertEqual(self.client.get('/api/logistics-shipments/export-settings').status_code, 403)
        self.assertEqual(self.client.post('/api/logistics-shipments/export', json={}).status_code, 403)
        self.user['permissions'] = [
            ADMIN_ROUTE_BRANCH_PERMISSIONS['sales']['logistics'], 'admin.sales.logistics.export',
        ]
        response = self.client.get('/api/logistics-shipments/export-settings')
        self.assertEqual(response.status_code, 200, response.get_json())

    def test_settings_are_saved_for_current_account_only(self):
        settings = {
            **DEFAULT_EXPORT_SETTINGS,
            "goodsNameMode": "first",
            "addressLength": 6,
        }
        response = self.client.put(
            "/api/logistics-shipments/export-settings",
            json={"settings": settings},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["settings"]["goodsNameMode"], "first")

        self.user["id"] = 52
        other_account = self.client.get("/api/logistics-shipments/export-settings")
        self.assertEqual(other_account.get_json()["settings"]["goodsNameMode"], "all")

    def test_export_loads_records_by_scoped_ids_and_returns_workbook(self):
        response = self.client.post("/api/logistics-shipments/export", json={
            "records": [{"type": "order", "id": 21}],
            "settings": DEFAULT_EXPORT_SETTINGS,
            "dateRange": "2026年12月8日",
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(
            response.mimetype,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        with ZipFile(BytesIO(response.data)) as archive:
            sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            cells = {
                cell.get("r"): cell
                for cell in sheet.findall(".//m:sheetData/m:row/m:c", NS)
            }
            self.assertEqual(_cell_text(cells["A4"]), "1")
            self.assertEqual(_cell_text(cells["D4"]), "Sample customer")
            self.assertEqual(_cell_text(cells["E4"]), "Resin")


if __name__ == "__main__":
    unittest.main()
