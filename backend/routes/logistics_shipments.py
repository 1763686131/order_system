"""Standalone logistics records entered from the admin logistics list."""

import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Blueprint, current_app, jsonify, request, send_file

from utils.access_scope import accessible_scope_ids, can_access_scope
from utils.auth import get_current_user, require_admin_permission, require_permission
from utils.db import get_db
from utils.document_numbers import (
    DocumentNumberError, business_now, claim_document_number, entered_number,
    next_document_number, numbering_date,
)
from utils.export_templates import published_template, published_template_choices
from utils.permission_catalog import ADMIN_ROUTE_BRANCH_PERMISSIONS, ADMIN_SALES_ORDER_PERMISSIONS
from utils.receipt_images import remove_receipt_image, replace_receipt_image
from utils.store_visibility import ORDER_STORE_ID_SQL, store_visibility_sql
from utils.logistics_export import (
    build_logistics_workbook,
    normalize_export_settings,
    settings_from_json,
)


logistics_shipments_bp = Blueprint(
    "logistics_shipments", __name__, url_prefix="/api/logistics-shipments"
)
_PAGE_PERMISSION = ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["logistics"]
_WRITE_PERMISSION = "touch.shipment.audit"
_EXPORT_SCOPE = "logistics"


def _error(message, status):
    return jsonify({"success": False, "message": message}), status


def _text(data, field, label, limit, required=False):
    value = data.get(field, "")
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{label}不能超过 {limit} 个字符")
    value = value.strip()
    if required and not value:
        raise ValueError(f"请填写{label}")
    return value


def _freight_costs(costs):
    if not isinstance(costs, list) or len(costs) > 50:
        raise ValueError("费用格式无效，最多填写 50 项")
    result = []
    has_freight = False
    for item in costs:
        if not isinstance(item, dict) or item.get("type") not in ("freight", "other"):
            raise ValueError("费用类型无效")
        kind = item["type"]
        if kind == "freight":
            if has_freight:
                raise ValueError("运费只能填写一项")
            has_freight = True
        try:
            amount = Decimal(str(item.get("amount")))
            if not amount.is_finite() or not 0 <= amount <= Decimal("999999999.99"):
                raise ValueError
            amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError):
            raise ValueError("请填写有效的非负费用金额") from None
        note = _text(item, "note", "费用说明", 120)
        if amount:
            result.append({
                "type": kind,
                "note": note or ("运费" if kind == "freight" else "其它费用"),
                "amount": float(amount),
            })
    return json.dumps(result, ensure_ascii=False)


def _shipment_values(data):
    if not isinstance(data, dict):
        raise ValueError("物流单数据无效")
    method = data.get("shipping_method")
    if type(method) is not int or method not in range(5):
        raise ValueError("请选择有效的发货方式")
    values = {
        "sender_name": _text(data, "sender_name", "发货人", 120, required=True),
        "sender_address": _text(data, "sender_address", "发货地址", 500, required=True),
        "receiver_name": _text(data, "receiver_name", "收货人", 120, required=True),
        "receiver_phone": _text(data, "receiver_phone", "收货电话", 40),
        "receiver_address": _text(data, "receiver_address", "收货地址", 500, required=True),
        "goods_description": _text(data, "goods_description", "物品信息", 2000, required=True),
        "remark": _text(data, "remark", "备注", 1000),
        "shipping_method": method,
        "shipping_custom": _text(data, "shipping_custom", "发货方式名称", 120) if method == 4 else "",
        "carrier_name": _text(data, "carrier_name", "承运公司或车队", 120),
        "tracking_number": _text(data, "tracking_number", "物流单号", 160),
        "freight_costs": _freight_costs(data.get("freight_costs", [])),
    }
    if "shipped_date" in data:
        try:
            value = _text(data, "shipped_date", "发货日期", 10, required=True)
            values["shipped_date"] = numbering_date(value)
        except ValueError as error:
            raise ValueError("请选择有效的发货日期") from error
    return values


