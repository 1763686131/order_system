from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from flask import Flask, g, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from routes.operation_logs import operation_logs_bp
from routes.settings import SETTINGS_PERMISSION, settings_bp
from utils import db
from utils.base_schema import initialize_base_schema
from utils import operation_log_retention as retention
from utils.operation_logs import register_operation_logging
from utils.system_settings import set_setting


SETTINGS_URL = '/api/settings/security'
LOGS_URL = '/api/admin/operation-logs'
NOW = datetime(2026, 12, 16, 4, 30, tzinfo=timezone.utc)


class OperationLogRetentionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / 'operation-logs.db'
        flags = {key: False for key, value in vars(db).items()
                 if key.endswith('_schema_ready') and isinstance(value, bool)}
        self.enterContext(patch.multiple(db, DB_PATH=str(path), **flags))
        initialize_base_schema(path)
        with db.get_db():
            pass
        self.app = Flask(__name__)
        self.app.testing = True

        @self.app.before_request
        def set_user():
            scope = request.headers.get('Test-Scope', 'settings')
            g.current_user = None if scope == 'anonymous' else {
                'id': 1, 'canAccessAdmin': scope != 'touch', 'isSuperAdmin': False,
                'permissions': {
                    'settings': [SETTINGS_PERMISSION, 'admin.operation_log.read', 'admin.system.settings.security.edit'],
                    'settings-reader': [SETTINGS_PERMISSION],
                    'log-reader': ['admin.operation_log.read'],
                    'log-clearer': ['admin.operation_log.clear'],
                }.get(scope, []),
            }

        self.app.register_blueprint(settings_bp)
        self.app.register_blueprint(operation_logs_bp)
        self.client = self.app.test_client()

    def seed_logs(self, times):
        with db.get_db() as conn:
            conn.executemany(
                '''INSERT INTO operation_logs
                   (occurred_at, module_code, module_name, action_code, action_name, target_id)
                   VALUES (?, 'sales_orders', '销售订单', 'create', '新增', ?)''',
                [(time.strftime('%Y-%m-%d %H:%M:%S'), str(index)) for index, time in enumerate(times)],
            )

    def set_days(self, days):
        with db.get_db() as conn:
            set_setting(retention.OPERATION_LOG_RETENTION_KEY, days, conn=conn)

    def prune(self):
        with db.get_db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            return retention.prune_expired_operation_logs(conn, now=NOW)

    def test_default_and_all_options_persist_without_clearing_on_read(self):
        self.seed_logs([NOW - timedelta(days=1000)])
        response = self.client.get(SETTINGS_URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertIsNone(response.json['data']['operationLogRetentionDays'])
        self.assertEqual(self.prune(), 0)
        for days in (30, 90, 180, 365, None):
            with self.subTest(days=days):
                response = self.client.put(SETTINGS_URL, json={'operationLogRetentionDays': days})
                self.assertEqual(response.status_code, 200, response.json)
                self.assertTrue(response.json['message'])
                self.assertEqual(self.app.test_client().get(SETTINGS_URL).json['data']['operationLogRetentionDays'], days)
        self.assertEqual(self.prune(), 0)
        self.assertEqual(self.client.get(LOGS_URL).json['total'], 1)

    def test_expiry_boundary_uses_log_time_and_preserves_recent_and_future_logs(self):
        for days in retention.RETENTION_DAYS:
            with self.subTest(days=days):
                with db.get_db() as conn:
                    conn.execute('DELETE FROM operation_logs')
                self.set_days(days)
                cutoff = NOW - timedelta(days=days)
                self.seed_logs([cutoff - timedelta(seconds=1), cutoff,
                                cutoff + timedelta(seconds=1), NOW, NOW + timedelta(days=1)])
                self.assertEqual(self.prune(), 1)
                self.assertEqual(self.prune(), 0)
                with db.get_db() as conn:
                    rows = conn.execute('SELECT * FROM operation_logs ORDER BY id').fetchall()
                self.assertEqual([row['target_id'] for row in rows[:-1]], ['1', '2', '3', '4'])
                self.assertEqual(rows[-1]['source_surface'], 'system')
                self.assertEqual(rows[-1]['actor_display_name'], '系统自动清理')
                details = json.loads(rows[-1]['details_json'])
                self.assertEqual(details['retentionDays'], days)
                self.assertEqual(details['clearedCount'], 1)

    def test_batch_limit_invalid_storage_and_disabling_prevent_further_deletion(self):
        self.seed_logs([NOW - timedelta(days=1000)] * (retention.CLEANUP_BATCH_SIZE + 3))
        self.set_days('unexpected-value')
        self.assertEqual(self.prune(), 0)
        self.set_days(90)
        self.assertEqual(self.prune(), retention.CLEANUP_BATCH_SIZE)
        self.set_days(None)
        self.assertEqual(self.prune(), 0)
        self.set_days(365)
        self.assertEqual(self.prune(), 3)
        self.assertEqual(self.prune(), 0)
        self.assertEqual(self.client.get(LOGS_URL).json['total'], 2)

    def test_invalid_updates_and_permissions_cannot_change_the_policy(self):
        self.set_days(180)
        headers = {'Test-Scope': 'settings-reader'}
        self.assertEqual(self.client.get(SETTINGS_URL, headers=headers).status_code, 200)
        self.assertEqual(self.client.put(SETTINGS_URL, headers=headers, json={'operationLogRetentionDays': None}).status_code, 403)
        invalid = [None, [], {}, {'unknown': 90}, {'operationLogRetentionDays': 90, 'unknown': 0}]
        invalid += [{'operationLogRetentionDays': value} for value in (True, False, 0, 1, 29, 31, 89, 366, -90, 90.0, '30', '90', '无')]
        for payload in invalid:
            with self.subTest(payload=payload):
                self.assertEqual(self.client.put(SETTINGS_URL, json=payload).status_code, 400)
        for scope, status in [('anonymous', 401), ('touch', 403), ('log-reader', 403), ('log-clearer', 403)]:
            with self.subTest(scope=scope):
                headers = {'Test-Scope': scope}
                self.assertEqual(self.client.get(SETTINGS_URL, headers=headers).status_code, status)
                self.assertEqual(self.client.put(SETTINGS_URL, headers=headers, json={'operationLogRetentionDays': None}).status_code, status)
        self.assertEqual(self.client.get(SETTINGS_URL).json['data']['operationLogRetentionDays'], 180)

    def test_cleanup_failure_rolls_back_deletion_and_can_be_retried(self):
        self.seed_logs([NOW - timedelta(days=1000)])
        self.set_days(90)
        with patch.object(retention, 'insert_operation_log', side_effect=RuntimeError('audit unavailable')):
            with self.assertRaisesRegex(RuntimeError, 'audit unavailable'):
                self.prune()
        self.assertEqual(self.client.get(LOGS_URL).json['total'], 1)
        self.assertEqual(self.prune(), 1)
        self.assertEqual(self.client.get(LOGS_URL).json['items'][0]['targetLabel'], '自动清理过期日志')

    def test_policy_updates_are_audited(self):
        register_operation_logging(self.app)
        self.client.put(SETTINGS_URL, json={'operationLogRetentionDays': 90})
        self.client.get(SETTINGS_URL)
        with db.get_db() as conn:
            rows = conn.execute('SELECT * FROM operation_logs').fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['module_code'], 'account_security')
        self.assertEqual(rows[0]['action_code'], 'update')

    def test_worker_cleans_in_background_and_can_be_woken_after_policy_changes(self):
        self.seed_logs([datetime.now(timezone.utc) - timedelta(days=1000)])
        worker = retention.register_operation_log_cleanup(self.app)
        completed = Event()
        counts = []
        run_once = worker.run_once

        def observe():
            counts.append(run_once())
            completed.set()
            return counts[-1]

        worker.run_once = observe
        try:
            worker.start()
            self.assertTrue(completed.wait(5), 'Disabled policy was not checked')
            self.assertEqual(counts, [0])
            completed.clear()
            self.set_days(90)
            worker.wake()
            self.assertTrue(completed.wait(5), 'Background cleanup did not wake without a request')
            self.assertEqual(counts[-1], 1)
            self.assertEqual(self.client.get(LOGS_URL).json['items'][0]['targetLabel'], '自动清理过期日志')
        finally:
            worker.stop()
            worker.thread.join(timeout=5)
        self.assertFalse(worker.thread.is_alive())


if __name__ == '__main__':
    unittest.main()
