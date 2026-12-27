"""System settings endpoints used by the administrator settings page."""

from flask import Blueprint, current_app, jsonify, request

from utils.auth import (
    current_session_id,
    get_current_user,
    require_admin_permission,
    require_super_admin,
)
from utils import ai_client, ai_config
from utils.ai_secrets import decrypt_api_key
from utils.db import get_db
from utils.document_numbers import (
    document_number_types,
    get_document_number_rules,
    save_document_number_rules,
)
from utils.document_personnel import get_personnel_department, set_personnel_department
from utils.operation_log_retention import (
    OPERATION_LOG_RETENTION_KEY,
    RETENTION_DAYS,
    get_operation_log_retention_days,
)
from utils.permission_catalog import ADMIN_ROUTE_BRANCH_PERMISSIONS
from utils.system_settings import (
    ALLOW_NEGATIVE_RAW_MATERIAL_KEY,
    ALLOW_NEGATIVE_STOCK_KEY,
    ATTRIBUTE_STOCK_MERGED_KEY,
    DEFAULT_BANK_CARD_BG_PATH,
    DEFAULT_BANK_ICON_PATH,
    DEFAULT_DATABASE_BACKUP_PATH,
    DEFAULT_DOCUMENT_PATH,
    DEFAULT_PAYMENT_RECEIPT_ATTACHMENT_PATH,
    DEFAULT_RECEIPT_PATH,
    DEFAULT_SUPPLIER_PAYMENT_ATTACHMENT_PATH,
    DATABASE_BACKUP_INTERVAL_DAYS,
    DATABASE_BACKUP_INTERVAL_KEY,
    DATABASE_BACKUP_PATH_KEY,
    PAYMENT_RECEIPT_ATTACHMENT_PATH_KEY,
    REPORT_PATH_KEY,
    SUPPLIER_PAYMENT_ATTACHMENT_PATH_KEY,
    allow_negative_stock,
    allow_negative_raw_material,
    attribute_stock_merged,
    get_browse_roots,
    get_database_backup_interval_days,
    get_database_backup_path,
    get_default_report_path,
    get_payment_receipt_attachment_path,
    get_report_path,
    get_supplier_payment_attachment_path,
    get_setting,
    inspect_directory,
    list_directories,
    normalize_server_path,
    set_setting,
)


settings_bp = Blueprint("settings", __name__, url_prefix="/api/settings")
SETTINGS_PERMISSION = ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["settings"]


@settings_bp.route("/parameters", methods=["GET"])
@require_admin_permission(SETTINGS_PERMISSION)
def get_parameters():
    with get_db() as conn:
        data = _parameter_values(conn)
    response = jsonify({"success": True, "data": data})
    response.headers["Cache-Control"] = "no-store"
    return response


@settings_bp.route("/parameters", methods=["PUT"])
@require_admin_permission(SETTINGS_PERMISSION)
@require_admin_permission("admin.system.settings.parameters.edit")
def save_parameters():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "参数开关格式不正确"}), 400
    fields = {
        "allowNegativeStock": ALLOW_NEGATIVE_STOCK_KEY,
        "allowNegativeRawMaterial": ALLOW_NEGATIVE_RAW_MATERIAL_KEY,
        "attributeStockMerged": ATTRIBUTE_STOCK_MERGED_KEY,
    }
    updates = {}
    for field, key in fields.items():
        if field in data:
            if not isinstance(data[field], bool):
                return jsonify({"success": False, "message": f"{field} 必须为布尔值"}), 400
            updates[key] = data[field]
    if not updates:
        return jsonify({"success": False, "message": "至少提交一个参数开关"}), 400
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        previous_merged = attribute_stock_merged(conn)
        for key, enabled in updates.items():
            set_setting(key, "1" if enabled else "0", conn=conn)
        if previous_merged != attribute_stock_merged(conn):
            from utils.sales_stock import rebuild_reservation_buckets
            rebuild_reservation_buckets(conn)
        result = _parameter_values(conn)
    return jsonify({"success": True, "data": result})


def _parameter_values(conn):
    return {
        "allowNegativeStock": allow_negative_stock(conn),
        "allowNegativeRawMaterial": allow_negative_raw_material(conn),
        "attributeStockMerged": attribute_stock_merged(conn),
    }


PERSONNEL_FIELDS = {"salesDepartmentId": "sales", "purchaseDepartmentId": "purchase"}


