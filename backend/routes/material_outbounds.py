"""Material outbound drafts created by the employee touch terminal."""

import json
import threading
from datetime import datetime
from decimal import Decimal, InvalidOperation
from math import isfinite
from uuid import uuid4

from flask import Blueprint, Response, current_app, jsonify, request, stream_with_context
from queue import Empty, Queue

from utils.access_scope import accessible_scope_ids, can_access_scope
from utils.auth import (
    admin_permission_granted,
    current_identity,
    get_current_user,
    permission_granted,
    require_admin_permission,
    require_any_admin_permission,
    require_any_permission,
    require_permission,
)
from utils.db import get_db
from utils.document_numbers import configured_document_number
from utils.inventory_document_workflow import record_event, workflow_events
from utils.system_settings import allow_negative_raw_material, attribute_stock_merged, stock_variant_id
from utils.store_visibility import store_is_visible, store_visibility_sql
from utils.notifications import create_audit_notifications, complete_audit_notifications
from utils.permission_catalog import (
    ADMIN_AUDIT_NOTIFICATION_PERMISSIONS,
    ADMIN_ROUTE_BRANCH_PERMISSIONS,
)


material_outbounds_bp = Blueprint(
    "material_outbounds",
    __name__,
    url_prefix="/api",
)

_write_lock = threading.Lock()
_QUANTITY_EPSILON = 0.0000001
_DELETION_NOTIFICATION_TYPE = "material_outbound_delete"
_FINISHED_COMPLETION_NOTIFICATION = "production_inbound_completion"
_OUTBOUND_PAGE_PERMISSION = ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["material_outbounds"]
_DELETE_APPROVAL_PERMISSION = 'admin.inventory.material_outbound.delete_approve'
_PRODUCTION_PURPOSE = "production"
_MATERIAL_ONLY_PURPOSE = "material-only"
_POSTED_OUTBOUND_STATUSES = ("reviewed", "posted")
material_outbound_event_subscribers = set()
material_outbound_event_subscribers_lock = threading.Lock()


def broadcast_material_outbound_event(action, outbound=None, outbound_id=None):
    """向已连接的触屏页面推送原材料出库记录变更事件。"""
    payload = {
        "action": action,
        "outbound": outbound,
        "outboundId": outbound_id if outbound_id is not None else (outbound or {}).get("id"),
    }
    with material_outbound_event_subscribers_lock:
        subscribers = list(material_outbound_event_subscribers)
    for subscriber in subscribers:
        subscriber.put(payload)


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _text(value, max_length=None):
    result = "" if value is None else str(value).strip()
    return result[:max_length] if max_length else result


def _positive_number(value, label, allow_zero=False):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{label}必须是有效数字")
    if allow_zero:
        if number < 0:
            raise ValueError(f"{label}不能小于 0")
    elif number <= 0:
        raise ValueError(f"{label}必须大于 0")
    return float(number)


def _parse_touch_produced_quantity(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return 0.0
    if isinstance(value, bool) or (isinstance(value, str) and "_" in value):
        raise ValueError("预计成品数量（kg）必须是有效数字")
    try:
        decimal_quantity = Decimal(str(value))
        quantity = float(decimal_quantity)
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        raise ValueError("预计成品数量（kg）必须是有效数字") from None
    if not isfinite(quantity) or (quantity == 0 and decimal_quantity != 0):
        raise ValueError("预计成品数量（kg）必须是有效数字")
    if quantity < 0:
        raise ValueError("预计成品数量（kg）不能小于 0")
    return quantity or 0.0


def _touch_produced_quantity(document, linked_inbound):
    if document["source"] != "touch":
        return None
    quantity = document["touch_produced_quantity"]
    if (
        quantity is None
        and document["status"] == "draft"
        and not document["finished_inbound_id"]
        and not linked_inbound
    ):
        # Old drafts kept the touch entry here, but the former combined audit
        # could overwrite it with an actual receipt quantity.
        quantity = document["produced_quantity"]
    if quantity is None:
        return None
    try:
        return _parse_touch_produced_quantity(quantity)
    except ValueError:
        return None


def _finished_inbound_touch_remark(document, quantity):
    if quantity is None:
        return ""
    decimal = Decimal(str(quantity)).normalize()
    amount = format(decimal, "f") if 1e-6 <= quantity < 1e21 else str(decimal).lower()
    quantity_remark = f"预计成品数量：{amount} kg"
    return "｜".join(filter(None, (_text(document["remark"]), quantity_remark)))


def _resolve_purpose(data, fallback=None):
    # Keep accepting an explicit branch from clients using the former flag.
    legacy = None
    if "finishedLinked" in data:
        if type(data["finishedLinked"]) is not bool:
            raise ValueError("是否关联成品入库必须为布尔值")
        legacy = _PRODUCTION_PURPOSE if data["finishedLinked"] else _MATERIAL_ONLY_PURPOSE
    purpose = data.get("purpose", legacy if legacy is not None else fallback)
    if purpose not in (_PRODUCTION_PURPOSE, _MATERIAL_ONLY_PURPOSE):
        raise ValueError("请选择出库用途：生产领料或仅原材料出库")
    if legacy is not None and purpose != legacy:
        raise ValueError("出库用途与关联成品入库选项不一致")
    return purpose


def _optional_int(value, label):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label}无效")


def _decode_ids(value):
    if isinstance(value, list):
        source = value
    else:
        try:
            source = json.loads(value or "[]")
        except (TypeError, ValueError):
            source = []
    result = []
    for item in source:
        try:
            item_id = int(item)
        except (TypeError, ValueError):
            continue
        if item_id not in result:
            result.append(item_id)
    return result


def _operator(conn, default="系统用户"):
    return current_identity(default)[:80]


def _settings_row(conn):
    return conn.execute(
        "SELECT * FROM material_outbound_settings WHERE id = 1"
    ).fetchone()


def _product_row(conn, product_id):
    return conn.execute(
        """
        SELECT product.*, unit.name AS unit_name
        FROM raw_material_products AS product
        LEFT JOIN units AS unit ON unit.id = product.unit_id
        WHERE product.id = ? AND COALESCE(product.enabled, 1) = 1
        """,
        (product_id,),
    ).fetchone()


def _product_variant_details(product, variant_value, fallback_variant_id=0, line_label="原材料出库", *, merged=False):
    try:
        variant_id = int(variant_value or 0)
    except (TypeError, ValueError):
        raise ValueError(f"{line_label}商品规格无效")
    if variant_id < 0:
        raise ValueError(f"{line_label}商品规格无效")
    try:
        fallback_id = int(fallback_variant_id or 0)
    except (TypeError, ValueError):
        fallback_id = 0
    try:
        combinations = json.loads(product["attribute_combinations"] or "[]")
    except (TypeError, ValueError):
        combinations = []
    if not isinstance(combinations, list):
        combinations = []
    if not product["enable_attributes"]:
        if variant_id:
            raise ValueError(f"{line_label}商品没有可用属性")
        return 0, ""
    enabled = [
        item for item in combinations
        if isinstance(item, dict) and item.get("enabled") is not False
    ]
    if enabled and not variant_id and not merged:
        raise ValueError(f"{line_label}请选择商品属性")
    if not variant_id:
        return 0, ""
    selected = next((
        item for item in combinations
        if isinstance(item, dict) and str(item.get("id")) == str(variant_id)
    ), None)
    if selected is None:
        raise ValueError(f"{line_label}商品属性不存在")
    if selected.get("enabled") is False and fallback_id != variant_id:
        raise ValueError(f"{line_label}商品属性已停用")
    return variant_id, str(selected.get("name") or "").strip()


def _material_variant_details(conn, product, value, fallback_variant_id=0, line_label="原材料出库"):
    product = dict(product)
    product.setdefault("enable_attributes", 0)
    product.setdefault("attribute_combinations", "[]")
    return _product_variant_details(
        product, value, fallback_variant_id, line_label,
        merged=attribute_stock_merged(conn),
    )


def _available_material_quantity(conn, product_id, variant_id, warehouse_id, store_id):
    return float(conn.execute(
        """
        SELECT COALESCE(SUM(quantity), 0) FROM stock_balances
        WHERE product_type = 'raw-material' AND product_id = ?
          AND (? OR variant_id = ?) AND warehouse_id = ? AND store_id = ?
        """,
        (product_id, int(attribute_stock_merged(conn)), int(variant_id or 0), warehouse_id, store_id),
    ).fetchone()[0] or 0)


def _warehouse_row(conn, warehouse_id):
    return conn.execute(
        """
        SELECT id, name, store_id, status
        FROM warehouses
        WHERE id = ?
        """,
        (warehouse_id,),
    ).fetchone()


def _present_value(data, keys, fallback=None):
    for key in keys:
        if key in data:
            return data[key]
    return fallback


def _location_rows(conn):
    stores = [
        dict(row)
        for row in conn.execute(
            """
            SELECT id, code, name, status
            FROM stores
            WHERE COALESCE(status, 'active') = 'active'
            ORDER BY id
            """
        ).fetchall()
    ]
    warehouses = []
    for row in conn.execute(
        """
        SELECT id, code, name, store_id, status
        FROM warehouses
        WHERE COALESCE(status, 'active') = 'active'
        ORDER BY id
        """
    ).fetchall():
        item = dict(row)
        item["storeId"] = item.pop("store_id", None)
        warehouses.append(item)
    return stores, warehouses


def _product_options(conn, store_id=None, warehouse_id=None):
    merged = attribute_stock_merged(conn)
    params = [int(merged)]
    stock_join = ""
    if store_id is not None and warehouse_id is not None:
        stock_join = """
            LEFT JOIN (
                SELECT product_id, SUM(quantity) AS current_stock
                FROM stock_balances
                WHERE product_type = 'raw-material'
                  AND (? OR variant_id = 0) AND store_id = ? AND warehouse_id = ?
                GROUP BY product_id
            ) AS balance ON balance.product_id = product.id
        """
        params.extend([store_id, warehouse_id])
    else:
        stock_join = """
            LEFT JOIN (
                SELECT product_id, SUM(quantity) AS current_stock
                FROM stock_balances
                WHERE product_type = 'raw-material' AND (? OR variant_id = 0)
                GROUP BY product_id
            ) AS balance ON balance.product_id = product.id
        """

    rows = conn.execute(
        f"""
        SELECT product.id, product.code, product.name, product.specification,
               product.warehouse_id, product.store_ids,
               product.enable_attributes, product.attribute_combinations,
               unit.name AS unit_name,
               COALESCE(balance.current_stock, 0) AS current_stock
        FROM raw_material_products AS product
        LEFT JOIN units AS unit ON unit.id = product.unit_id
        {stock_join}
        WHERE COALESCE(product.enabled, 1) = 1
        ORDER BY product.name, product.id
        """,
        params,
    ).fetchall()

    products = []
    for row in rows:
        item = dict(row)
        item["warehouseId"] = item.pop("warehouse_id", None)
        item["storeIds"] = _decode_ids(item.pop("store_ids", "[]"))
        item["unit"] = item.pop("unit_name", "") or ""
        item["currentStock"] = float(item.pop("current_stock", 0) or 0)
        item["enableAttributes"] = bool(item.pop("enable_attributes", 0))
        item["attributeStockMerged"] = merged
        try:
            combinations = json.loads(item.pop("attribute_combinations", "[]") or "[]")
        except (TypeError, ValueError):
            combinations = []
        item["attributeCombinations"] = combinations if isinstance(combinations, list) else []
        products.append(item)
    return products


