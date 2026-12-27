from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from flask import Flask, g, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from routes.directory import directory_bp
from routes.settings import settings_bp, SETTINGS_PERMISSION
from utils import db
from utils.base_schema import initialize_base_schema


SETTINGS_URL = '/api/settings/document-personnel'
OPTIONS_URL = '/api/admin/directory/document-personnel'


class DocumentPersonnelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / 'document-personnel.db'
        flags = {key: False for key, value in vars(db).items()
                 if key.endswith('_schema_ready') and isinstance(value, bool)}
        self.enterContext(patch.multiple(db, DB_PATH=str(path), **flags))
        initialize_base_schema(path)
        with db.get_db() as conn:
            department_ids = {row['name']: row['id'] for row in conn.execute('SELECT id, name FROM departments')}
            self.sales = department_ids['销售部']
            self.finance = department_ids['财务部']
            conn.executemany('INSERT INTO departments (id, name, status) VALUES (?, ?, ?)', [
                (103, '停用部门', 'disabled'), (104, '空部门', 'active'),
            ])
            conn.executemany(
                'INSERT INTO employees (id, employee_no, display_name, department_id, employment_status) VALUES (?, ?, ?, ?, ?)',
                [(1, 'E01', '销售员工', self.sales, 'active'), (2, 'E02', '财务员工', self.finance, 'active'),
                 (3, 'E03', '兼任员工', self.sales, 'probation'), (4, 'E04', '无部门员工', None, 'leave'),
                 (5, 'E05', '已离职员工', self.sales, 'resigned'), (6, 'E06', '仅关联员工', None, 'active')],
            )
            conn.executemany(
                'INSERT INTO employee_departments (employee_id, department_id, is_primary) VALUES (?, ?, ?)',
                [(3, self.sales, 1), (3, self.finance, 0), (6, self.finance, 1)],
            )

        app = Flask(__name__)
        app.testing = True

        @app.before_request
        def set_user():
            scope = request.headers.get('Test-Scope', 'settings')
            g.current_user = None if scope == 'anonymous' else {
                'id': 1, 'canAccessAdmin': scope != 'touch', 'isSuperAdmin': False,
                'permissions': {
                    'settings': [SETTINGS_PERMISSION, 'admin.system.settings.personnel.edit'],
                    'settings-reader': [SETTINGS_PERMISSION],
                }.get(scope, []),
            }

        app.register_blueprint(settings_bp)
        app.register_blueprint(directory_bp)
        self.client = app.test_client()

    def options(self, role):
        response = self.client.get(OPTIONS_URL, query_string={'role': role}, headers={'Test-Scope': 'order'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        employees = response.json['employees']
        self.assertTrue(all(set(employee) == {'id', 'displayName'} for employee in employees))
        return {employee['id'] for employee in employees}

    def save(self, **data):
        response = self.client.put(SETTINGS_URL, json=data)
        self.assertEqual(response.status_code, 200, response.json)
        self.assertTrue(response.json['message'])
        return response.json['data']

    def test_defaults_and_role_specific_candidates(self):
        response = self.client.get(SETTINGS_URL)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertIsNone(response.json['data']['salesDepartmentId'])
        self.assertIsNone(response.json['data']['purchaseDepartmentId'])
        active_ids = {row['id'] for row in response.json['data']['departments']}
        self.assertTrue({self.sales, self.finance, 104} <= active_ids)
        self.assertNotIn(103, active_ids)
        self.assertEqual(self.options('sales'), {1, 2, 3, 4, 6})
        self.assertEqual(self.options('purchase'), {1, 2, 3, 4, 6})

        self.save(salesDepartmentId=self.finance, purchaseDepartmentId=self.sales)
        self.assertEqual(self.options('sales'), {2, 3, 6})
        self.assertEqual(self.options('purchase'), {1, 3})
        self.save(purchaseDepartmentId=None)
        self.assertEqual(self.options('purchase'), {1, 2, 3, 4, 6})
        self.assertEqual(self.options('sales'), {2, 3, 6})

    def test_empty_disabled_and_deleted_departments_do_not_expand_candidates(self):
        self.save(salesDepartmentId=104, purchaseDepartmentId=self.finance)
        self.assertEqual(self.options('sales'), set())
        with db.get_db() as conn:
            conn.execute("UPDATE departments SET status = 'disabled' WHERE id = ?", (self.finance,))
            conn.execute('DELETE FROM departments WHERE id = 104')
        self.assertEqual(self.options('purchase'), set())
        self.assertEqual(self.options('sales'), set())
        self.assertEqual(self.save(salesDepartmentId=None)['purchaseDepartmentId'], self.finance)
        self.assertEqual(self.options('sales'), {1, 2, 3, 4, 6})

    def test_permissions_and_invalid_update_leave_settings_unchanged(self):
        self.save(salesDepartmentId=self.sales)
        headers = {'Test-Scope': 'settings-reader'}
        self.assertEqual(self.client.get(SETTINGS_URL, headers=headers).status_code, 200)
        self.assertEqual(self.client.put(SETTINGS_URL, headers=headers, json={'salesDepartmentId': self.finance}).status_code, 403)
        for scope, code in [('anonymous', 401), ('touch', 403), ('order', 403)]:
            headers = {'Test-Scope': scope}
            self.assertEqual(self.client.get(SETTINGS_URL, headers=headers).status_code, code)
            self.assertEqual(self.client.put(SETTINGS_URL, headers=headers, json={'salesDepartmentId': self.finance}).status_code, code)
            if scope != 'order':
                self.assertEqual(self.client.get(OPTIONS_URL + '?role=sales', headers=headers).status_code, code)
        for invalid in ({}, {'salesDepartmentId': self.finance, 'purchaseDepartmentId': 103},
                        {'salesDepartmentId': True}, {'salesDepartmentId': '2'}, {'salesDepartmentId': 99}, {'other': 1}):
            self.assertEqual(self.client.put(SETTINGS_URL, json=invalid).status_code, 400)
        self.assertEqual(self.client.get(OPTIONS_URL + '?role=other').status_code, 400)
        self.assertEqual(self.client.get(OPTIONS_URL).status_code, 400)
        self.assertEqual(self.options('sales'), {1, 3})
        self.assertIsNone(self.client.get(SETTINGS_URL).json['data']['purchaseDepartmentId'])


if __name__ == '__main__':
    unittest.main()
