"""Periodic, consistent snapshots of the application's SQLite database."""

import os
import re
import sqlite3
import tempfile
import time
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from threading import Event, Lock, Thread

from flask import request

from utils.db import DB_PATH, get_db
from utils.system_settings import (
    DATABASE_BACKUP_INTERVAL_KEY,
    DATABASE_BACKUP_PATH_KEY,
    DEFAULT_DATABASE_BACKUP_PATH,
    get_database_backup_interval_days,
    get_setting,
)


BACKUP_FILENAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}-\d{2}-order_system\.db$")
CHECK_INTERVAL_SECONDS = 3600
RETRY_INTERVAL_SECONDS = 60


@contextmanager
def _database_backup_lock(lock_path):
    """Acquire a non-blocking inter-process lock on the source database path."""
    with open(lock_path, "a+b") as lock_file:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"\0")
                lock_file.flush()
            lock_file.seek(0)
            try:
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                yield False
                return
            try:
                yield True
            finally:
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            return

        import fcntl

        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


class DatabaseBackup:
    def __init__(self, app):
        self.app = app
        self._lock = Lock()
        self._run_lock = Lock()
        self._wake = Event()
        self._stop = Event()
        self.thread = None

    def start(self):
        with self._lock:
            if self.thread is None:
                self.thread = Thread(target=self._run, name="database-backup", daemon=True)
                self.thread.start()

    def wake(self):
        self.start()
        self._wake.set()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def run_once(self, *, now=None):
        """Create one atomic snapshot when the configured interval has elapsed."""
        with self._run_lock:
            source_path = Path(DB_PATH)
            if not source_path.is_file():
                return False

            lock_path = source_path.with_name(source_path.name + ".backup.lock")
            with _database_backup_lock(lock_path) as acquired:
                if not acquired:
                    return False
                return self._run_once_locked(source_path, now=now)

    def _run_once_locked(self, source_path, *, now):
        with self.app.app_context(), get_db() as conn:
            interval_days = get_database_backup_interval_days(conn)
            if interval_days is None:
                return False
            configured_path = get_setting(
                DATABASE_BACKUP_PATH_KEY,
                DEFAULT_DATABASE_BACKUP_PATH,
                conn=conn,
            ).strip()

        backup_directory = Path(
            os.path.abspath(
                os.path.expanduser(configured_path or DEFAULT_DATABASE_BACKUP_PATH)
            )
        )
        backup_directory.mkdir(parents=True, exist_ok=True)

        last_backup_at = self._latest_backup_time(backup_directory)
        now_timestamp = time.time() if now is None else now.timestamp()
        if last_backup_at is not None and now_timestamp - last_backup_at < interval_days * 86400:
            return False

        timestamp = now or datetime.now()
        backup_path = backup_directory / timestamp.strftime("%Y-%m-%d %H-%M-order_system.db")
        temporary_path = None
        reserved_backup = False
        published = False
        try:
            temporary_fd, temporary_name = tempfile.mkstemp(
                prefix=".order_system_backup-",
                suffix=".tmp",
                dir=backup_directory,
            )
            temporary_path = Path(temporary_name)
            os.close(temporary_fd)

            with closing(sqlite3.connect(str(source_path), timeout=30)) as source:
                with closing(sqlite3.connect(str(temporary_path), timeout=30)) as target:
                    source.backup(target)
                    target.commit()

            temporary_status = temporary_path.stat(follow_symlinks=False)
            if not temporary_path.is_file() or temporary_status.st_size <= 0:
                raise RuntimeError("SQLite produced an empty database backup")

            # Keep the file age aligned with the timestamp in its name. This
            # also makes `run_once(now=...)` deterministic for maintenance and
            # test callers that provide a reference clock.
            timestamp_epoch = timestamp.timestamp()
            os.utime(temporary_path, (timestamp_epoch, timestamp_epoch))

            # Reserve the final name without overwriting an existing snapshot,
            # then replace that placeholder with the completed file. Both
            # paths are in the backup directory, so this remains atomic when
            # the backup directory is on a different filesystem from the DB.
            reserved_fd = os.open(
                backup_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            os.close(reserved_fd)
            reserved_backup = True
            os.replace(temporary_path, backup_path)
            published = True
            return True
        except FileExistsError:
            return False
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    self.app.logger.exception(
                        "Could not remove temporary database backup %s", temporary_path
                    )
            if reserved_backup and not published:
                try:
                    backup_path.unlink(missing_ok=True)
                except OSError:
                    self.app.logger.exception(
                        "Could not remove reserved database backup %s", backup_path
                    )

    @staticmethod
    def _latest_backup_time(directory):
        latest = None
        try:
            for path in directory.iterdir():
                if not BACKUP_FILENAME_RE.fullmatch(path.name):
                    continue
                try:
                    status = path.stat(follow_symlinks=False)
                except OSError:
                    continue
                if not path.is_file() or status.st_size <= 0:
                    continue
                latest = status.st_mtime if latest is None else max(latest, status.st_mtime)
        except FileNotFoundError:
            return None
        return latest

    def _run(self):
        while not self._stop.is_set():
            self._wake.clear()
            try:
                self.run_once()
                delay = CHECK_INTERVAL_SECONDS
            except Exception:
                self.app.logger.exception("Failed to back up the order system database")
                delay = RETRY_INTERVAL_SECONDS
            self._wake.wait(delay)


def register_database_backup(app):
    backup = DatabaseBackup(app)
    app.extensions["database_backup"] = backup

    @app.before_request
    def start_database_backup():
        # Lazy startup supports the desktop launcher, which initializes its DB
        # before serving, and avoids a worker during test-client requests.
        if not app.testing and request.path.startswith("/api/"):
            backup.start()

    return backup
