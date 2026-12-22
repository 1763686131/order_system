"""Helpers for settings that are shared by the admin UI and backend services."""

import os
from datetime import datetime

from utils.db import get_db
from utils.runtime_paths import is_desktop, upload_directory


REPORT_PATH_KEY = "reports.path"
ALLOW_NEGATIVE_STOCK_KEY = "inventory.allow_negative_stock"
ALLOW_NEGATIVE_RAW_MATERIAL_KEY = "inventory.allow_negative_raw_material"
ATTRIBUTE_STOCK_MERGED_KEY = "attribute_stock_merged"
_UPLOAD_ROOT = upload_directory()
DEFAULT_DOCUMENT_PATH = os.path.join(_UPLOAD_ROOT, "documents") if is_desktop() else "/var/data/documents"
DEFAULT_RECEIPT_PATH = os.path.join(_UPLOAD_ROOT, "receipts") if is_desktop() else "/var/data/receipts"


DEFAULT_BANK_CARD_BG_PATH = os.path.join(
    _UPLOAD_ROOT, "bank-cards", "backgrounds"
)
DEFAULT_BANK_ICON_PATH = os.path.join(
    _UPLOAD_ROOT, "bank-cards", "icons"
)
DEFAULT_PAYMENT_RECEIPT_ATTACHMENT_PATH = os.path.join(
    _UPLOAD_ROOT, "payment-receipts"
)
DEFAULT_SUPPLIER_PAYMENT_ATTACHMENT_PATH = os.path.join(
    _UPLOAD_ROOT, "supplier-payments"
)
PAYMENT_RECEIPT_ATTACHMENT_PATH_KEY = "payment_receipts.attachment_path"
SUPPLIER_PAYMENT_ATTACHMENT_PATH_KEY = "supplier_payments.attachment_path"
DATABASE_BACKUP_PATH_KEY = "database_backup.path"
DEFAULT_DATABASE_BACKUP_PATH = "/app/Backup/data"
DATABASE_BACKUP_INTERVAL_KEY = "security.database_backup_interval_days"
DATABASE_BACKUP_INTERVAL_DAYS = (1, 7, 30)


def get_default_report_path():
    """Return the path used before an administrator chooses a custom folder."""
    return os.path.join(_UPLOAD_ROOT, "hr_reports")


def get_setting(key, default="", *, conn=None):
    if conn is None:
        with get_db() as db:
            return get_setting(key, default, conn=db)
    row = conn.execute(
        "SELECT setting_value FROM system_settings WHERE setting_key = ?",
        (key,),
    ).fetchone()
    return row["setting_value"] if row else default


def allow_negative_stock(conn=None):
    return get_setting(ALLOW_NEGATIVE_STOCK_KEY, "1", conn=conn) == "1"


def allow_negative_raw_material(conn=None):
    return get_setting(ALLOW_NEGATIVE_RAW_MATERIAL_KEY, "1", conn=conn) == "1"


def attribute_stock_merged(conn=None):
    """Attribute choices share product inventory unless explicitly separated."""
    return get_setting(ATTRIBUTE_STOCK_MERGED_KEY, "1", conn=conn) == "1"


def stock_variant_id(conn, variant_id):
    """Resolve the stock bucket without changing the document's attribute choice."""
    variant_id = int(variant_id or 0)
    return 0 if not variant_id or attribute_stock_merged(conn) else variant_id