def _parse_store_id(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise ValueError("请选择所属门店")
    return value


def _is_active_store(conn, store_id):
    return conn.execute(
        "SELECT 1 FROM stores WHERE id = ? AND status = 'active'", (store_id,)
    ).fetchone() is not None


def _serialize_shipment(row):
    result = dict(row)
    result.pop("request_key")
    result.pop("created_by")
    result["freight_costs"] = json.loads(row["freight_costs"])
    result["shipped_date"] = result.get("shipped_date") or row["created_at"][:10]
    return result


def _find_shipment(conn, shipment_id):
    if not 0 < shipment_id < 2**63:
        return None
    row = conn.execute(
        "SELECT * FROM logistics_shipments WHERE id = ?", (shipment_id,)
    ).fetchone()
    if row is not None and can_access_scope(get_current_user(), "store", row["store_id"]):
        return row
    return None


@logistics_shipments_bp.route("", methods=["GET"])
@require_admin_permission(_PAGE_PERMISSION)
def list_logistics_shipments():
    stores = accessible_scope_ids(get_current_user(), "store")
    if stores is not None and not stores:
        return jsonify([])
    sql = "SELECT * FROM logistics_shipments WHERE 1 = 1" + store_visibility_sql("store_id")
    params = []
    if stores is not None:
        placeholders = ",".join("?" for _ in stores)
        sql += f" AND store_id IN ({placeholders})"
        params.extend(stores)
    sql += " ORDER BY created_at DESC, id DESC"
    with get_db() as conn:
        return jsonify([_serialize_shipment(row) for row in conn.execute(sql, params)])


@logistics_shipments_bp.route("/export-settings", methods=["GET"])
@require_admin_permission(_PAGE_PERMISSION)
@require_admin_permission('admin.sales.logistics.export')
def get_logistics_export_settings():
    user = get_current_user()
    with get_db() as conn:
        row = conn.execute(
            "SELECT settings_json FROM logistics_export_settings WHERE user_id = ?",
            (user["id"],),
        ).fetchone()
        templates = published_template_choices(conn, _EXPORT_SCOPE)
    settings = settings_from_json(row["settings_json"] if row else None, templates)
    return jsonify({"settings": settings, "templates": templates})


@logistics_shipments_bp.route("/export-settings", methods=["PUT"])
@require_admin_permission(_PAGE_PERMISSION)
@require_admin_permission('admin.sales.logistics.export')
def save_logistics_export_settings():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("settings"), dict):
        return _error("导出字段设置无效", 400)
    settings = normalize_export_settings(data["settings"])
    user = get_current_user()
    with get_db() as conn:
        saved_settings = dict(settings)
        if "templateId" in settings:
            layout = published_template(conn, _EXPORT_SCOPE, settings["templateId"])
            if layout is None:
                return _error("该导出模板尚未发布或已不存在", 404)
            settings = normalize_export_settings({**layout, **data["settings"]})
            saved_settings = dict(settings)
            if settings["columnOrder"] == layout["columnOrder"]:
                saved_settings.pop("columnOrder")
            if set(settings["hiddenKeys"]) == set(layout["hiddenKeys"]):
                saved_settings.pop("hiddenKeys")
        conn.execute(
            """
            INSERT INTO logistics_export_settings (user_id, settings_json, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                settings_json = excluded.settings_json,
                updated_at = excluded.updated_at
            """,
            (user["id"], json.dumps(saved_settings, ensure_ascii=False, separators=(",", ":"))),
        )
    return jsonify({"settings": settings})


@logistics_shipments_bp.route("/export", methods=["POST"])
@require_admin_permission(_PAGE_PERMISSION)
@require_admin_permission('admin.sales.logistics.export')
def export_logistics_records():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error("导出数据无效", 400)
    rows = data.get("records")
    if not isinstance(rows, list) or not rows or len(rows) > 2000:
        return _error("请选择有效的物流记录（最多 2000 条）", 400)

    order_ids = []
    shipment_ids = []
    ordered_refs = []
    try:
        for value in rows:
            if not isinstance(value, dict) or value.get("type") not in ("order", "shipment"):
                raise ValueError
            record_id = value.get("id")
            if isinstance(record_id, bool):
                raise ValueError
            parsed_id = int(record_id)
            if parsed_id <= 0:
                raise ValueError
            target = shipment_ids if value["type"] == "shipment" else order_ids
            if parsed_id not in target:
                target.append(parsed_id)
                ordered_refs.append((value["type"], parsed_id))
    except (TypeError, ValueError, OverflowError):
        return _error("导出记录编号无效", 400)

    user = get_current_user()
    requested_settings = data.get("settings")
    settings = normalize_export_settings(requested_settings)
    records_by_ref = {}
    layout = None
    with get_db() as conn:
        if "templateId" in settings:
            layout = published_template(conn, _EXPORT_SCOPE, settings["templateId"])
            if layout is None:
                return _error("该导出模板尚未发布或已不存在", 404)
        if order_ids:
            placeholders = ",".join("?" for _ in order_ids)
            visible = store_visibility_sql(ORDER_STORE_ID_SQL)
            for row in conn.execute(
                f"""SELECT *, {ORDER_STORE_ID_SQL} AS resolved_store_id FROM orders
                    WHERE id IN ({placeholders}) {visible} ORDER BY id DESC""",
                order_ids,
            ):
                store_id = row["resolved_store_id"]
                if store_id is not None and can_access_scope(user, "store", store_id):
                    records_by_ref[("order", row["id"])] = dict(row)
        if shipment_ids:
            placeholders = ",".join("?" for _ in shipment_ids)
            visible = store_visibility_sql("store_id")
            for row in conn.execute(
                f"SELECT * FROM logistics_shipments WHERE id IN ({placeholders}) {visible} ORDER BY created_at DESC, id DESC",
                shipment_ids,
            ):
                if can_access_scope(user, "store", row["store_id"]):
                    record = dict(row)
                    record["_source_type"] = "shipment"
                    record["receipt_img_url"] = record.get("receipt_img_url") or ""
                    records_by_ref[("shipment", row["id"])] = record

    records = [records_by_ref[ref] for ref in ordered_refs if ref in records_by_ref]

    if not records:
        return _error("没有可导出的物流记录", 404)

    author = str(user.get("displayName") or user.get("name") or user.get("username") or "")
    date_range = str(data.get("dateRange") or "")[:80]
    try:
        workbook = build_logistics_workbook(records, requested_settings, author, date_range, layout=layout)
    except (FileNotFoundError, OSError, ValueError):
        current_app.logger.exception("Failed to build logistics workbook")
        return _error("生成物流导出文件失败", 500)
    today = business_now().strftime("%Y%m%d")
    return send_file(
        workbook,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"运费记录单-{today}.xlsx",
    )