@settings_bp.route("/security", methods=["GET"])
@require_admin_permission(SETTINGS_PERMISSION)
def get_security_settings():
    with get_db() as conn:
        days = get_operation_log_retention_days(conn)
        backup_days = get_database_backup_interval_days(conn)
    response = jsonify({
        "success": True,
        "data": {
            "operationLogRetentionDays": days,
            "databaseBackupIntervalDays": backup_days,
        },
    })
    response.headers["Cache-Control"] = "no-store"
    return response


@settings_bp.route("/security", methods=["PUT"])
@require_admin_permission(SETTINGS_PERMISSION)
@require_admin_permission("admin.system.settings.security.edit")
def save_security_settings():
    data = request.get_json(silent=True)
    allowed_fields = {"operationLogRetentionDays", "databaseBackupIntervalDays"}
    if not isinstance(data, dict) or not data or set(data) - allowed_fields:
        return jsonify({"success": False, "message": "请选择要保存的安全设置"}), 400

    if "operationLogRetentionDays" in data:
        days = data["operationLogRetentionDays"]
        if days is not None and (type(days) is not int or days not in RETENTION_DAYS):
            return jsonify({"success": False, "message": "操作日志保留期限仅支持 30、90、180、365 天或无"}), 400
    if "databaseBackupIntervalDays" in data:
        backup_days = data["databaseBackupIntervalDays"]
        if backup_days is not None and (
            type(backup_days) is not int or backup_days not in DATABASE_BACKUP_INTERVAL_DAYS
        ):
            return jsonify({"success": False, "message": "系统备份周期仅支持 1、7、30 天或关闭备份"}), 400

    with get_db() as conn:
        if "operationLogRetentionDays" in data:
            set_setting(OPERATION_LOG_RETENTION_KEY, days, conn=conn)
        if "databaseBackupIntervalDays" in data:
            set_setting(
                DATABASE_BACKUP_INTERVAL_KEY,
                "none" if backup_days is None else backup_days,
                conn=conn,
            )

    if "operationLogRetentionDays" in data:
        cleanup = current_app.extensions.get("operation_log_cleanup")
        if cleanup is not None and not current_app.testing:
            cleanup.wake()
    if "databaseBackupIntervalDays" in data:
        backup = current_app.extensions.get("database_backup")
        if backup is not None and not current_app.testing:
            backup.wake()

    log_message = ""
    if "operationLogRetentionDays" in data:
        log_message = "操作日志不自动清除" if days is None else f"操作日志保留 {days} 天"
    backup_message = ""
    if "databaseBackupIntervalDays" in data:
        backup_message = "已关闭系统自动备份" if backup_days is None else f"系统每 {backup_days} 天备份一次"
    message = "安全设置已保存" + (f"，{log_message}" if log_message else "") + (f"，{backup_message}" if backup_message else "")

    with get_db() as conn:
        saved_log_days = get_operation_log_retention_days(conn)
        saved_backup_days = get_database_backup_interval_days(conn)
    return jsonify({
        "success": True,
        "message": message,
        "data": {
            "operationLogRetentionDays": saved_log_days,
            "databaseBackupIntervalDays": saved_backup_days,
        },
    })


def _document_personnel_values(conn):
    departments = conn.execute(
        "SELECT id, name FROM departments WHERE status = 'active' ORDER BY sort_order, id"
    ).fetchall()
    return {
        **{field: get_personnel_department(conn, role) for field, role in PERSONNEL_FIELDS.items()},
        "departments": [dict(department) for department in departments],
    }


@settings_bp.route("/document-personnel", methods=["GET"])
@require_admin_permission(SETTINGS_PERMISSION)
def get_document_personnel_settings():
    with get_db() as conn:
        data = _document_personnel_values(conn)
    response = jsonify({"success": True, "data": data})
    response.headers["Cache-Control"] = "no-store"
    return response


@settings_bp.route("/document-personnel", methods=["PUT"])
@require_admin_permission(SETTINGS_PERMISSION)
@require_admin_permission("admin.system.settings.personnel.edit")
def save_document_personnel_settings():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data or set(data) - PERSONNEL_FIELDS.keys():
        return jsonify({"success": False, "message": "请选择要保存的单据人员部门"}), 400

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        result = _document_personnel_values(conn)
        department_ids = {department["id"] for department in result["departments"]}
        for department_id in data.values():
            if department_id is not None and (type(department_id) is not int or department_id not in department_ids):
                return jsonify({"success": False, "message": "所选部门不存在或已停用，请重新选择"}), 400

        for field, department_id in data.items():
            set_personnel_department(conn, PERSONNEL_FIELDS[field], department_id)
            result[field] = department_id

    return jsonify({"success": True, "message": "单据人员部门绑定已保存", "data": result})