def set_setting(key, value, *, conn=None):
    value = "" if value is None else str(value).strip()
    if conn is None:
        with get_db() as db:
            return set_setting(key, value, conn=db)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        INSERT INTO system_settings (setting_key, setting_value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(setting_key) DO UPDATE SET
            setting_value = excluded.setting_value,
            updated_at = excluded.updated_at
        """,
        (key, value, now),
    )
    return value


def get_report_path():
    configured = get_setting(REPORT_PATH_KEY, "").strip()
    return configured or get_default_report_path()


def get_payment_receipt_attachment_path():
    configured = get_setting(PAYMENT_RECEIPT_ATTACHMENT_PATH_KEY, "").strip()
    return normalize_server_path(configured or DEFAULT_PAYMENT_RECEIPT_ATTACHMENT_PATH)


def get_supplier_payment_attachment_path():
    configured = get_setting(SUPPLIER_PAYMENT_ATTACHMENT_PATH_KEY, "").strip()
    return normalize_server_path(configured or DEFAULT_SUPPLIER_PAYMENT_ATTACHMENT_PATH)


def get_database_backup_path():
    configured = get_setting(DATABASE_BACKUP_PATH_KEY, "").strip()
    return normalize_server_path(configured or DEFAULT_DATABASE_BACKUP_PATH)


def get_database_backup_interval_days(conn=None):
    value = get_setting(DATABASE_BACKUP_INTERVAL_KEY, "7", conn=conn).strip().lower()
    if value == "none":
        return None
    try:
        days = int(value)
    except (TypeError, ValueError):
        return 7
    return days if days in DATABASE_BACKUP_INTERVAL_DAYS else 7


def normalize_server_path(path):
    """Normalize a path without touching the filesystem."""
    if path is None:
        return ""
    value = os.path.expanduser(str(path).strip())
    if not value:
        return ""
    return os.path.abspath(os.path.normpath(value))


def inspect_directory(path):
    """Return a safe, user-facing status for a server-side directory."""
    normalized = normalize_server_path(path)
    if not normalized:
        return {
            "path": "",
            "exists": False,
            "is_directory": False,
            "readable": False,
            "writable": False,
            "message": "路径不能为空",
        }

    exists = os.path.exists(normalized)
    is_directory = os.path.isdir(normalized)
    readable = os.access(normalized, os.R_OK) if is_directory else False
    writable = os.access(normalized, os.W_OK) if is_directory else False

    if not exists:
        message = "服务器上不存在该目录"
    elif not is_directory:
        message = "路径不是文件夹"
    elif not readable:
        message = "目录不可读取"
    else:
        message = "路径可用"

    return {
        "path": normalized,
        "exists": exists,
        "is_directory": is_directory,
        "readable": readable,
        "writable": writable,
        "message": message,
    }


def get_browse_roots():
    """Directories shown when the server-side folder browser is opened."""
    configured = os.environ.get(
        "REPORTS_BROWSE_ROOTS",
        "/mnt,/media,/volume1,/data,/app/uploads",
    )
    roots = []
    for raw_path in configured.split(","):
        path = normalize_server_path(raw_path)
        if path and path not in roots and os.path.isdir(path):
            roots.append(path)

    # On a local Windows development server, expose available drive roots.
    if os.name == "nt":
        import string

        for drive in string.ascii_uppercase:
            drive_path = f"{drive}:\\"
            if os.path.isdir(drive_path) and drive_path not in roots:
                roots.append(drive_path)
    return roots


def list_directories(path=None):
    """List child directories visible to the server process."""
    if path:
        current = normalize_server_path(path)
        status = inspect_directory(current)
        if not status["is_directory"] or not status["readable"]:
            return {
                "path": current,
                "parent_path": os.path.dirname(current),
                "directories": [],
                "message": status["message"],
            }
        candidates = [current]
    else:
        candidates = get_browse_roots()
        if not candidates:
            return {
                "path": "",
                "parent_path": "",
                "directories": [],
                "message": "没有可浏览的服务器目录，请直接输入容器内路径",
            }

    directories = []
    if path:
        current = candidates[0]
        try:
            for entry in sorted(os.scandir(current), key=lambda item: item.name.lower()):
                if entry.is_dir(follow_symlinks=False):
                    directories.append(
                        {
                            "name": entry.name,
                            "path": os.path.abspath(entry.path),
                        }
                    )
        except OSError as exc:
            return {
                "path": current,
                "parent_path": os.path.dirname(current),
                "directories": [],
                "message": f"读取目录失败: {exc}",
            }

        return {
            "path": current,
            "parent_path": os.path.dirname(current) if os.path.dirname(current) != current else "",
            "directories": directories,
            "message": "读取成功",
        }

    return {
        "path": "",
        "parent_path": "",
        "directories": [{"name": path, "path": path} for path in candidates],
        "message": "请选择服务器目录",
    }