@logistics_shipments_bp.route("", methods=["POST"])
@require_admin_permission(_PAGE_PERMISSION)
@require_permission(_WRITE_PERMISSION)
def create_logistics_shipment():
    data = request.get_json(silent=True)
    try:
        values = _shipment_values(data)
        requested_number = entered_number(data.get("shipment_no")).upper()
        request_key = _text(data, "request_key", "提交标识", 64) or None
        store_id = _parse_store_id(data.get("store_id"))
    except DocumentNumberError as error:
        return jsonify(error.payload), error.status
    except ValueError as error:
        return _error(str(error), 400)

    user = get_current_user()
    if not can_access_scope(user, "store", store_id):
        return _error("当前账号无权为该门店录入物流单", 403)
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if request_key:
            existing = conn.execute("""
                SELECT * FROM logistics_shipments WHERE created_by = ? AND request_key = ?
            """, (user["id"], request_key)).fetchone()
            if existing is not None:
                if (
                    existing["store_id"] != store_id
                    or (requested_number and existing["shipment_no"] != requested_number)
                    or any(existing[field] != value for field, value in values.items())
                ):
                    return _error("此表单已保存，请关闭后重新录入", 409)
                return jsonify({"success": True, "data": _serialize_shipment(existing)})

        if not _is_active_store(conn, store_id):
            return _error("所属门店已停用或不存在", 400)
        now = business_now()
        values.setdefault("shipped_date", now.date().isoformat())
        try:
            shipment_no = claim_document_number(conn, "WL", now.date().isoformat(), requested_number)
        except DocumentNumberError as error:
            return jsonify(error.payload), error.status

        cursor = conn.execute("""
            INSERT INTO logistics_shipments (
                shipment_no, store_id, sender_name, sender_address, receiver_name, receiver_phone, receiver_address,
                goods_description, remark, shipping_method, shipping_custom, carrier_name,
                tracking_number, freight_costs, shipped_date, created_by, request_key, created_at, updated_at
            ) VALUES (
                :shipment_no, :store_id, :sender_name, :sender_address, :receiver_name, :receiver_phone, :receiver_address,
                :goods_description, :remark, :shipping_method, :shipping_custom, :carrier_name,
                :tracking_number, :freight_costs, :shipped_date, :created_by, :request_key, :now, :now
            )
        """, {
            **values, "shipment_no": shipment_no, "store_id": store_id, "created_by": user["id"],
            "request_key": request_key, "now": now.strftime("%Y-%m-%d %H:%M:%S"),
        })
        shipment = _find_shipment(conn, cursor.lastrowid)
        return jsonify({"success": True, "data": _serialize_shipment(shipment)}), 201


@logistics_shipments_bp.route("/next-number", methods=["GET"])
@require_admin_permission(_PAGE_PERMISSION)
@require_permission(_WRITE_PERMISSION)
def get_next_shipment_number():
    day = business_now().date().isoformat()
    with get_db() as conn:
        return jsonify({"number": next_document_number(conn, "WL", day), "date": day})


