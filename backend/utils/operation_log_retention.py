"""Bounded, background retention for operation audit logs (timestamps are UTC)."""

from datetime import datetime, timedelta, timezone
from threading import Event, Lock, Thread

from flask import request

from utils.db import get_db
from utils.operation_logs import insert_operation_log
from utils.system_settings import get_setting


OPERATION_LOG_RETENTION_KEY = "security.operation_log_retention_days"
RETENTION_DAYS = (30, 90, 180, 365)
CLEANUP_BATCH_SIZE = 1000
CLEANUP_INTERVAL_SECONDS = 3600


def get_operation_log_retention_days(conn):
    value = get_setting(OPERATION_LOG_RETENTION_KEY, "", conn=conn)
    # Missing or unrecognised configuration must never enable deletion.
    return next((days for days in RETENTION_DAYS if value == str(days)), None)


def prune_expired_operation_logs(conn, *, now=None):
    """Delete one batch using the caller's transaction; retain a cleanup record."""
    days = get_operation_log_retention_days(conn)
    if days is None:
        return 0
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    removed = conn.execute(
        """
        DELETE FROM operation_logs WHERE id IN (
            SELECT id FROM operation_logs
            WHERE occurred_at < ?
            ORDER BY occurred_at, id LIMIT ?
        )
        """,
        (cutoff, CLEANUP_BATCH_SIZE),
    ).rowcount
    if removed:
        insert_operation_log(
            conn,
            actor={"display_name": "系统自动清理"},
            module_code="operation_logs",
            action_code="clear",
            target_type="operation_log",
            target_label="自动清理过期日志",
            source_surface="system",
            details={"retentionDays": days, "cutoff": cutoff, "clearedCount": removed},
        )
    return removed


class OperationLogCleanup:
    def __init__(self, app):
        self.app = app
        self._lock = Lock()
        self._wake = Event()
        self._stop = Event()
        self.thread = None

    def start(self):
        with self._lock:
            if self.thread is None:
                self.thread = Thread(target=self._run, name="operation-log-cleanup", daemon=True)
                self.thread.start()

    def wake(self):
        self.start()
        self._wake.set()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def run_once(self):
        with self.app.app_context(), get_db() as conn:
            # Re-read the policy in the same write transaction as deletion. A
            # concurrent save to "none" cannot race with a stale policy read.
            conn.execute("BEGIN IMMEDIATE")
            return prune_expired_operation_logs(conn)

    def _run(self):
        while not self._stop.is_set():
            self._wake.clear()
            try:
                removed = self.run_once()
                # Catch up in short transactions; do not hold a write lock
                # across the complete history or any waiting period.
                delay = 1 if removed == CLEANUP_BATCH_SIZE else CLEANUP_INTERVAL_SECONDS
            except Exception:
                self.app.logger.exception("Failed to clean up expired operation logs")
                delay = 60
            self._wake.wait(delay)


def register_operation_log_cleanup(app):
    cleanup = OperationLogCleanup(app)
    app.extensions["operation_log_cleanup"] = cleanup

    @app.before_request
    def start_operation_log_cleanup():
        # Lazy startup also works with desktop schema initialization and WSGI
        # worker processes. Once started, cleanup runs without further requests.
        if not app.testing and request.path.startswith("/api/"):
            cleanup.start()

    return cleanup