def _remark_tags(conn):
    return [
        row["tag"]
        for row in conn.execute(
            """
            SELECT tag FROM material_remark_tags
            ORDER BY use_count DESC, COALESCE(updated_at, created_at) DESC, id DESC
            LIMIT 40
            """
        ).fetchall()
    ]


def _serialize_settings(conn):
    row = _settings_row(conn)
    data = dict(row) if row else {}
    store_id = data.get("default_store_id")
    warehouse_id = data.get("default_warehouse_id")
    default_product_id = data.get("default_product_id")
    allowed_ids = _decode_ids(data.get("allowed_product_ids"))
    stores, warehouses = _location_rows(conn)
    products = _product_options(conn, store_id, warehouse_id)
    product_map = {item["id"]: item for item in products}
    allowed_products = [
        product_map[product_id]
        for product_id in allowed_ids
        if product_id in product_map
    ]
    default_product = product_map.get(default_product_id)

    configured = bool(
        store_id
        and warehouse_id
        and default_product
        and default_product_id in allowed_ids
    )
    return {
        "defaultStoreId": store_id,
        "defaultWarehouseId": warehouse_id,
        "defaultProductId": default_product_id,
        "allowedProductIds": allowed_ids,
        "deductionStrategy": data.get("deduction_strategy") or "fifo",
        "allowInsufficientDraft": bool(data.get("allow_insufficient_draft", 1)),
        "showCurrentStock": bool(data.get("show_current_stock", 1)),
        "updatedBy": data.get("updated_by") or "",
        "updatedAt": data.get("updated_at"),
        "configured": configured,
        "defaultProduct": default_product,
        "allowedProducts": allowed_products,
        "stores": stores,
        "warehouses": warehouses,
        "products": products,
        "remarkTags": _remark_tags(conn),
    }


def _serialize_item(row):
    item = dict(row)
    item["outboundId"] = item.pop("outbound_id", None)
    item["lineNo"] = item.pop("line_no", 1)
    item["productId"] = item.pop("product_id", None)
    item["variantId"] = item.pop("variant_id", 0) or 0
    item["variantName"] = item.pop("variant_name", "") or ""
    item["productCode"] = item.pop("product_code", "") or ""
    item["productName"] = item.pop("product_name", "") or ""
    item["stockBefore"] = item.pop("stock_before", None)
    item["stockAfter"] = item.pop("stock_after", None)
    item["finishedProductId"] = item.pop("finished_product_id", None)
    item["finishedVariantId"] = item.pop("finished_variant_id", 0) or 0
    item["finishedVariantName"] = item.pop("finished_variant_name", "") or ""
    item["finishedProductCode"] = item.pop("finished_product_code", "") or ""
    item["finishedProductName"] = item.pop("finished_product_name", "") or ""
    item["finishedProductSpecification"] = (
        item.pop("finished_product_specification", "") or ""
    )
    item["finishedProductUnit"] = item.pop("finished_product_unit", "") or ""
    item["finishedWarehouseId"] = item.pop("finished_warehouse_id", None)
    item["finishedWarehouseName"] = item.pop("finished_warehouse_name", "") or ""
    item["finishedQuantity"] = float(item.pop("finished_quantity", 0) or 0)
    item["finishedRemark"] = item.pop("finished_remark", "") or ""
    return item


def _serialize_document(conn, row, include_items=True, viewer=None, include_workflow=False):
    document = dict(row)
    document["documentNo"] = document.pop("document_no", "")
    document["documentDate"] = document.pop("document_date", "")
    document["storeId"] = document.pop("store_id", None)
    document["storeName"] = document.pop("store_name", "") or ""
    document["warehouseId"] = document.pop("warehouse_id", None)
    document["warehouseName"] = document.pop("warehouse_name", "") or ""
    document["totalQuantity"] = float(document.pop("total_quantity", 0) or 0)
    declared_produced_quantity = float(document.pop("produced_quantity", 0) or 0)
    document["createdBy"] = document.pop("created_by", "") or ""
    document["createdAt"] = document.pop("created_at", "") or ""
    document["auditedBy"] = document.pop("audited_by", "") or ""
    document["auditedAt"] = document.pop("audited_at", None)
    linked_inbound = _linked_finished_inbound(conn, row)
    document.pop("touch_produced_quantity", None)
    document["touchProducedQuantity"] = _touch_produced_quantity(row, linked_inbound)
    linked_id = document.pop("finished_inbound_id", None)
    document["hasFinishedInbound"] = bool(linked_inbound or linked_id)
    document["finishedInboundId"] = linked_inbound["id"] if linked_inbound else linked_id
    document["finishedInboundNo"] = linked_inbound["document_no"] if linked_inbound else ""
    document["finishedInboundNeedsCompletion"] = False
    document["finishedProductId"] = document.pop("finished_product_id", None)
    document["finishedProductCode"] = document.pop("finished_product_code", "") or ""
    document["finishedProductName"] = document.pop("finished_product_name", "") or ""
    document["finishedProductSpecification"] = (
        document.pop("finished_product_specification", "") or ""
    )
    document["finishedProductUnit"] = document.pop("finished_product_unit", "") or ""
    document["finishedWarehouseId"] = document.pop("finished_warehouse_id", None)
    document["finishedWarehouseName"] = document.pop("finished_warehouse_name", "") or ""
    document["finishedRemark"] = document.pop("finished_remark", "") or ""
    legacy_linked = bool(document.pop("finished_linked", 1))
    purpose = document.get("purpose")
    if purpose is None and document["status"] in _POSTED_OUTBOUND_STATUSES:
        # Preserve already approved historical branches, but do not infer a
        # decision for a legacy draft from its former default-on flag.
        purpose = _PRODUCTION_PURPOSE if legacy_linked else _MATERIAL_ONLY_PURPOSE
    document["purpose"] = purpose
    document["finishedLinked"] = purpose == _PRODUCTION_PURPOSE
    document.pop("legacy_finished_lines", None)
    finished_inbound_status = ""
    actual_produced_quantity = 0.0
    if linked_inbound and "status" in linked_inbound.keys():
        from routes.stock_inbounds import inbound_needs_completion

        finished_inbound_status = linked_inbound["status"]
        document["finishedInboundNeedsCompletion"] = inbound_needs_completion(conn, linked_inbound)
        if document["finishedLinked"] and finished_inbound_status in ("reviewed", "posted"):
            item_columns = {column["name"] for column in conn.execute("PRAGMA table_info(stock_inbound_items)")}
            if {"inbound_id", "received_qty"}.issubset(item_columns):
                actual_produced_quantity = float(conn.execute(
                    "SELECT COALESCE(SUM(received_qty), 0) FROM stock_inbound_items WHERE inbound_id = ?",
                    (document["finishedInboundId"],),
                ).fetchone()[0] or 0)
    document["declaredProducedQuantity"] = declared_produced_quantity
    document["actualProducedQuantity"] = actual_produced_quantity
    document["finishedInboundStatus"] = finished_inbound_status
    document["finishedInboundZeroProduction"] = bool(
        linked_inbound and finished_inbound_status in ("reviewed", "posted")
        and actual_produced_quantity == 0 and dict(linked_inbound).get("zero_reason")
    )
    document["producedQuantity"] = (
        declared_produced_quantity if document["status"] == "draft" else actual_produced_quantity
    )
    requested_by = document.pop("delete_requested_by", None)
    document["deleteRequestedAt"] = document.pop("delete_requested_at", None)
    document["voidedAt"] = document.pop("voided_at", None)
    document["voidedBy"] = document.pop("voided_by", None)
    can_manage_deletion = bool(viewer and not document["voidedAt"] and _can_delete_outbound(viewer, row))
    can_request_deletion = can_manage_deletion and admin_permission_granted('admin.inventory.material_outbound.delete')
    deletion_pending = bool(document["deleteRequestedAt"])
    document["canRequestDeletion"] = can_request_deletion and not deletion_pending
    document["canWithdrawDeletion"] = bool(
        can_request_deletion and deletion_pending and requested_by == viewer["id"]
    )
    document["canApproveDeletion"] = bool(
        can_manage_deletion and deletion_pending and admin_permission_granted(_DELETE_APPROVAL_PERMISSION)
    )
    document["canRejectDeletion"] = document["canApproveDeletion"]
    if include_workflow:
        events = workflow_events(conn, "material_outbound", row["id"])
        document["workflowEvents"] = events
        last_deletion_event = next((event for event in reversed(events) if event["action"] in (
            "deletion_requested", "deletion_withdrawn", "deletion_rejected", "voided",
        )), None)
        document["deletionRejectionReason"] = (
            last_deletion_event["reason"] if last_deletion_event and last_deletion_event["action"] == "deletion_rejected"
            else ""
        )
    document["updatedAt"] = document.pop("updated_at", None)
    if include_items:
        items = conn.execute(
            """
            SELECT * FROM material_outbound_items
            WHERE outbound_id = ?
            ORDER BY line_no, id
            """,
            (row["id"],),
        ).fetchall()
        document["items"] = [_serialize_item(item) for item in items]
        document["primaryItem"] = document["items"][0] if document["items"] else None
    return document