@settings_bp.route("/document-numbers", methods=["GET"])
@require_admin_permission(SETTINGS_PERMISSION)
def get_document_number_settings():
    with get_db() as conn:
        rules = get_document_number_rules(conn)
        data = [{**item, **rules[item["type"]]} for item in document_number_types()]
    response = jsonify({"success": True, "data": {"rules": data}})
    response.headers["Cache-Control"] = "no-store"
    return response


@settings_bp.route("/document-numbers", methods=["PUT"])
@require_admin_permission(SETTINGS_PERMISSION)
@require_admin_permission("admin.system.settings.numbering.edit")
def save_document_number_settings():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "单号规则格式不正确"}), 400
    try:
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rules = save_document_number_rules(conn, data.get("rules"))
            result = [{**item, **rules[item["type"]]} for item in document_number_types()]
    except ValueError as error:
        return jsonify({"success": False, "message": str(error)}), 400
    return jsonify({"success": True, "message": "单号规则已保存", "data": {"rules": result}})


@settings_bp.route("/ai", methods=["GET"])
@require_admin_permission(ai_config.SETTINGS_PERMISSION)
def get_ai_settings():
    try:
        data = ai_config.config_status(
            provider=request.args.get("provider"), include_settings=True
        )
    except ValueError as error:
        return jsonify({"success": False, "message": str(error)}), 400
    except RuntimeError as error:
        return jsonify({"success": False, "message": str(error)}), 409
    response = jsonify({
        "success": True,
        "data": data,
    })
    response.headers["Cache-Control"] = "no-store"
    return response


@settings_bp.route("/ai", methods=["PUT"])
@require_admin_permission(ai_config.SETTINGS_PERMISSION)
@require_admin_permission("admin.system.settings.ai.edit")
def save_ai_settings():
    if request.content_length and request.content_length > 8192:
        return jsonify({"success": False, "message": "API 配置请求过大"}), 413
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "API 配置格式不正确"}), 400
    try:
        current_config = ai_config.get_config(data.get("provider"))
        provider = current_config["provider"]
        if data.get("clear") is True:
            if "apiKey" in data:
                raise ValueError("清除密钥时不能同时提交新密钥")
            ai_config.clear_api_key(provider)
            message = "固固助手 API 密钥已清除"
        else:
            config = ai_config.validate_config(
                provider,
                data.get("baseUrl", current_config["baseUrl"]),
                data.get("model", current_config["model"]),
            )
            api_key = data.get("apiKey", "")
            if not isinstance(api_key, str):
                raise ValueError("请提供有效的 API 密钥")
            api_key = api_key.strip()
            if not api_key:
                if config["baseUrl"] != current_config["baseUrl"]:
                    raise ValueError("接口地址已更改，请重新输入 API 密钥")
                api_key = decrypt_api_key(current_config["encryptedApiKey"])
            if not 1 <= len(api_key) <= 512 or any(
                ord(char) < 33 or ord(char) > 126 for char in api_key
            ):
                raise ValueError("请输入 API 密钥，并检查是否有多余空格或换行")
            ai_client.chat(
                config, api_key,
                [{"role": "user", "content": "请只回复：连接成功"}],
                max_tokens=128,
            )
            ai_config.save_config(config, api_key)
            message = "连接验证成功，固固助手（GuGu）已启用该服务商配置"
        status = ai_config.config_status(provider, include_settings=True)
    except ValueError as error:
        return jsonify({"success": False, "message": str(error)}), 400
    except RuntimeError as error:
        return jsonify({"success": False, "message": str(error)}), 409
    except ai_client.AIProviderError as error:
        return jsonify({
            "success": False, "code": error.code, "message": str(error)
        }), error.status
    return jsonify({
        "success": True,
        "message": message,
        "data": status,
    })


def _save_directory_setting(key, value, default_path, label):
    normalized = normalize_server_path(value or default_path)
    try:
        # 路径配置保存时自动创建目录，之后测试和上传接口都能直接使用。
        import os

        os.makedirs(normalized, exist_ok=True)
    except OSError as error:
        raise ValueError(f"{label}不可用：{error}")
    status = inspect_directory(normalized)
    if not status["is_directory"] or not status["readable"] or not status["writable"]:
        raise ValueError(f"{label}不可用：{status['message']}")
    set_setting(key, normalized)
    return normalized, status


