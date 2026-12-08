from contextlib import contextmanager
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

from flask import Flask, g

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from routes.employees import employees_bp
from routes.export_settings import EXPORT_SCOPES, export_settings_bp, normalize_settings


class ExportSettingsTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        self.conn.execute(
            """
            CREATE TABLE user_export_settings (
                user_id INTEGER NOT NULL,
                scope TEXT NOT NULL,
                settings_json TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, scope)
            )
            """
        )
        patcher = patch("routes.export_settings.get_db", self.get_db)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.user = {
            "id": 51,
            "username": "export-settings-test",
            "canAccessAdmin": True,
            "isSuperAdmin": True,
            "permissions": [],
        }
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="export-settings-test")

        @app.before_request
        def set_current_user():
            g.current_user = self.user

        app.register_blueprint(export_settings_bp)
        app.register_blueprint(employees_bp)
        self.client = app.test_client()

    @contextmanager
    def get_db(self):
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def test_normalize_settings_filters_unknown_keys_and_preserves_order(self):
        settings = normalize_settings("customers", {
            "columnOrder": ["phone", "unknown", "name", "phone"],
            "hiddenKeys": ["name", "unknown"],
        })

        self.assertEqual(settings["columnOrder"][:2], ["phone", "name"])
        self.assertEqual(len(settings["columnOrder"]), len(EXPORT_SCOPES["customers"][1]))
        self.assertEqual(len(set(settings["columnOrder"])), len(settings["columnOrder"]))
        self.assertEqual(settings["hiddenKeys"], ["name"])

    def test_settings_are_saved_by_account_and_scope(self):
        settings = {
            "columnOrder": ["phone", "name"],
            "hiddenKeys": ["address"],
        }
        response = self.client.put(
            "/api/export-settings/customers",
            json={"settings": settings},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["settings"]["columnOrder"][:2], ["phone", "name"])

        saved = self.client.get("/api/export-settings/customers")
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.get_json()["settings"]["hiddenKeys"], ["address"])

        other_scope = self.client.get("/api/export-settings/suppliers")
        self.assertEqual(other_scope.status_code, 200)
        self.assertEqual(other_scope.get_json()["settings"]["hiddenKeys"], [])

        self.user["id"] = 52
        other_account = self.client.get("/api/export-settings/customers")
        self.assertEqual(other_account.status_code, 200)
        self.assertEqual(other_account.get_json()["settings"]["hiddenKeys"], [])

    def test_settings_require_the_scope_permission(self):
        self.user.update(isSuperAdmin=False, permissions=[])

        response = self.client.get("/api/export-settings/customers")

        self.assertEqual(response.status_code, 403)
        self.assertIn("权限", response.get_json()["message"])

    def test_unknown_scope_is_rejected(self):
        response = self.client.get("/api/export-settings/not-a-page")
        self.assertEqual(response.status_code, 404)

    def test_employee_export_returns_only_requested_detail_fields(self):
        self.user["permissions"] = ["admin.employee.detail"]
        employees = [
            {
                "id": 1,
                "employment_status": "active",
                "account_status": "active",
                "user_id": None,
            },
            {
                "id": 2,
                "employment_status": "resigned",
                "account_status": "pending",
                "user_id": None,
            },
        ]
        employee_values = {
            1: {
                "displayName": "测试员工",
                "employeeNo": "E001",
                "username": "",
                "department": "销售部",
                "departmentIds": [3],
                "position": "销售",
                "phone": "18800000000",
                "currentAddress": "北京市朝阳区",
                "employmentStatus": "active",
                "accountStatus": "pending",
            },
            2: {
                "displayName": "离职员工",
                "employeeNo": "E002",
                "username": "",
                "department": "销售部",
                "departmentIds": [3],
                "position": "销售",
                "phone": "18800000001",
                "currentAddress": "北京市海淀区",
                "employmentStatus": "resigned",
                "accountStatus": "pending",
            },
        }

        class EmployeesQuery:
            def fetchall(self):
                return employees

        class EmployeeConnection:
            def execute(self, query):
                self.asserted_query = query
                return EmployeesQuery()

        @contextmanager
        def employee_db():
            yield EmployeeConnection()

        with patch("routes.employees.get_db", employee_db), patch(
            "routes.employees._serialize_employee",
            side_effect=lambda conn, row: employee_values[row["id"]],
        ):
            response = self.client.get(
                "/api/admin/employees/export?fields=%5B%22name%22%2C%22currentAddress%22%5D"
                "&employmentStatus=active"
            )

        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(
            response.get_json()["fields"],
            [
                {"key": "name", "label": "姓名"},
                {"key": "currentAddress", "label": "家庭住址"},
            ],
        )
        self.assertEqual(
            response.get_json()["employees"],
            [{"name": "测试员工", "currentAddress": "北京市朝阳区"}],
        )


if __name__ == "__main__":
    unittest.main()
