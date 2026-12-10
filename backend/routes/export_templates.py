"""System settings for editing and publishing Excel export templates."""

import json

from flask import Blueprint, current_app, jsonify, request, send_file

from utils.auth import get_current_user, require_admin_permission
from utils.db import get_db
from utils.logistics_export import (
    BUILTIN_TEMPLATE_NAME,
    EXAMPLE_DATE_RANGE,
    EXAMPLE_RECORDS,
    build_logistics_workbook,
    logistics_template_example,
    normalize_template_layout,
)
from utils.permission_catalog import ADMIN_ROUTE_BRANCH_PERMISSIONS


export_templates_bp = Blueprint("export_templates", __name__, url_prefix="/api/export-templates")
_SETTINGS_PERMISSION = ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["settings"]
_LOGISTICS_SCOPE = "logistics"


def _error(message, status):
    return jsonify({"message": message}), status


def _serialize(row):
    return {
        "id": row["id"],
        "layout": normalize_template_layout(json.loads(row["draft_json"])),
        "version": row["version"],
        "revision": row["revision"],
        "hasUnpublishedChanges": row["draft_json"] != row["published_json"],
        "updatedAt": row["updated_at"],
    }


def _find(conn, template_id):
    return conn.execute(
        "SELECT * FROM export_templates WHERE scope = ? AND id = ?",
        (_LOGISTICS_SCOPE, template_id),
    ).fetchone()


def _read_revision(data):
    revision = data.get("revision") if isinstance(data, dict) else None
    return revision if type(revision) is int and 0 < revision < 2**63 else None


@export_templates_bp.get("/logistics")
@require_admin_permission(_SETTINGS_PERMISSION)
def list_logistics_templates():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM export_templates WHERE scope = ? ORDER BY id DESC", (_LOGISTICS_SCOPE,)
        ).fetchall()
    return jsonify({
        "templates": [_serialize(row) for row in rows],
        "builtin": normalize_template_layout({"name": BUILTIN_TEMPLATE_NAME}),
        "example": logistics_template_example(),
    })


@export_templates_bp.post("/logistics")
@export_templates_bp.put("/logistics/<int:template_id>")
@require_admin_permission(_SETTINGS_PERMISSION)
def save_logistics_template(template_id=None):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("layout"), dict):
        return _error("模板设置无效", 400)
    layout = normalize_template_layout(data["layout"])
    if not layout["name"] or layout["name"] == BUILTIN_TEMPLATE_NAME:
        return _error("请填写自定义模板名称", 400)
    payload = json.dumps(layout, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    user_id = get_current_user()["id"]
    with get_db() as conn:
        if template_id is None:
            cursor = conn.execute(
                "INSERT INTO export_templates (scope, draft_json, updated_by) VALUES (?, ?, ?)",
                (_LOGISTICS_SCOPE, payload, user_id),
            )
            template_id = cursor.lastrowid
        else:
            revision = _read_revision(data)
            if revision is None:
                return _error("草稿版本无效", 400)
            changed = conn.execute(
                """
                UPDATE export_templates
                SET draft_json = ?, revision = revision + 1, updated_by = ?, updated_at = CURRENT_TIMESTAMP
                WHERE scope = ? AND id = ? AND revision = ?
                """,
                (payload, user_id, _LOGISTICS_SCOPE, template_id, revision),
            ).rowcount
            if not changed:
                return _error("模板已有更新，请重新加载后再保存", 409)
        result = _serialize(_find(conn, template_id))
    return jsonify({"template": result})


@export_templates_bp.post("/logistics/<int:template_id>/publish")
@require_admin_permission(_SETTINGS_PERMISSION)
def publish_logistics_template(template_id):
    revision = _read_revision(request.get_json(silent=True))
    if revision is None:
        return _error("草稿版本无效", 400)
    with get_db() as conn:
        changed = conn.execute(
            """
            UPDATE export_templates
            SET published_json = draft_json, version = version + 1, revision = revision + 1,
                updated_by = ?, updated_at = CURRENT_TIMESTAMP
            WHERE scope = ? AND id = ? AND revision = ?
                AND (published_json IS NULL OR published_json != draft_json)
            """,
            (get_current_user()["id"], _LOGISTICS_SCOPE, template_id, revision),
        ).rowcount
        row = _find(conn, template_id)
        if not row:
            return _error("找不到该模板", 404)
        if not changed and row["revision"] != revision:
            return _error("模板已有更新，请重新加载后再发布", 409)
        result = _serialize(row)
    return jsonify({"template": result})


@export_templates_bp.post("/logistics/preview")
@require_admin_permission(_SETTINGS_PERMISSION)
def preview_logistics_template():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("layout"), dict):
        return _error("模板设置无效", 400)
    layout = None if data.get("builtin") is True else data["layout"]
    try:
        workbook = build_logistics_workbook(
            EXAMPLE_RECORDS, author="示例制单人", date_range=EXAMPLE_DATE_RANGE, layout=layout
        )
    except (FileNotFoundError, OSError, ValueError):
        current_app.logger.exception("Failed to build logistics template preview")
        return _error("生成预览文件失败", 500)
    return send_file(
        workbook,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="运费记录单-模板预览.xlsx",
    )