def _resolve_draft_values(
    conn,
    data,
    existing=None,
    enforce_allowed_products=True,
):
    existing = existing or {}
    settings = _settings_row(conn)
    if not settings:
        raise ValueError("原材料出库设置尚未初始化")

    allowed_ids = _decode_ids(settings["allowed_product_ids"])
    store_id = _optional_int(
        data.get("storeId", existing.get("store_id", settings["default_store_id"])),
        "门店",
    )
    warehouse_id = _optional_int(
        data.get(
            "warehouseId",
            existing.get("warehouse_id", settings["default_warehouse_id"]),
        ),
        "仓库",
    )
    product_id = _optional_int(
        data.get(
            "productId",
            existing.get("product_id", settings["default_product_id"]),
        ),
        "原材料",
    )
    if not store_id or not warehouse_id or not product_id:
        raise ValueError("请先在后台配置默认门店、仓库和原材料")
    if enforce_allowed_products and product_id not in allowed_ids:
        raise ValueError("该原材料未包含在触屏端可操作范围内")

    store = conn.execute(
        "SELECT id, name FROM stores WHERE id = ?",
        (store_id,),
    ).fetchone()
    warehouse = conn.execute(
        "SELECT id, name, store_id FROM warehouses WHERE id = ?",
        (warehouse_id,),
    ).fetchone()
    product = _product_row(conn, product_id)
    if not store:
        raise ValueError("默认门店不存在")
    if not warehouse:
        raise ValueError("默认仓库不存在")
    if int(warehouse["store_id"] or 0) not in (0, store_id):
        raise ValueError("默认仓库不属于所选门店")
    if not product:
        raise ValueError("默认原材料不存在或已停用")
    first_payload = data.get("items")
    first_payload = first_payload[0] if isinstance(first_payload, list) and first_payload else data
    first_payload = first_payload if isinstance(first_payload, dict) else {}
    variant_value = _present_value(
        first_payload, ("variantId", "variant_id"), existing.get("variant_id", 0),
    )
    variant_id, variant_name = _material_variant_details(
        conn, product, variant_value, existing.get("variant_id", 0),
    )

    quantity = _positive_number(
        data.get("quantity", data.get("used", existing.get("quantity"))),
        "原材料出库数量",
    )
    available = _available_material_quantity(conn, product_id, variant_id, warehouse_id, store_id)
    if (
        not bool(settings["allow_insufficient_draft"])
        and not allow_negative_raw_material(conn)
        and float(available or 0) + _QUANTITY_EPSILON < quantity
    ):
        raise ValueError(f"当前库存不足，可用库存为 {float(available or 0):g}")

    return {
        "store_id": store_id,
        "store_name": store["name"] or "",
        "warehouse_id": warehouse_id,
        "warehouse_name": warehouse["name"] or "",
        "product_id": product_id,
        "variant_id": variant_id,
        "variant_name": variant_name,
        "product_code": product["code"] or "",
        "product_name": product["name"] or "",
        "specification": product["specification"] or "",
        "unit": product["unit_name"] or "",
        "quantity": quantity,
        "remark": _text(data.get("remark", existing.get("remark", "")), 200),
        "available_stock": float(available or 0),
    }


def _resolve_draft_items(
    conn,
    data,
    values,
    settings,
    enforce_allowed_products=True,
):
    payloads = data.get("items")
    if not isinstance(payloads, list) or not payloads:
        payloads = [data]

    allowed_ids = _decode_ids(settings["allowed_product_ids"])
    items = []
    requested_by_stock = {}

    for index, payload in enumerate(payloads):
        payload = payload if isinstance(payload, dict) else {}
        fallback_product_id = values["product_id"] if index == 0 else None
        product_id = _optional_int(
            _present_value(
                payload,
                ("productId", "product_id"),
                fallback_product_id,
            ),
            "原材料商品",
        )
        if not product_id:
            raise ValueError(f"第 {index + 1} 行请选择原材料商品")
        if enforce_allowed_products and product_id not in allowed_ids:
            raise ValueError("所选原材料未包含在触屏端可操作范围内")

        product = _product_row(conn, product_id)
        if not product:
            raise ValueError(f"第 {index + 1} 行原材料不存在或已停用")

        fallback_variant = values.get("variant_id", 0) if index == 0 else 0
        variant_id, variant_name = _material_variant_details(
            conn, product, _present_value(payload, ("variantId", "variant_id"), fallback_variant),
            fallback_variant, f"第 {index + 1} 行原材料出库",
        )

        quantity_value = _present_value(
            payload,
            ("quantity", "used"),
            values["quantity"] if index == 0 else None,
        )
        quantity = _positive_number(
            quantity_value,
            f"第 {index + 1} 行原材料出库数量",
        )
        remark = _text(
            _present_value(payload, ("remark",), values["remark"]),
            200,
        )
        stock_key = (product_id, stock_variant_id(conn, variant_id), values["warehouse_id"], values["store_id"])
        requested_by_stock[stock_key] = (
            requested_by_stock.get(stock_key, 0) + quantity
        )
        items.append(
            {
                "existing_id": _optional_int(payload.get("id"), "原材料明细 ID"),
                "product_id": product_id,
                "variant_id": variant_id,
                "variant_name": variant_name,
                "product_code": product["code"] or "",
                "product_name": product["name"] or "",
                "specification": product["specification"] or "",
                "unit": product["unit_name"] or "",
                "quantity": quantity,
                "remark": remark,
            }
        )

    if not bool(settings["allow_insufficient_draft"]) and not allow_negative_raw_material(conn):
        for (product_id, variant_id, warehouse_id, store_id), requested in requested_by_stock.items():
            available = _available_material_quantity(conn, product_id, variant_id, warehouse_id, store_id)
            if float(available or 0) + _QUANTITY_EPSILON < requested:
                raise ValueError(
                    f"原材料库存不足，可用库存为 {float(available or 0):g}"
                )

    return items


def _resolve_admin_document_values(conn, data):
    purpose = _resolve_purpose(data)
    store_id = _optional_int(data.get("storeId"), "门店")
    warehouse_id = _optional_int(data.get("warehouseId"), "仓库")
    if not store_id or not warehouse_id:
        raise ValueError("请选择门店和出库仓库")

    store = conn.execute(
        """
        SELECT id, name, status
        FROM stores
        WHERE id = ?
        """,
        (store_id,),
    ).fetchone()
    warehouse = _warehouse_row(conn, warehouse_id)
    if not store or (store["status"] or "active") != "active":
        raise ValueError("所选门店不存在或已停用")
    if not warehouse or (warehouse["status"] or "active") != "active":
        raise ValueError("所选出库仓库不存在或已停用")
    if int(warehouse["store_id"] or 0) not in (0, store_id):
        raise ValueError("出库仓库不属于当前门店")

    return {
        "store_id": store_id,
        "store_name": store["name"] or "",
        "warehouse_id": warehouse_id,
        "warehouse_name": warehouse["name"] or "",
        "remark": _text(data.get("remark"), 200),
        "purpose": purpose,
    }


def _resolve_admin_items(conn, data, values, settings):
    payloads = data.get("items")
    if not isinstance(payloads, list):
        payloads = []
    payloads = [
        payload if isinstance(payload, dict) else {}
        for payload in payloads
        if isinstance(payload, dict)
    ]
    if not payloads:
        raise ValueError("至少填写一条原材料明细")

    items = []
    requested_by_stock = {}
    for index, payload in enumerate(payloads):
        product_id = _optional_int(
            _present_value(payload, ("productId", "product_id")),
            "原材料商品",
        )
        if not product_id:
            raise ValueError(f"第 {index + 1} 行请选择原材料商品")
        product = _product_row(conn, product_id)
        if not product:
            raise ValueError(f"第 {index + 1} 行原材料不存在或已停用")
        variant_id, variant_name = _material_variant_details(
            conn, product, _present_value(payload, ("variantId", "variant_id"), 0),
            line_label=f"第 {index + 1} 行原材料出库",
        )

        quantity = _positive_number(
            _present_value(payload, ("quantity", "used")),
            f"第 {index + 1} 行原材料出库数量",
        )
        remark = _text(
            _present_value(payload, ("remark",), values["remark"]),
            200,
        )
        stock_key = (product_id, stock_variant_id(conn, variant_id), values["warehouse_id"], values["store_id"])
        requested_by_stock[stock_key] = (
            requested_by_stock.get(stock_key, 0) + quantity
        )
        items.append(
            {
                "product_id": product_id,
                "variant_id": variant_id,
                "variant_name": variant_name,
                "product_code": product["code"] or "",
                "product_name": product["name"] or "",
                "specification": product["specification"] or "",
                "unit": product["unit_name"] or "",
                "quantity": quantity,
                "remark": remark,
            }
        )

    if not bool(settings["allow_insufficient_draft"]) and not allow_negative_raw_material(conn):
        for (product_id, variant_id, warehouse_id, store_id), requested in requested_by_stock.items():
            available = _available_material_quantity(conn, product_id, variant_id, warehouse_id, store_id)
            if float(available or 0) + _QUANTITY_EPSILON < requested:
                raise ValueError(
                    f"原材料库存不足，可用库存为 {float(available or 0):g}"
                )

    return items


def _save_remark_tag(conn, remark):
    if not remark:
        return
    now = _now()
    conn.execute(
        """
        INSERT INTO material_remark_tags (tag, use_count, created_at, updated_at)
        VALUES (?, 1, ?, ?)
        ON CONFLICT(tag) DO UPDATE SET
            use_count = material_remark_tags.use_count + 1,
            updated_at = excluded.updated_at
        """,
        (remark, now, now),
    )