@logistics_shipments_bp.route("/<int:shipment_id>", methods=["PUT"])
@require_admin_permission(_PAGE_PERMISSION)
@require_permission(_WRITE_PERMISSION)
def update_logistics_shipment(shipment_id):
    data = request.get_json(silent=True)
    try:
        values = _shipment_values(data)
        store_id = _parse_store_id(data["store_id"]) if "store_id" in data else None
    except ValueError as error:
        return _error(str(error), 400)

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        shipment = _find_shipment(conn, shipment_id)
        if shipment is None:
            return _error("找不到该物流单或无权访问", 404)
        if store_id is None:
            store_id = shipment["store_id"]
        elif store_id != shipment["store_id"]:
            if not can_access_scope(get_current_user(), "store", store_id):
                return _error("当前账号无权将物流单移到该门店", 403)
            if not _is_active_store(conn, store_id):
                return _error("所属门店已停用或不存在", 400)
        if "receiver_phone" not in data:
            values["receiver_phone"] = shipment["receiver_phone"]
        values.setdefault("shipped_date", shipment["shipped_date"])
        conn.execute("""
            UPDATE logistics_shipments SET
                store_id = :store_id,
                sender_name = :sender_name, sender_address = :sender_address,
                receiver_name = :receiver_name, receiver_phone = :receiver_phone, receiver_address = :receiver_address,
                goods_description = :goods_description, remark = :remark,
                shipping_method = :shipping_method, shipping_custom = :shipping_custom,
                carrier_name = :carrier_name, tracking_number = :tracking_number,
                freight_costs = :freight_costs, shipped_date = :shipped_date, updated_at = :now
            WHERE id = :id
        """, {
            **values, "id": shipment_id, "store_id": store_id,
            "now": business_now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        shipment = _find_shipment(conn, shipment_id)
        return jsonify({"success": True, "data": _serialize_shipment(shipment)})


@logistics_shipments_bp.route("/<int:shipment_id>", methods=["DELETE"])
@require_admin_permission(_PAGE_PERMISSION)
@require_permission(ADMIN_SALES_ORDER_PERMISSIONS["delete"])
def delete_logistics_shipment(shipment_id):
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        shipment = _find_shipment(conn, shipment_id)
        if shipment is None:
            return _error("找不到该物流单或无权访问", 404)
        conn.execute("DELETE FROM logistics_shipments WHERE id = ?", (shipment_id,))

    remove_receipt_image(shipment["receipt_img_url"])
    return jsonify({"success": True, "message": "物流单已删除"})


def _update_receipt(shipment, image_url):
    with get_db() as conn:
        changed = conn.execute("""
            UPDATE logistics_shipments SET receipt_img_url = ?, updated_at = ?
            WHERE id = ? AND store_id = ? AND receipt_img_url = ?
        """, (
            image_url, business_now().strftime("%Y-%m-%d %H:%M:%S"),
            shipment["id"], shipment["store_id"], shipment["receipt_img_url"],
        ))
        return changed.rowcount == 1


@logistics_shipments_bp.route("/<int:shipment_id>/upload_receipt", methods=["POST"])
@require_admin_permission(_PAGE_PERMISSION)
@require_permission("touch.receipt.upload")
def upload_logistics_receipt(shipment_id):
    file = request.files.get("receipt_image")
    if not file:
        return _error("没有找到图片文件", 400)
    with get_db() as conn:
        shipment = _find_shipment(conn, shipment_id)
    if shipment is None:
        return _error("找不到该物流单或无权访问", 404)

    try:
        image_url = replace_receipt_image(
            file, f"{shipment['shipment_no']}_回单", shipment["receipt_img_url"],
            lambda url: _update_receipt(shipment, url),
        )
    except OSError:
        current_app.logger.exception("Unable to save logistics receipt")
        return _error("无法保存回单图片", 500)
    if not image_url:
        return _error("物流单或回单已发生变化，请刷新后重试", 409)
    return jsonify({"success": True, "image_url": image_url})


@logistics_shipments_bp.route("/<int:shipment_id>/receipt", methods=["DELETE"])
@require_admin_permission(_PAGE_PERMISSION)
@require_permission("touch.receipt.delete")
def delete_logistics_receipt(shipment_id):
    with get_db() as conn:
        shipment = _find_shipment(conn, shipment_id)
    if shipment is None:
        return _error("找不到该物流单或无权访问", 404)
    if not _update_receipt(shipment, ""):
        return _error("物流单或回单已发生变化，请刷新后重试", 409)
    remove_receipt_image(shipment["receipt_img_url"])
    return jsonify({"success": True, "message": "回单图片已彻底删除"})