@settings_bp.route("/paths", methods=["GET"])
@require_admin_permission(SETTINGS_PERMISSION)
def get_path_settings():
    configured_report_path = get_setting(REPORT_PATH_KEY, "").strip()
    report_path = get_report_path()
    report_status = inspect_directory(report_path)

    return jsonify(
        {
            "success": True,
            "data": {
                "reportPath": report_path,
                "documentPath": get_setting("documents.path", DEFAULT_DOCUMENT_PATH),
                "receiptPath": get_setting("receipts.path", DEFAULT_RECEIPT_PATH),
                "receiptAttachmentPath": get_payment_receipt_attachment_path(),
                "paymentAttachmentPath": get_supplier_payment_attachment_path(),
                "databaseBackupPath": get_database_backup_path(),
                "bankCardBgPath": get_setting(
                    "bank_cards.bg_path", DEFAULT_BANK_CARD_BG_PATH
                ),
                "bankIconPath": get_setting(
                    "bank_cards.icon_path", DEFAULT_BANK_ICON_PATH
                ),
                "reportPathConfigured": bool(configured_report_path),
                "reportPathDefault": get_default_report_path(),
                "reportStatus": report_status,
                "databaseBackupStatus": inspect_directory(get_database_backup_path()),
            },
        }
    )


@settings_bp.route("/paths", methods=["PUT"])
@require_admin_permission(SETTINGS_PERMISSION)
@require_admin_permission("admin.system.settings.paths.edit")
def save_path_settings():
    data = request.get_json(silent=True) or {}
    report_path = normalize_server_path(data.get("reportPath", ""))

    # An empty value explicitly restores the deployment default.
    if report_path:
        report_status = inspect_directory(report_path)
        if not report_status["is_directory"] or not report_status["readable"]:
            return (
                jsonify(
                    {
                        "success": False,
                        "message": f"检测报告路径不可用：{report_status['message']}",
                        "data": report_status,
                    }
                ),
                400,
            )
        set_setting(REPORT_PATH_KEY, report_path)
    else:
        set_setting(REPORT_PATH_KEY, "")

    document_path = str(data.get("documentPath", DEFAULT_DOCUMENT_PATH)).strip()
    receipt_path = str(data.get("receiptPath", DEFAULT_RECEIPT_PATH)).strip()
    set_setting("documents.path", document_path)
    set_setting("receipts.path", receipt_path)

    try:
        receipt_attachment_path, _ = _save_directory_setting(
            PAYMENT_RECEIPT_ATTACHMENT_PATH_KEY,
            data.get(
                "receiptAttachmentPath",
                get_payment_receipt_attachment_path(),
            ),
            DEFAULT_PAYMENT_RECEIPT_ATTACHMENT_PATH,
            "收款单附件路径",
        )
        payment_attachment_path, _ = _save_directory_setting(
            SUPPLIER_PAYMENT_ATTACHMENT_PATH_KEY,
            data.get(
                "paymentAttachmentPath",
                get_supplier_payment_attachment_path(),
            ),
            DEFAULT_SUPPLIER_PAYMENT_ATTACHMENT_PATH,
            "付款单附件路径",
        )
        bank_bg_path, bank_bg_status = _save_directory_setting(
            "bank_cards.bg_path",
            data.get(
                "bankCardBgPath",
                get_setting("bank_cards.bg_path", DEFAULT_BANK_CARD_BG_PATH),
            ),
            DEFAULT_BANK_CARD_BG_PATH,
            "银行卡背景图路径",
        )
        bank_icon_path, bank_icon_status = _save_directory_setting(
            "bank_cards.icon_path",
            data.get(
                "bankIconPath",
                get_setting("bank_cards.icon_path", DEFAULT_BANK_ICON_PATH),
            ),
            DEFAULT_BANK_ICON_PATH,
            "银行图标路径",
        )
        database_backup_path, database_backup_status = _save_directory_setting(
            DATABASE_BACKUP_PATH_KEY,
            data.get("databaseBackupPath", get_database_backup_path()),
            DEFAULT_DATABASE_BACKUP_PATH,
            "系统备份路径",
        )
    except ValueError as error:
        return jsonify({"success": False, "message": str(error)}), 400

    backup = current_app.extensions.get("database_backup")
    if backup is not None and not current_app.testing:
        backup.wake()

    return jsonify(
        {
            "success": True,
            "message": "路径配置已保存",
            "data": {
                "reportPath": get_report_path(),
                "documentPath": document_path,
                "receiptPath": receipt_path,
                "receiptAttachmentPath": receipt_attachment_path,
                "paymentAttachmentPath": payment_attachment_path,
                "bankCardBgPath": bank_bg_path,
                "bankIconPath": bank_icon_path,
                "databaseBackupPath": database_backup_path,
                "reportStatus": inspect_directory(get_report_path()),
                "bankCardBgStatus": bank_bg_status,
                "bankIconStatus": bank_icon_status,
                "databaseBackupStatus": database_backup_status,
            },
        }
    )