def _insert_draft(conn, values):
    now = _now()
    cursor = conn.execute(
        """
        INSERT INTO material_outbounds (
            document_no, document_date, store_id, store_name,
            warehouse_id, warehouse_name, status, total_quantity,
            produced_quantity, touch_produced_quantity, remark, source, finished_linked,
            created_by, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?, ?, 'touch', 0, ?, ?, ?)
        """,
        (
            f"TEMP-{now.replace('-', '').replace(':', '').replace(' ', '')}-{threading.get_ident()}",
            _today(),
            values["store_id"],
            values["store_name"],
            values["warehouse_id"],
            values["warehouse_name"],
            values["quantity"],
            values["touch_produced_quantity"],
            values["touch_produced_quantity"],
            values["remark"],
            _operator(conn, "触屏员工"),
            now,
            now,
        ),
    )
    outbound_id = cursor.lastrowid
    document_no = configured_document_number(
        conn, "material_outbound", _today(), sequence_value=outbound_id, exclude_id=outbound_id, reserve=True,
    )
    conn.execute(
        "UPDATE material_outbounds SET document_no = ? WHERE id = ?",
        (document_no, outbound_id),
    )
    item_cursor = conn.execute(
        """
        INSERT INTO material_outbound_items (
            outbound_id, line_no, product_id, product_code, product_name,
            specification, unit, quantity, remark, variant_id, variant_name
        ) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            outbound_id,
            values["product_id"],
            values["product_code"],
            values["product_name"],
            values["specification"],
            values["unit"],
            values["quantity"],
            values["remark"],
            values.get("variant_id", 0),
            values.get("variant_name", ""),
        ),
    )
    _save_remark_tag(conn, values["remark"])
    return outbound_id, item_cursor.lastrowid


def _material_item_values(item):
    return (
        item["product_id"],
        item["product_code"],
        item["product_name"],
        item["specification"],
        item["unit"],
        item["quantity"],
        item["remark"],
        item["variant_id"],
        item["variant_name"],
    )


def _insert_material_item(conn, outbound_id, line_no, item):
    conn.execute(
        """
        INSERT INTO material_outbound_items (
            outbound_id, line_no, product_id, product_code, product_name,
            specification, unit, quantity, remark, variant_id, variant_name
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (outbound_id, line_no, *_material_item_values(item)),
    )


def _replace_material_items(conn, outbound_id, items, old_items):
    # Keep unrelated legacy finished snapshots on existing raw rows. A caller
    # identifying an old line may only match it within this outbound and for
    # the same original material and variant.
    unmatched = {item["id"]: item for item in old_items}
    explicitly_referenced = {item["existing_id"] for item in items if item["existing_id"] is not None}
    for line_no, item in enumerate(items, start=1):
        previous = unmatched.get(item["existing_id"])
        identity = (item["product_id"], item["variant_id"])
        if previous and (previous["product_id"], previous["variant_id"] or 0) != identity:
            previous = None
        if item["existing_id"] is None:
            previous = next((
                row for row in unmatched.values()
                if row["id"] not in explicitly_referenced
                and (row["product_id"], row["variant_id"] or 0) == identity
            ), None)
        if previous is None:
            _insert_material_item(conn, outbound_id, line_no, item)
        else:
            conn.execute(
                """
                UPDATE material_outbound_items SET line_no = ?, product_id = ?, product_code = ?,
                    product_name = ?, specification = ?, unit = ?, quantity = ?, remark = ?,
                    variant_id = ?, variant_name = ?
                WHERE id = ? AND outbound_id = ?
                """,
                (line_no, *_material_item_values(item), previous["id"], outbound_id),
            )
            del unmatched[previous["id"]]
        _save_remark_tag(conn, item["remark"])
    # A removed or replaced raw line no longer belongs in the live document.
    # Keep its old finished-product details for history, not as receipt inputs.
    legacy_lines = []
    for row in unmatched.values():
        details = {key: row[key] for key in row.keys() if key.startswith("finished_")}
        if any(details.values()):
            legacy_lines.append({
                "id": row["id"],
                "line_no": row["line_no"],
                "product_id": row["product_id"],
                "variant_id": row["variant_id"],
                **details,
            })
    if legacy_lines:
        history = json.loads(conn.execute(
            "SELECT legacy_finished_lines FROM material_outbounds WHERE id = ?", (outbound_id,),
        ).fetchone()[0])
        conn.execute(
            "UPDATE material_outbounds SET legacy_finished_lines = ? WHERE id = ?",
            (json.dumps(history + legacy_lines, ensure_ascii=False), outbound_id),
        )
    conn.executemany(
        "DELETE FROM material_outbound_items WHERE id = ? AND outbound_id = ?",
        ((item_id, outbound_id) for item_id in unmatched),
    )


def _insert_admin_draft(conn, values, items, document_date):
    now = _now()
    cursor = conn.execute(
        """
        INSERT INTO material_outbounds (
            document_no, document_date, store_id, store_name,
            warehouse_id, warehouse_name, status, total_quantity,
            remark, source, purpose, finished_linked, created_by, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?, 'admin', ?, ?, ?, ?, ?)
        """,
        (
            f"TEMP-{now.replace('-', '').replace(':', '').replace(' ', '')}-{threading.get_ident()}",
            document_date,
            values["store_id"],
            values["store_name"],
            values["warehouse_id"],
            values["warehouse_name"],
            sum(item["quantity"] for item in items),
            values["remark"],
            values["purpose"],
            int(values["purpose"] == _PRODUCTION_PURPOSE),
            _operator(conn),
            now,
            now,
        ),
    )
    outbound_id = cursor.lastrowid
    document_no = configured_document_number(
        conn, "material_outbound", _today(), sequence_value=outbound_id, exclude_id=outbound_id, reserve=True,
    )
    conn.execute(
        "UPDATE material_outbounds SET document_no = ? WHERE id = ?",
        (document_no, outbound_id),
    )
    for line_no, item in enumerate(items, start=1):
        _insert_material_item(conn, outbound_id, line_no, item)
        _save_remark_tag(conn, item["remark"])
    return outbound_id


def _post_inventory(conn, document, item):
    quantity_needed = float(item["quantity"] or 0)
    merged = attribute_stock_merged(conn)
    selected_variant_id = int(item["variant_id"] or 0)
    variant_filter = stock_variant_id(conn, selected_variant_id)
    balances = conn.execute(
        """
        SELECT balance.*,
               COALESCE(MIN(movement.created_at), balance.updated_at, '') AS first_in_at
        FROM stock_balances AS balance
        LEFT JOIN stock_movements AS movement
          ON movement.movement_type = 'in'
         AND movement.source_type <> 'material_outbound_reversal'
         AND movement.product_type = balance.product_type
         AND movement.product_id = balance.product_id
         AND COALESCE(movement.variant_id, 0) = COALESCE(balance.variant_id, 0)
         AND movement.warehouse_id = balance.warehouse_id
         AND movement.store_id = balance.store_id
         AND movement.bin_code = balance.bin_code
         AND movement.batch_no = balance.batch_no
        WHERE balance.product_type = 'raw-material'
          AND balance.product_id = ?
          AND (? = 1 OR balance.variant_id = ?)
          AND balance.warehouse_id = ?
          AND balance.store_id = ?
          AND balance.quantity > 0
        GROUP BY balance.id
        ORDER BY first_in_at ASC, balance.id ASC
        """,
        (
            item["product_id"],
            int(merged),
            selected_variant_id,
            document["warehouse_id"],
            document["store_id"],
        ),
    ).fetchall()
    stock_before = float(conn.execute(
        """
        SELECT COALESCE(SUM(quantity), 0) FROM stock_balances
        WHERE product_type = 'raw-material' AND product_id = ?
          AND (? = 1 OR variant_id = ?) AND warehouse_id = ? AND store_id = ?
        """,
        (
            item["product_id"], int(merged), selected_variant_id,
            document["warehouse_id"], document["store_id"],
        ),
    ).fetchone()[0])
    negative_allowed = allow_negative_raw_material(conn)
    if (
        not negative_allowed
        and Decimal(str(stock_before)).quantize(Decimal("0.0000001"))
        < Decimal(str(quantity_needed)).quantize(Decimal("0.0000001"))
    ):
        raise ValueError(
            f'{item["product_name"]}库存不足，需要 {quantity_needed:g}，'
            f"当前可用 {stock_before:g}"
        )

    now = _now()
    remaining = quantity_needed
    for balance in balances:
        if remaining <= 0:
            break
        balance_quantity = float(balance["quantity"] or 0)
        deducted = min(balance_quantity, remaining)
        conn.execute(
            """
            UPDATE stock_balances
            SET quantity = quantity - ?, updated_at = ?
            WHERE id = ?
            """,
            (deducted, now, balance["id"]),
        )
        conn.execute(
            """
            INSERT INTO stock_movements (
                movement_type, receipt_type, source_type, source_document_id,
                source_document_no, source_item_id, product_type,
                product_id, variant_id, warehouse_id, store_id, bin_code, batch_no,
                quantity, unit_price, tax_rate, total_amount, created_at
            ) VALUES (
                'out', 'raw-material', 'material_outbound', ?, ?, ?, 'raw-material',
                ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?
            )
            """,
            (
                document["id"],
                document["document_no"],
                item["id"],
                item["product_id"],
                balance["variant_id"] or 0,
                document["warehouse_id"],
                document["store_id"],
                balance["bin_code"] or "",
                balance["batch_no"] or "",
                deducted,
                now,
            ),
        )
        remaining -= deducted
    shortfall = round(remaining, 7)
    if shortfall > 0:
        # There is no physical lot for the missing quantity. Keep it in a separate
        # empty-lot balance so later receipts reduce the same warehouse total and
        # reversal can restore the exact outbound allocation.
        conn.execute(
            """
            INSERT INTO stock_balances (
                product_type, product_id, variant_id, warehouse_id, store_id,
                bin_code, batch_no, quantity, updated_at
            ) VALUES ('raw-material', ?, ?, ?, ?, '', '', ?, ?)
            ON CONFLICT(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
            DO UPDATE SET quantity = stock_balances.quantity + excluded.quantity,
                          updated_at = excluded.updated_at
            """,
            (
                item["product_id"], variant_filter, document["warehouse_id"], document["store_id"],
                -shortfall, now,
            ),
        )
        conn.execute(
            """
            INSERT INTO stock_movements (
                movement_type, receipt_type, source_type, source_document_id,
                source_document_no, source_item_id, product_type,
                product_id, variant_id, warehouse_id, store_id, bin_code, batch_no,
                quantity, unit_price, tax_rate, total_amount, created_at
            ) VALUES (
                'out', 'raw-material', 'material_outbound', ?, ?, ?, 'raw-material',
                ?, ?, ?, ?, '', '', ?, NULL, NULL, NULL, ?
            )
            """,
            (
                document["id"], document["document_no"], item["id"],
                item["product_id"], variant_filter, document["warehouse_id"], document["store_id"],
                shortfall, now,
            ),
        )
    conn.execute("DELETE FROM stock_balances WHERE ABS(quantity) < 0.0000001")
    stock_after = stock_before - quantity_needed
    if abs(stock_after) < _QUANTITY_EPSILON:
        stock_after = 0.0
    # Save each line's balance in the same transaction as its FIFO deduction.
    conn.execute(
        """
        UPDATE material_outbound_items SET stock_before = ?, stock_after = ?
        WHERE id = ?
        """,
        (stock_before, stock_after, item["id"]),
    )


def _outbound_movements(conn, document, *, active_only=True):
    active = """
        AND NOT EXISTS (
            SELECT 1 FROM stock_movements AS reversal
            WHERE reversal.reversal_of_movement_id = original.id
        )
    """ if active_only else ""
    return conn.execute(
        f"""
        SELECT original.* FROM stock_movements AS original
        WHERE original.movement_type = 'out'
          AND original.receipt_type = 'raw-material' AND original.product_type = 'raw-material'
          AND original.source_document_id = ?
          AND original.source_document_no = ?
          AND original.source_type IN ('material_outbound', 'legacy')
          {active}
        ORDER BY original.id
        """,
        (document["id"], document["document_no"]),
    ).fetchall()


def _reverse_inventory(conn, document, *, preserve_snapshots=False):
    movements = _outbound_movements(conn, document)
    if not movements:
        raise ValueError("该出库单没有对应的库存流水，无法反审核")

    now = _now()
    for movement in movements:
        quantity = float(movement["quantity"])
        if not isfinite(quantity) or quantity <= 0:
            raise ValueError("原材料出库流水数量异常，无法冲销")
        scope = (
            movement["product_type"], movement["product_id"], movement["variant_id"] or 0,
            movement["warehouse_id"], movement["store_id"], movement["bin_code"] or "", movement["batch_no"] or "",
        )
        conn.execute(
            """
            INSERT INTO stock_balances (
                product_type, product_id, variant_id, warehouse_id, store_id,
                bin_code, batch_no, quantity, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
            DO UPDATE SET quantity = stock_balances.quantity + excluded.quantity,
                          updated_at = excluded.updated_at
            """,
            (*scope, quantity, now),
        )
        conn.execute(
            """
            INSERT INTO stock_movements (
                movement_type, receipt_type, source_type, source_document_id,
                source_document_no, source_item_id, product_type, product_id, variant_id,
                warehouse_id, store_id, bin_code, batch_no, quantity, created_at, reversal_of_movement_id
            ) VALUES ('in', 'raw-material', 'material_outbound_reversal', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (document["id"], document["document_no"], movement["source_item_id"],
             *scope, quantity, now, movement["id"]),
        )
    if not preserve_snapshots:
        conn.execute(
            """
            UPDATE material_outbound_items SET stock_before = NULL, stock_after = NULL
            WHERE outbound_id = ?
            """,
            (document["id"],),
        )


def _linked_finished_inbound(conn, document, *, strict=False):
    """Resolve the authoritative source link, including old outbound-side links."""
    inbound_id = document["finished_inbound_id"]
    columns = {column["name"] for column in conn.execute("PRAGMA table_info(stock_inbounds)")}
    if "source_material_outbound_id" in columns:
        inbound = conn.execute(
            "SELECT * FROM stock_inbounds WHERE source_material_outbound_id = ?",
            (document["id"],),
        ).fetchone()
        if inbound:
            if strict and inbound_id is not None and inbound_id != inbound["id"]:
                raise ValueError("关联的成品入库单来源不匹配")
            return inbound

    if not inbound_id:
        return None

    inbound = conn.execute(
        "SELECT * FROM stock_inbounds WHERE id = ?",
        (inbound_id,),
    ).fetchone()
    if inbound and (
        "source_material_outbound_id" not in columns
        or inbound["source_material_outbound_id"] in (None, document["id"])
    ):
        return inbound
    if strict:
        raise ValueError("关联的成品入库单不存在或来源不匹配")
    return None


def _complete_finished_inbound_notifications(conn, inbound_id):
    for notification_type in (_FINISHED_COMPLETION_NOTIFICATION, "production_inbound", "stock_inbound"):
        complete_audit_notifications(conn, notification_type, inbound_id)


def _restart_receipt_warehouse_scope(conn, document, inbound):
    warehouse_id = inbound["warehouse_id"]
    if not warehouse_id:
        return None, set()
    warehouse_ids = {warehouse_id}
    warehouse_ids.update(
        item["warehouse_id"] for item in conn.execute(
            "SELECT warehouse_id FROM stock_inbound_items WHERE inbound_id = ?",
            (inbound["id"],),
        ) if item["warehouse_id"]
    )
    for value in warehouse_ids:
        warehouse = _warehouse_row(conn, value)
        if (
            not warehouse
            or (warehouse["status"] or "active") != "active"
            or warehouse["store_id"] != document["store_id"]
        ):
            return None, set()
    return warehouse_id, warehouse_ids


def _create_finished_inbound_draft(conn, document, touch_produced_quantity):
    """Prepare a receipt for completion, or reactivate the same cancelled one."""
    from routes.stock_inbounds import _inbound_has_stock_movements

    existing = _linked_finished_inbound(conn, document, strict=True)
    now = _now()
    warehouse_ids = set()
    if existing:
        inbound_id = existing["id"]
        document_no = existing["document_no"]
        if (
            existing["receipt_type"] != "finished-product"
            or existing["document_source"] != "production"
            or existing["purchase_order_id"]
            or existing["store_id"] != document["store_id"]
        ):
            raise ValueError("关联的成品入库单类型或门店不匹配")
        if existing["status"] != "cancelled" or _inbound_has_stock_movements(conn, existing):
            raise ValueError("关联的成品入库单尚未撤回，不能重新流转")
        warehouse_id, warehouse_ids = _restart_receipt_warehouse_scope(conn, document, existing)
        conn.execute(
            """
            UPDATE stock_inbounds SET warehouse_id = ?, status = 'draft', needs_completion = 1,
                source_material_outbound_id = ?,
                source_material_outbound_no = COALESCE(NULLIF(source_material_outbound_no, ''), ?),
                posted_at = NULL, submitted_by = NULL, submitted_at = NULL, updated_at = ?, version = version + 1
            WHERE id = ?
            """,
            (warehouse_id, document["id"], document["document_no"], now, inbound_id),
        )
        if warehouse_id is None:
            conn.execute(
                "UPDATE stock_inbound_items SET warehouse_id = NULL WHERE inbound_id = ?",
                (inbound_id,),
            )
        _complete_finished_inbound_notifications(conn, inbound_id)
    else:
        cursor = conn.execute(
            """
            INSERT INTO stock_inbounds (
                document_no, document_date, receipt_type, store_id,
                document_source, source_material_outbound_id, source_material_outbound_no,
                workshop, inspector, quality_no, remark, attachments, needs_completion, status,
                total_quantity, total_tax, total_amount, created_at, updated_at
            ) VALUES (?, ?, 'finished-product', ?, 'production', ?, ?,
                      '', '', '', ?, '[]', 1, 'draft', 0, 0, 0, ?, ?)
            """,
            (
                f"TEMP-PRODUCTION-{document['id']}-{uuid4().hex}",
                document["document_date"], document["store_id"],
                document["id"], document["document_no"],
                _finished_inbound_touch_remark(document, touch_produced_quantity), now, now,
            ),
        )
        inbound_id = cursor.lastrowid
        document_no = configured_document_number(
            conn, "stock_inbound", document["document_date"],
            sequence_value=inbound_id, exclude_id=inbound_id, reserve=True,
        )
        conn.execute(
            "UPDATE stock_inbounds SET document_no = ? WHERE id = ?",
            (document_no, inbound_id),
        )
    inbound = conn.execute(
        "SELECT * FROM stock_inbounds WHERE id = ?", (inbound_id,),
    ).fetchone()
    record_event(conn, "stock_inbound", inbound_id, "source-audited", version=inbound["version"],
                 snapshot={"sourceMaterialOutboundId": document["id"], "sourceMaterialOutboundNo": document["document_no"]})
    create_audit_notifications(
        conn,
        _FINISHED_COMPLETION_NOTIFICATION,
        inbound_id,
        document_no,
        f"生产完工入库单 {document_no} 待补齐，来源原材料出库单 {document['document_no']}",
        event_version=f"source-audit:{inbound['version']}",
        recipient_scope=[("store", document["store_id"])] + [
            ("warehouse", warehouse_id) for warehouse_id in sorted(warehouse_ids)
        ],
    )
    return inbound


def _reverse_finished_inbound(conn, document, *, source_voided=False):
    from routes.stock_inbounds import _inbound_has_stock_movements

    inbound = _linked_finished_inbound(conn, document, strict=True)
    if not inbound:
        return
    if inbound["status"] in ("reviewed", "posted"):
        raise ValueError("关联的成品入库单已审核，请先反审核成品入库单后再撤回原材料出库")
    if inbound["status"] not in ("draft", "pending", "reviewing", "cancelled"):
        raise ValueError("关联的成品入库单状态不允许撤回")
    if _inbound_has_stock_movements(conn, inbound):
        raise ValueError("关联的成品入库单仍有库存流水，不能撤回")
    inbound_id = inbound["id"]
    changed = conn.execute(
        """
        UPDATE stock_inbounds SET status = 'cancelled', posted_at = NULL, submitted_by = NULL, submitted_at = NULL,
            source_material_outbound_id = ?,
            source_material_outbound_no = COALESCE(NULLIF(source_material_outbound_no, ''), ?),
            updated_at = ?, version = version + 1
        WHERE id = ? AND (status <> 'cancelled' OR ?
            OR source_material_outbound_id IS NULL OR COALESCE(source_material_outbound_no, '') = '')
        """,
        (document["id"], document["document_no"], _now(), inbound_id, int(source_voided)),
    )
    if changed.rowcount:
        record_event(conn, "stock_inbound", inbound_id, "source-voided" if source_voided else "source-withdrawn",
                     version=inbound["version"] + 1,
                     snapshot={"sourceMaterialOutboundId": document["id"], "sourceMaterialOutboundNo": document["document_no"]})
    _complete_finished_inbound_notifications(conn, inbound_id)


def _deletion_ids(data, field="ids"):
    ids = data.get(field) if isinstance(data, dict) else None
    if not isinstance(ids, list) or len(ids) > 1000 or any(
        type(item) is not int or not 0 < item < 2**63 for item in ids
    ):
        raise ValueError("单据选择无效")
    return list(dict.fromkeys(ids))


def _deletion_documents(conn, ids):
    placeholders = ",".join("?" for _ in ids)
    records = conn.execute(
        f"SELECT * FROM material_outbounds WHERE id IN ({placeholders})",
        ids,
    ).fetchall()
    if len(records) != len(ids):
        raise ValueError("部分单据已不存在，请刷新后重新选择")
    return records


def _outbound_scope(document):
    return (("store", document["store_id"]), ("warehouse", document["warehouse_id"]))


def _can_delete_outbound(user, document):
    return user.get("canAccessAdmin") and (
        user.get("isSuperAdmin") or _OUTBOUND_PAGE_PERMISSION in (user.get("permissions") or ())
    ) and all(
        can_access_scope(user, scope_type, scope_id)
        for scope_type, scope_id in _outbound_scope(document)
    )


def _deletion_forbidden():
    return jsonify({"success": False, "message": "无权操作该单据所属门店或仓库"}), 403


def _broadcast_deletion_changes(ids, action):
    if len(ids) == 1:
        broadcast_material_outbound_event(action, outbound_id=ids[0])
    elif ids:
        broadcast_material_outbound_event("batch-changed")


def _outbound_workflow_snapshot(conn, document):
    return {
        "documentNo": document["document_no"], "status": document["status"], "purpose": document["purpose"],
        "storeId": document["store_id"], "warehouseId": document["warehouse_id"], "remark": document["remark"],
        "auditedBy": document["audited_by"], "auditedAt": document["audited_at"],
        "items": [dict(item) for item in conn.execute(
            """
            SELECT id, line_no, product_id, product_code, product_name, variant_id, variant_name,
                   quantity, remark, stock_before, stock_after
            FROM material_outbound_items WHERE outbound_id = ? ORDER BY line_no, id
            """,
            (document["id"],),
        )],
    }


def _delete_document(conn, document, *, reverse_stock=False):
    if document["voided_at"]:
        raise ValueError("已作废留档的出库单不能再删除")
    outbound_id = document["id"]
    if not reverse_stock and _outbound_movements(conn, document):
        raise ValueError("出库单仍有未冲销的库存流水，不能删除")
    archive = reverse_stock or bool(
        _outbound_movements(conn, document, active_only=False)
        or _linked_finished_inbound(conn, document)
        or document["audited_at"]
    )
    _reverse_finished_inbound(conn, document, source_voided=archive)
    if archive:
        snapshot = _outbound_workflow_snapshot(conn, document)
        if reverse_stock:
            _reverse_inventory(conn, document, preserve_snapshots=True)
        now = _now()
        conn.execute(
            """
            UPDATE material_outbounds SET status = 'cancelled', voided_at = ?, voided_by = ?, purpose = COALESCE(purpose, ?),
                delete_requested_by = NULL, delete_requested_at = NULL, updated_at = ?, version = version + 1
            WHERE id = ?
            """,
            (now, _operator(conn),
             (_PRODUCTION_PURPOSE if document["finished_linked"] else _MATERIAL_ONLY_PURPOSE) if reverse_stock else None,
             now, outbound_id),
        )
        record_event(conn, "material_outbound", outbound_id, "voided", snapshot=snapshot)
    else:
        conn.execute("DELETE FROM material_outbound_items WHERE outbound_id = ?", (outbound_id,))
        conn.execute("DELETE FROM material_outbounds WHERE id = ?", (outbound_id,))
    complete_audit_notifications(conn, "material_outbound", outbound_id)
    complete_audit_notifications(conn, _DELETION_NOTIFICATION_TYPE, outbound_id)
    return "voided" if archive else "deleted"


@material_outbounds_bp.route("/material-outbound-settings", methods=["GET"])
@require_any_permission("touch.material.read", _OUTBOUND_PAGE_PERMISSION)
def get_material_outbound_settings():
    if not permission_granted("touch.material.read") and not admin_permission_granted(_OUTBOUND_PAGE_PERMISSION):
        return jsonify({"success": False, "message": "当前账号无权查看原材料出库设置"}), 403
    with get_db() as conn:
        return jsonify(_serialize_settings(conn))


@material_outbounds_bp.route("/material-outbound-settings", methods=["PUT"])
@require_admin_permission('admin.inventory.material_outbound.settings')
def update_material_outbound_settings():
    data = request.get_json(silent=True) or {}
    try:
        store_id = _optional_int(data.get("defaultStoreId"), "默认门店")
        warehouse_id = _optional_int(data.get("defaultWarehouseId"), "默认仓库")
        default_product_id = _optional_int(data.get("defaultProductId"), "默认原材料")
        allowed_ids = _decode_ids(data.get("allowedProductIds"))
        if not store_id or not warehouse_id or not default_product_id:
            raise ValueError("默认门店、仓库和原材料不能为空")
        if default_product_id not in allowed_ids:
            raise ValueError("默认原材料必须包含在可操作原材料中")

        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                store = conn.execute(
                    "SELECT 1 FROM stores WHERE id = ?",
                    (store_id,),
                ).fetchone()
                warehouse = conn.execute(
                    "SELECT store_id FROM warehouses WHERE id = ?",
                    (warehouse_id,),
                ).fetchone()
                if not store:
                    raise ValueError("默认门店不存在")
                if not warehouse:
                    raise ValueError("默认仓库不存在")
                if int(warehouse["store_id"] or 0) not in (0, store_id):
                    raise ValueError("默认仓库不属于所选门店")
                for product_id in allowed_ids:
                    if not _product_row(conn, product_id):
                        raise ValueError(f"原材料 ID {product_id} 不存在或已停用")

                now = _now()
                conn.execute(
                    """
                    UPDATE material_outbound_settings SET
                        default_store_id = ?, default_warehouse_id = ?,
                        default_product_id = ?, allowed_product_ids = ?,
                        deduction_strategy = 'fifo',
                        allow_insufficient_draft = ?,
                        show_current_stock = ?, updated_by = ?, updated_at = ?
                    WHERE id = 1
                    """,
                    (
                        store_id,
                        warehouse_id,
                        default_product_id,
                        json.dumps(allowed_ids, ensure_ascii=False),
                        int(bool(data.get("allowInsufficientDraft", True))),
                        int(bool(data.get("showCurrentStock", True))),
                        _operator(conn),
                        now,
                    ),
                )
                conn.commit()
                broadcast_material_outbound_event("settings-updated")
                return jsonify(
                    {
                        "success": True,
                        "message": "触屏端原材料出库设置已保存",
                        "settings": _serialize_settings(conn),
                    }
                )
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception as exc:
        return jsonify(
            {"success": False, "message": "保存设置失败", "detail": str(exc)}
        ), 500


@material_outbounds_bp.route("/material-outbounds/events", methods=["GET"])
@require_permission("touch.material.read")
def material_outbound_events():
    """通过 SSE 推送原材料出库记录变化。"""
    subscriber = Queue()
    with material_outbound_event_subscribers_lock:
        material_outbound_event_subscribers.add(subscriber)

    def event_stream():
        yield "retry: 3000\nevent: connected\ndata: {}\n\n"
        try:
            while True:
                try:
                    payload = subscriber.get(timeout=20)
                    data = json.dumps(payload, ensure_ascii=False)
                    yield f"event: material-outbound-change\ndata: {data}\n\n"
                except Empty:
                    yield ": keep-alive\n\n"
        finally:
            with material_outbound_event_subscribers_lock:
                material_outbound_event_subscribers.discard(subscriber)

    return Response(
        stream_with_context(event_stream()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@material_outbounds_bp.route("/material-outbounds", methods=["GET"])
@require_any_permission("touch.material.read", _OUTBOUND_PAGE_PERMISSION)
def list_material_outbounds():
    status = _text(request.args.get("status"), 20)
    start_date = _text(request.args.get("startDate"), 10)
    end_date = _text(request.args.get("endDate"), 10)
    limit = request.args.get("limit", default=200, type=int)
    limit = min(max(limit or 200, 1), 1000)
    viewer = get_current_user()
    admin_view = request.args.get("view") == "admin" or not permission_granted("touch.material.read")
    if admin_view and not admin_permission_granted(_OUTBOUND_PAGE_PERMISSION):
        return _deletion_forbidden()

    with get_db() as conn:
        sql = "SELECT * FROM material_outbounds WHERE 1 = 1" + store_visibility_sql("store_id")
        params = []
        if status:
            sql += " AND status = ?"
            params.append(status)
        if start_date:
            sql += " AND document_date >= ?"
            params.append(start_date)
        if end_date:
            sql += " AND document_date <= ?"
            params.append(end_date)
        if admin_view:
            for scope_type in ("store", "warehouse"):
                scope_ids = accessible_scope_ids(viewer, scope_type)
                if scope_ids is None:
                    continue
                if not scope_ids:
                    return jsonify([])
                placeholders = ",".join("?" for _ in scope_ids)
                sql += f" AND {scope_type}_id IN ({placeholders})"
                params.extend(scope_ids)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        return jsonify([_serialize_document(conn, row, viewer=viewer) for row in rows])


@material_outbounds_bp.route("/material-outbounds/<int:outbound_id>", methods=["GET"])
@require_any_permission("touch.material.read", _OUTBOUND_PAGE_PERMISSION)
def get_material_outbound(outbound_id):
    viewer = get_current_user()
    admin_view = request.args.get("view") == "admin" or not permission_granted("touch.material.read")
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM material_outbounds WHERE id = ?",
            (outbound_id,),
        ).fetchone()
        if not row:
            return jsonify({"success": False, "message": "原材料出库单不存在"}), 404
        if not store_is_visible(conn, row["store_id"]):
            return jsonify({"success": False, "message": "所属门店已停用"}), 404
        if admin_view and not _can_delete_outbound(viewer, row):
            return _deletion_forbidden()
        return jsonify(_serialize_document(conn, row, viewer=viewer, include_workflow=admin_view))


@material_outbounds_bp.route("/material-outbounds/admin", methods=["POST"])
@require_admin_permission('admin.inventory.material_outbound.create')
def create_admin_material_outbound():
    data = request.get_json(silent=True) or {}
    try:
        if not isinstance(data, dict):
            raise ValueError("原材料出库参数无效")
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                document_date = _text(data.get("documentDate", _today()), 10)
                try:
                    datetime.strptime(document_date, "%Y-%m-%d")
                except (TypeError, ValueError):
                    raise ValueError("单据日期格式应为 YYYY-MM-DD")

                values = _resolve_admin_document_values(conn, data)
                if not _can_delete_outbound(get_current_user(), values):
                    return _deletion_forbidden()
                settings = _settings_row(conn)
                if not settings:
                    raise ValueError("原材料出库设置尚未初始化")
                items = _resolve_admin_items(conn, data, values, settings)
                outbound_id = _insert_admin_draft(conn, values, items, document_date)
                row = conn.execute(
                    "SELECT * FROM material_outbounds WHERE id = ?",
                    (outbound_id,),
                ).fetchone()
                material_outbound = _serialize_document(conn, row)
                create_audit_notifications(
                    conn,
                    "material_outbound",
                    outbound_id,
                    row["document_no"],
                    f"原材料出库单 {row['document_no']} 已提交，请及时审核。",
                )
                conn.commit()
                broadcast_material_outbound_event(
                    "created",
                    outbound=material_outbound,
                )
                return jsonify(
                    {
                        "success": True,
                        "message": "原材料出库草稿已保存，等待管理员审核",
                        "materialOutbound": material_outbound,
                    }
                ), 201
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception as exc:
        return jsonify(
            {
                "success": False,
                "message": "保存后台原材料出库草稿失败",
                "detail": str(exc),
            }
        ), 500


@material_outbounds_bp.route("/material-outbounds", methods=["POST"])
@require_permission("touch.material.create")
def create_material_outbound():
    data = request.get_json(silent=True) or {}
    try:
        if not isinstance(data, dict):
            raise ValueError("原材料出库参数无效")
        touch_produced_quantity = _parse_touch_produced_quantity(data.get("producedQuantity"))
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                values = _resolve_draft_values(conn, data)
                values["touch_produced_quantity"] = touch_produced_quantity
                outbound_id, _item_id = _insert_draft(conn, values)
                row = conn.execute(
                    "SELECT * FROM material_outbounds WHERE id = ?",
                    (outbound_id,),
                ).fetchone()
                material_outbound = _serialize_document(conn, row)
                create_audit_notifications(
                    conn,
                    "material_outbound",
                    outbound_id,
                    row["document_no"],
                    f"原材料出库单 {row['document_no']} 已提交，请及时审核。",
                )
                conn.commit()
                broadcast_material_outbound_event(
                    "created",
                    outbound=material_outbound,
                )
                return jsonify(
                    {
                        "success": True,
                        "message": "原材料出库草稿已提交，等待管理员审核",
                        "materialOutbound": material_outbound,
                    }
                ), 201
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception as exc:
        return jsonify(
            {"success": False, "message": "提交原材料出库草稿失败", "detail": str(exc)}
        ), 500


@material_outbounds_bp.route("/material-outbounds/<int:outbound_id>", methods=["PUT"])
@require_admin_permission('admin.inventory.material_outbound.edit')
def update_material_outbound(outbound_id):
    data = request.get_json(silent=True) or {}
    try:
        if not isinstance(data, dict):
            raise ValueError("原材料出库参数无效")
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM material_outbounds WHERE id = ?",
                    (outbound_id,),
                ).fetchone()
                if not row:
                    return jsonify(
                        {"success": False, "message": "原材料出库单不存在"}
                    ), 404
                if row["status"] != "draft":
                    return jsonify(
                        {"success": False, "message": "只有草稿状态可以修改"}
                    ), 409
                if not _can_delete_outbound(get_current_user(), row):
                    return _deletion_forbidden()
                touch_produced_quantity = None
                purpose = row["purpose"]
                if row["source"] == "touch" and "producedQuantity" in data:
                    touch_produced_quantity = _parse_touch_produced_quantity(data["producedQuantity"])
                if row["source"] == "admin":
                    purpose = _resolve_purpose(data, fallback=purpose)
                old_items = conn.execute(
                    """
                    SELECT * FROM material_outbound_items
                    WHERE outbound_id = ?
                    ORDER BY line_no, id
                    """,
                    (outbound_id,),
                ).fetchall()
                existing = dict(row)
                if old_items:
                    existing.update(dict(old_items[0]))
                    if row["source"] == "touch":
                        existing["remark"] = row["remark"]
                document_date = _text(
                    data.get("documentDate", existing.get("document_date", _today())),
                    10,
                )
                try:
                    datetime.strptime(document_date, "%Y-%m-%d")
                except (TypeError, ValueError):
                    raise ValueError("单据日期格式应为 YYYY-MM-DD")
                values = _resolve_draft_values(
                    conn,
                    data,
                    existing=existing,
                    enforce_allowed_products=False,
                )
                if values["store_id"] != row["store_id"] and (
                    row["finished_inbound_id"] or _linked_finished_inbound(conn, row)
                ):
                    raise ValueError("已生成过成品入库单，不能更改来源门店")
                if not _can_delete_outbound(get_current_user(), values):
                    return _deletion_forbidden()
                settings = _settings_row(conn)
                items = _resolve_draft_items(
                    conn,
                    data,
                    values,
                    settings,
                    enforce_allowed_products=False,
                )
                total_quantity = sum(item["quantity"] for item in items)
                conn.execute(
                    """
                    UPDATE material_outbounds SET
                        document_date = ?, store_id = ?, store_name = ?, warehouse_id = ?,
                        warehouse_name = ?, total_quantity = ?, remark = ?, purpose = ?,
                        finished_linked = CASE WHEN ? IS NULL THEN finished_linked ELSE ? END,
                        touch_produced_quantity = COALESCE(?, touch_produced_quantity),
                        produced_quantity = COALESCE(?, produced_quantity), updated_at = ?, version = version + 1
                    WHERE id = ?
                    """,
                    (
                        document_date,
                        values["store_id"],
                        values["store_name"],
                        values["warehouse_id"],
                        values["warehouse_name"],
                        total_quantity,
                        values["remark"],
                        purpose,
                        purpose,
                        int(purpose == _PRODUCTION_PURPOSE),
                        touch_produced_quantity,
                        touch_produced_quantity,
                        _now(),
                        outbound_id,
                    ),
                )
                _replace_material_items(conn, outbound_id, items, old_items)
                updated = conn.execute(
                    "SELECT * FROM material_outbounds WHERE id = ?",
                    (outbound_id,),
                ).fetchone()
                material_outbound = _serialize_document(conn, updated)
                conn.commit()
                broadcast_material_outbound_event(
                    "updated",
                    outbound=material_outbound,
                )
                return jsonify(
                    {
                        "success": True,
                        "message": "原材料出库草稿已更新",
                        "materialOutbound": material_outbound,
                    }
                )
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception as exc:
        return jsonify(
            {"success": False, "message": "更新原材料出库草稿失败", "detail": str(exc)}
        ), 500


@material_outbounds_bp.route(
    "/material-outbounds/<int:outbound_id>/audit",
    methods=["POST"],
)
@require_any_permission(
    "touch.material.audit",
    ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["material_outbound"],
)
def audit_material_outbound(outbound_id):
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    try:
        if not isinstance(data, dict):
            raise ValueError("原材料出库参数无效")
        purpose = _resolve_purpose(data)
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                document = conn.execute(
                    "SELECT * FROM material_outbounds WHERE id = ?",
                    (outbound_id,),
                ).fetchone()
                if not document:
                    return jsonify(
                        {"success": False, "message": "原材料出库单不存在"}
                    ), 404
                if not all(can_access_scope(get_current_user(), scope_type, scope_id) for scope_type, scope_id in _outbound_scope(document)):
                    return _deletion_forbidden()
                if "version" in data and (type(data["version"]) is not int or data["version"] != document["version"]):
                    return jsonify({"success": False, "code": "OUTBOUND_VERSION_CONFLICT",
                                    "message": "出库单已更新，请重新核对明细和用途后再审核"}), 409
                if document["status"] != "draft":
                    return jsonify({"success": False, "message": "只有草稿状态可以审核"}), 409
                touch_produced_quantity = None
                if document["source"] == "touch":
                    touch_produced_quantity = _touch_produced_quantity(
                        document, _linked_finished_inbound(conn, document)
                    )
                    if touch_produced_quantity is None:
                        touch_produced_quantity = 0.0
                if _outbound_movements(conn, document):
                    return jsonify(
                        {"success": False, "message": "该单据已存在库存流水"}
                    ), 409
                items = conn.execute(
                    """
                    SELECT * FROM material_outbound_items
                    WHERE outbound_id = ?
                    ORDER BY line_no, id
                    """,
                    (outbound_id,),
                ).fetchall()
                if not items:
                    raise ValueError("出库单没有原材料明细")
                finished_linked = purpose == _PRODUCTION_PURPOSE
                for item in items:
                    _post_inventory(conn, document, item)
                finished_inbound = None
                if finished_linked:
                    finished_inbound = _create_finished_inbound_draft(conn, document, touch_produced_quantity)
                elif _linked_finished_inbound(conn, document):
                    # A previous linked receipt remains historical on the raw-only branch.
                    _reverse_finished_inbound(conn, document)
                now = _now()
                conn.execute(
                    """
                    UPDATE material_outbounds SET
                        status = 'reviewed', audited_by = ?,
                        audited_at = ?, finished_inbound_id = COALESCE(?, finished_inbound_id),
                        finished_linked = ?, purpose = ?,
                        touch_produced_quantity = COALESCE(?, touch_produced_quantity), updated_at = ?, version = version + 1
                    WHERE id = ?
                    """,
                    (
                        _operator(conn),
                        now,
                        finished_inbound["id"] if finished_inbound else None,
                        1 if finished_linked else 0,
                        purpose,
                        touch_produced_quantity,
                        now,
                        outbound_id,
                    ),
                )
                updated = conn.execute(
                    "SELECT * FROM material_outbounds WHERE id = ?",
                    (outbound_id,),
                ).fetchone()
                snapshot = _outbound_workflow_snapshot(conn, updated)
                snapshot["previousPurpose"] = document["purpose"]
                record_event(conn, "material_outbound", outbound_id, "audited", version=updated["version"], snapshot=snapshot)
                complete_audit_notifications(conn, "material_outbound", outbound_id)
                material_outbound = _serialize_document(conn, updated)
                conn.commit()
                broadcast_material_outbound_event(
                    "reviewed",
                    outbound=material_outbound,
                )
                return jsonify(
                    {
                        "success": True,
                        "message": (
                            "审核成功，原材料已出库，请到「库存 → 产成品入库」补齐成品入库单"
                            if finished_linked
                            else "审核成功，原材料已出库"
                        ),
                        "materialOutbound": material_outbound,
                        "finishedInboundId": finished_inbound["id"] if finished_inbound else None,
                        "finishedInboundNo": finished_inbound["document_no"] if finished_inbound else None,
                    }
                )
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 409
    except Exception as exc:
        return jsonify(
            {"success": False, "message": "原材料出库审核失败", "detail": str(exc)}
        ), 500


@material_outbounds_bp.route(
    "/material-outbounds/<int:outbound_id>/audit",
    methods=["DELETE"],
)
@require_admin_permission('admin.inventory.material_outbound.reverse_audit')
def reverse_audit_material_outbound(outbound_id):
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                document = conn.execute(
                    "SELECT * FROM material_outbounds WHERE id = ?",
                    (outbound_id,),
                ).fetchone()
                if not document:
                    return jsonify(
                        {"success": False, "message": "原材料出库单不存在"}
                    ), 404
                if document["status"] not in _POSTED_OUTBOUND_STATUSES:
                    return jsonify(
                        {"success": False, "message": "当前单据未审核"}
                    ), 409
                if not _can_delete_outbound(get_current_user(), document):
                    return _deletion_forbidden()
                if document["delete_requested_at"]:
                    return jsonify({"success": False, "message": "单据正在删除审核中，不能反审核"}), 409
                snapshot = _outbound_workflow_snapshot(conn, document)
                _reverse_finished_inbound(conn, document)
                _reverse_inventory(conn, document)
                now = _now()
                conn.execute(
                    """
                    UPDATE material_outbounds SET
                        status = 'draft', audited_by = NULL,
                        audited_at = NULL, updated_at = ?, version = version + 1
                    WHERE id = ?
                    """,
                    (now, outbound_id),
                )
                updated = conn.execute(
                    "SELECT * FROM material_outbounds WHERE id = ?",
                    (outbound_id,),
                ).fetchone()
                record_event(conn, "material_outbound", outbound_id, "reversed", version=updated["version"], snapshot=snapshot)
                create_audit_notifications(
                    conn,
                    "material_outbound",
                    outbound_id,
                    updated["document_no"],
                    f"原材料出库单 {updated['document_no']} 已反审核，请重新审核。",
                    event_version=f"reverse:{uuid4().hex}",
                )
                material_outbound = _serialize_document(conn, updated)
                conn.commit()
                broadcast_material_outbound_event(
                    "reversed",
                    outbound=material_outbound,
                )
                return jsonify(
                    {
                        "success": True,
                        "message": "反审核成功，原材料库存已回补",
                        "materialOutbound": material_outbound,
                    }
                )
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 409
    except Exception as exc:
        return jsonify(
            {"success": False, "message": "原材料出库反审核失败", "detail": str(exc)}
        ), 500


@material_outbounds_bp.route(
    "/material-outbounds/<int:outbound_id>",
    methods=["DELETE"],
)
@require_any_admin_permission('admin.inventory.material_outbound.cancel', 'admin.inventory.material_outbound.delete')
def cancel_material_outbound(outbound_id):
    try:
        with _write_lock, get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            document = conn.execute(
                "SELECT * FROM material_outbounds WHERE id = ?",
                (outbound_id,),
            ).fetchone()
            if not document:
                return jsonify(
                    {"success": False, "message": "原材料出库单不存在"}
                ), 404
            if not _can_delete_outbound(get_current_user(), document):
                return _deletion_forbidden()
            if document["status"] in _POSTED_OUTBOUND_STATUSES:
                return jsonify(
                    {"success": False, "message": "已审核单据需要提交删除申请"}
                ), 409
            if document["status"] == "cancelled":
                if not admin_permission_granted('admin.inventory.material_outbound.delete'):
                    return jsonify({'success': False, 'message': '没有删除原材料出库单的权限'}), 403
                action = _delete_document(conn, document)
                conn.commit()
                broadcast_material_outbound_event(
                    action,
                    outbound_id=outbound_id,
                )
                return jsonify({"success": True, "message": "单据已作废留档" if action == "voided" else "已作废单据已删除"})
            if not admin_permission_granted('admin.inventory.material_outbound.cancel'):
                return jsonify({'success': False, 'message': '没有作废原材料出库单的权限'}), 403
            _reverse_finished_inbound(conn, document)
            conn.execute(
                """
                UPDATE material_outbounds
                SET status = 'cancelled', updated_at = ?, version = version + 1
                WHERE id = ?
                """,
                (_now(), outbound_id),
            )
            complete_audit_notifications(conn, "material_outbound", outbound_id)
            updated = conn.execute(
                "SELECT * FROM material_outbounds WHERE id = ?",
                (outbound_id,),
            ).fetchone()
            material_outbound = _serialize_document(conn, updated)
            conn.commit()
            broadcast_material_outbound_event(
                "cancelled",
                outbound=material_outbound,
            )
            return jsonify({"success": True, "message": "原材料出库草稿已作废"})
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 409


@material_outbounds_bp.route("/material-outbounds/deletion-requests", methods=["POST"])
@require_admin_permission(_OUTBOUND_PAGE_PERMISSION)
@require_admin_permission('admin.inventory.material_outbound.delete')
def request_material_outbound_deletion():
    data = request.get_json(silent=True)
    try:
        ids = _deletion_ids(data)
        reviewed_ids = set(_deletion_ids(data, "reviewedIds"))
        if not ids or not reviewed_ids.issubset(ids):
            raise ValueError("请选择要删除的单据")
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400

    user = get_current_user()
    try:
        with _write_lock, get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            documents = _deletion_documents(conn, ids)
            if any(not _can_delete_outbound(user, doc) for doc in documents):
                return _deletion_forbidden()
            for document in documents:
                if document["voided_at"]:
                    raise ValueError(f"单据 {document['document_no']} 已作废留档，不能再删除")
                if document["delete_requested_at"]:
                    raise ValueError(f"单据 {document['document_no']} 已提交删除申请")
                if document["status"] not in ("draft", "cancelled", *_POSTED_OUTBOUND_STATUSES) or (
                    (document["status"] in _POSTED_OUTBOUND_STATUSES) != (document["id"] in reviewed_ids)
                ):
                    raise ValueError(f"单据 {document['document_no']} 状态已变化，请刷新后重试")

            now = _now()
            request_version = uuid4().hex
            changes = {"deleted": [], "voided": [], "deletion-requested": []}
            for document in documents:
                outbound_id = document["id"]
                if outbound_id not in reviewed_ids:
                    changes[_delete_document(conn, document)].append(outbound_id)
                    continue
                conn.execute(
                    """
                    UPDATE material_outbounds
                    SET delete_requested_by = ?, delete_requested_at = ?, updated_at = ?, version = version + 1
                    WHERE id = ?
                    """,
                    (user["id"], now, now, outbound_id),
                )
                document_no = document["document_no"]
                notified = create_audit_notifications(
                    conn, _DELETION_NOTIFICATION_TYPE, outbound_id, document_no,
                    f"原材料出库单 {document_no} 已申请删除，请审核。",
                    event_version=request_version,
                    recipient_scope=_outbound_scope(document),
                )
                if not notified:
                    raise ValueError(f"单据 {document_no} 没有可处理删除申请的管理员，请检查审核权限和门店、仓库范围")
                record_event(conn, "material_outbound", outbound_id, "deletion_requested")
                changes["deletion-requested"].append(outbound_id)
            conn.commit()
            for action, changed_ids in changes.items():
                _broadcast_deletion_changes(changed_ids, action)
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 409
    except Exception:
        current_app.logger.exception("Failed to request material outbound deletion")
        return jsonify({"success": False, "message": "提交删除失败，请重试"}), 500
    return jsonify({
        "success": True,
        "deletedCount": len(changes["deleted"]),
        "voidedCount": len(changes["voided"]),
        "requestedCount": len(changes["deletion-requested"]),
    })


@material_outbounds_bp.route("/material-outbounds/<int:outbound_id>/deletion-request", methods=["DELETE"])
@require_admin_permission(_OUTBOUND_PAGE_PERMISSION)
@require_admin_permission('admin.inventory.material_outbound.delete')
def withdraw_material_outbound_deletion(outbound_id):
    user = get_current_user()
    with _write_lock, get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        document = conn.execute(
            "SELECT * FROM material_outbounds WHERE id = ?", (outbound_id,),
        ).fetchone()
        if not document:
            return jsonify({"success": False, "message": "原材料出库单不存在"}), 404
        if not _can_delete_outbound(user, document):
            return _deletion_forbidden()
        if not document["delete_requested_at"]:
            return jsonify({"success": False, "message": "删除申请已处理"}), 409
        if document["delete_requested_by"] != user["id"]:
            return jsonify({"success": False, "message": "只有申请人可以撤销删除"}), 403
        conn.execute(
            """
            UPDATE material_outbounds
            SET delete_requested_by = NULL, delete_requested_at = NULL, updated_at = ?, version = version + 1
            WHERE id = ?
            """,
            (_now(), outbound_id),
        )
        complete_audit_notifications(conn, _DELETION_NOTIFICATION_TYPE, outbound_id)
        record_event(conn, "material_outbound", outbound_id, "deletion_withdrawn")
        conn.commit()
        broadcast_material_outbound_event("deletion-withdrawn", outbound_id=outbound_id)
    return jsonify({"success": True, "message": "已撤销删除申请"})


@material_outbounds_bp.route("/material-outbounds/<int:outbound_id>/deletion-rejection", methods=["POST"])
@require_admin_permission(_OUTBOUND_PAGE_PERMISSION)
@require_admin_permission(_DELETE_APPROVAL_PERMISSION)
def reject_material_outbound_deletion(outbound_id):
    data = request.get_json(silent=True)
    value = data.get("reason") if isinstance(data, dict) else None
    reason = _text(value, 500) if isinstance(value, str) else ""
    if not reason:
        return jsonify({"success": False, "message": "请填写驳回删除的原因"}), 400

    with _write_lock, get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        document = conn.execute("SELECT * FROM material_outbounds WHERE id = ?", (outbound_id,)).fetchone()
        if not document:
            return jsonify({"success": False, "message": "原材料出库单不存在"}), 404
        if not _can_delete_outbound(get_current_user(), document):
            return _deletion_forbidden()
        if document["status"] not in _POSTED_OUTBOUND_STATUSES or not document["delete_requested_at"]:
            return jsonify({"success": False, "message": "删除申请已处理"}), 409
        conn.execute(
            """
            UPDATE material_outbounds SET delete_requested_by = NULL, delete_requested_at = NULL, updated_at = ?, version = version + 1
            WHERE id = ?
            """,
            (_now(), outbound_id),
        )
        complete_audit_notifications(conn, _DELETION_NOTIFICATION_TYPE, outbound_id)
        record_event(conn, "material_outbound", outbound_id, "deletion_rejected", reason=reason)
        conn.commit()
        broadcast_material_outbound_event("deletion-rejected", outbound_id=outbound_id)
    return jsonify({"success": True, "message": "已驳回删除申请", "reason": reason})


@material_outbounds_bp.route("/material-outbounds/deletion-approvals", methods=["POST"])
@require_admin_permission(_OUTBOUND_PAGE_PERMISSION)
@require_admin_permission(_DELETE_APPROVAL_PERMISSION)
def approve_material_outbound_deletion():
    try:
        ids = _deletion_ids(request.get_json(silent=True))
        if not ids:
            raise ValueError("请选择要审批的删除申请")
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400

    try:
        with _write_lock, get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            documents = _deletion_documents(conn, ids)
            user = get_current_user()
            if any(not _can_delete_outbound(user, doc) for doc in documents):
                return _deletion_forbidden()
            for document in documents:
                document_no = document["document_no"]
                if document["status"] not in _POSTED_OUTBOUND_STATUSES or not document["delete_requested_at"]:
                    raise ValueError(f"单据 {document_no} 不在删除审核中，请刷新后重试")
                try:
                    _delete_document(conn, document, reverse_stock=True)
                except ValueError as exc:
                    raise ValueError(f"单据 {document_no} 无法作废：{exc}") from exc
            conn.commit()
            _broadcast_deletion_changes(ids, "voided")
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 409
    except Exception:
        current_app.logger.exception("Failed to approve material outbound deletion")
        return jsonify({"success": False, "message": "删除审核失败，请重试"}), 500
    return jsonify({"success": True, "voidedCount": len(ids)})


@material_outbounds_bp.route(
    "/material-outbounds/<int:outbound_id>/restart",
    methods=["POST"],
)
@require_admin_permission('admin.inventory.material_outbound.restart')
def restart_material_outbound(outbound_id):
    with _write_lock:
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            document = conn.execute(
                "SELECT * FROM material_outbounds WHERE id = ?",
                (outbound_id,),
            ).fetchone()
            if not document:
                return jsonify(
                    {"success": False, "message": "原材料出库单不存在"}
                ), 404
            if document["status"] != "cancelled":
                return jsonify(
                    {"success": False, "message": "只有已作废单据可以重新启用"}
                ), 409
            if not _can_delete_outbound(get_current_user(), document):
                return _deletion_forbidden()
            if document["voided_at"]:
                return jsonify({"success": False, "message": "已作废留档的出库单不能重新启用"}), 409
            now = _now()
            conn.execute(
                """
                UPDATE material_outbounds
                SET status = 'draft', updated_at = ?, version = version + 1
                WHERE id = ?
                """,
                (now, outbound_id),
            )
            updated = conn.execute(
                "SELECT * FROM material_outbounds WHERE id = ?",
                (outbound_id,),
            ).fetchone()
            create_audit_notifications(
                conn,
                "material_outbound",
                outbound_id,
                updated["document_no"],
                f"原材料出库单 {updated['document_no']} 已重新提交，请及时审核。",
                event_version=f"restart:{now}",
            )
            material_outbound = _serialize_document(conn, updated)
            conn.commit()
            broadcast_material_outbound_event(
                "restarted",
                outbound=material_outbound,
            )
            return jsonify(
                {
                    "success": True,
                    "message": "原材料出库单已重新启用",
                    "materialOutbound": material_outbound,
                }
            )