@settings_bp.route("/paths/test", methods=["POST"])
@require_admin_permission(SETTINGS_PERMISSION)
def test_path():
    data = request.get_json(silent=True) or {}
    status = inspect_directory(data.get("path", ""))
    return jsonify(
        {
            "success": status["is_directory"] and status["readable"],
            "message": status["message"],
            "data": status,
        }
    )


@settings_bp.route("/directories", methods=["GET"])
@require_admin_permission(SETTINGS_PERMISSION)
def browse_directories():
    path = request.args.get("path")
    data = list_directories(path)
    if not path:
        data["roots"] = get_browse_roots()
    return jsonify({"success": True, "data": data})


@settings_bp.route("/login-devices", methods=["GET"])
@require_super_admin
def get_login_devices():
    active_session_id = current_session_id()
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT auth_sessions.id, auth_sessions.device_name,
                   auth_sessions.session_kind, auth_sessions.browser,
                   auth_sessions.operating_system, auth_sessions.timezone,
                   auth_sessions.ip_address, auth_sessions.created_at,
                   auth_sessions.last_seen_at, auth_sessions.expires_at,
                   auth_sessions.revoked_at, users.username, users.display_name,
                   CASE
                       WHEN auth_sessions.revoked_at IS NOT NULL THEN 'revoked'
                       WHEN datetime(auth_sessions.expires_at) <= CURRENT_TIMESTAMP
                           THEN 'expired'
                       ELSE 'active'
                   END AS session_status
            FROM auth_sessions
            INNER JOIN users ON users.id = auth_sessions.user_id
            ORDER BY
                CASE
                    WHEN auth_sessions.revoked_at IS NULL
                         AND datetime(auth_sessions.expires_at) > CURRENT_TIMESTAMP
                    THEN 0
                    ELSE 1
                END,
                auth_sessions.last_seen_at DESC,
                auth_sessions.id DESC
            """
        ).fetchall()

    devices = [
        {
            "id": row["id"],
            "deviceName": row["device_name"],
            "sessionKind": row["session_kind"],
            "browser": row["browser"],
            "operatingSystem": row["operating_system"],
            "timezone": row["timezone"],
            "ipAddress": row["ip_address"],
            "createdAt": row["created_at"],
            "lastSeenAt": row["last_seen_at"],
            "expiresAt": row["expires_at"],
            "revokedAt": row["revoked_at"],
            "status": row["session_status"],
            "username": row["username"],
            "displayName": row["display_name"],
            "currentSession": row["id"] == active_session_id,
        }
        for row in rows
    ]
    return jsonify(
        {
            "success": True,
            "data": devices,
            "activeCount": sum(item["status"] == "active" for item in devices),
        }
    )


@settings_bp.route("/login-devices/<int:session_id>/revoke", methods=["POST"])
@require_super_admin
def revoke_login_device(session_id):
    current_user = get_current_user()
    with get_db() as conn:
        target = conn.execute(
            "SELECT id, revoked_at FROM auth_sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if not target:
            return jsonify({"success": False, "message": "登录设备记录不存在"}), 404
        conn.execute(
            """
            UPDATE auth_sessions
            SET revoked_at = COALESCE(revoked_at, CURRENT_TIMESTAMP),
                revoked_by = COALESCE(revoked_by, ?)
            WHERE id = ?
            """,
            (current_user["id"], session_id),
        )
    return jsonify({"success": True, "message": "设备登录已撤销"})


@settings_bp.route("/login-devices/<int:session_id>", methods=["DELETE"])
@require_super_admin
def delete_login_device(session_id):
    with get_db() as conn:
        target = conn.execute(
            "SELECT id FROM auth_sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if not target:
            return jsonify({"success": False, "message": "登录设备记录不存在"}), 404
        conn.execute("DELETE FROM auth_sessions WHERE id = ?", (session_id,))
    return jsonify({"success": True, "message": "设备记录已删除"})
