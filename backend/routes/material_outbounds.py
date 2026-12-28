"""Material outbound drafts created by the employee touch terminal."""

import json
import threading
from datetime import datetime
from decimal import Decimal, InvalidOperation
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
from utils.sales_stock import ensure_stock_removable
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
_OUTBOUND_PAGE_PERMISSION = ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["material_outbounds"]
_OUTBOUND_AUDIT_PERMISSION = ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["material_outbound"]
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


def _finished_product_row(conn, product_id):
    return conn.execute(
        """
        SELECT product.*, unit.name AS unit_name
        FROM products AS product
        LEFT JOIN units AS unit ON unit.id = product.unit_id
        WHERE product.id = ? AND COALESCE(product.enabled, 1) = 1
        """,
        (product_id,),
    ).fetchone()


def _finished_variant_details(product, variant_value, fallback_variant_id=0, line_label="成品入库", *, merged=False):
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
    return _finished_variant_details(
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


def _as_bool(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() not in {"", "0", "false", "no", "off"}


def _resolve_finished_audit_values(conn, document, data):
    document_values = dict(document)
    store_id = int(document_values["store_id"])
    warehouse_id = _optional_int(
        _present_value(
            data,
            ("finishedWarehouseId", "finished_warehouse_id"),
            document_values.get("finished_warehouse_id"),
        ),
        "成品入库仓库",
    )
    product_id = _optional_int(
        _present_value(
            data,
            ("finishedProductId", "finished_product_id"),
            document_values.get("finished_product_id"),
        ),
        "成品商品",
    )
    quantity_value = _present_value(
        data,
        ("finishedQuantity", "producedQuantity", "finished_quantity"),
        document_values.get("produced_quantity"),
    )
    remark = _text(
        _present_value(
            data,
            ("finishedRemark", "finished_remark"),
            document_values.get("finished_remark") or document_values.get("remark"),
        ),
        200,
    )

    if not warehouse_id:
        raise ValueError("请选择成品入库仓库")
    if not product_id:
        raise ValueError("请选择成品商品")
    quantity = _positive_number(quantity_value, "成品入库数量")

    warehouse = _warehouse_row(conn, warehouse_id)
    if not warehouse or (warehouse["status"] or "active") != "active":
        raise ValueError("成品入库仓库不存在或已停用")
    if int(warehouse["store_id"] or 0) not in (0, store_id):
        raise ValueError("成品入库仓库不属于当前门店")

    product = _finished_product_row(conn, product_id)
    if not product:
        raise ValueError("成品商品不存在或已停用")

    variant_id, variant_name = _finished_variant_details(
        product,
        _present_value(data, ("finishedVariantId", "finished_variant_id"), document_values.get("finished_variant_id", 0)),
        document_values.get("finished_variant_id", 0),
        merged=attribute_stock_merged(conn),
    )

    product_warehouse_id = product["warehouse_id"]
    if product_warehouse_id not in (None, "") and int(product_warehouse_id) != warehouse_id:
        raise ValueError("成品商品不属于所选成品仓库")

    product_store_ids = _decode_ids(product["store_ids"])
    if product_store_ids and store_id not in product_store_ids:
        raise ValueError("成品商品不属于当前门店")

    return {
        "warehouse_id": warehouse_id,
        "warehouse_name": warehouse["name"] or "",
        "product_id": product_id,
        "product_code": product["code"] or "",
        "product_name": product["name"] or "",
        "product_specification": product["specification"] or "",
        "variant_id": variant_id,
        "variant_name": variant_name,
        "product_unit": product["unit_name"] or "",
        "quantity": quantity,
        "remark": remark,
    }


def _resolve_finished_item_values(
    conn,
    document,
    data=None,
    fallback=None,
    use_document_fallback=False,
    line_no=None,
):
    document_values = dict(document)
    payload = data if isinstance(data, dict) else {}
    fallback_values = dict(fallback or {})
    store_id = int(document_values["store_id"])
    line_label = f"第 {line_no} 行" if line_no else "成品入库"

    def source_value(keys, fallback_key, document_key=None):
        if any(key in payload for key in keys):
            return _present_value(payload, keys)
        value = fallback_values.get(fallback_key)
        if value not in (None, ""):
            if (
                use_document_fallback
                and fallback_key == "finished_quantity"
                and float(value or 0) <= 0
            ):
                value = None
            else:
                return value
        if use_document_fallback:
            return document_values.get(document_key or fallback_key)
        return None

    warehouse_id = _optional_int(
        source_value(
            ("finishedWarehouseId", "finished_warehouse_id"),
            "finished_warehouse_id",
        ),
        f"{line_label}成品入库仓库",
    )
    product_id = _optional_int(
        source_value(
            ("finishedProductId", "finished_product_id"),
            "finished_product_id",
        ),
        f"{line_label}成品商品",
    )
    quantity_value = source_value(
        ("finishedQuantity", "producedQuantity", "finished_quantity"),
        "finished_quantity",
        "produced_quantity",
    )
    remark = _text(
        source_value(
            ("finishedRemark", "finished_remark"),
            "finished_remark",
            "remark",
        ),
        200,
    )

    if not warehouse_id:
        raise ValueError(f"{line_label}请填写成品入库仓库")
    if not product_id:
        raise ValueError(f"{line_label}请填写成品商品")
    quantity = _positive_number(quantity_value, f"{line_label}成品入库数量")

    warehouse = _warehouse_row(conn, warehouse_id)
    if not warehouse or (warehouse["status"] or "active") != "active":
        raise ValueError(f"{line_label}成品入库仓库不存在或已停用")
    if int(warehouse["store_id"] or 0) not in (0, store_id):
        raise ValueError(f"{line_label}成品入库仓库不属于当前门店")

    product = _finished_product_row(conn, product_id)
    if not product:
        raise ValueError(f"{line_label}成品商品不存在或已停用")

    variant_id, variant_name = _finished_variant_details(
        product,
        source_value(("finishedVariantId", "finished_variant_id"), "finished_variant_id"),
        fallback_values.get("finished_variant_id", 0),
        line_label,
        merged=attribute_stock_merged(conn),
    )

    product_warehouse_id = product["warehouse_id"]
    if product_warehouse_id not in (None, "") and int(product_warehouse_id) != warehouse_id:
        raise ValueError(f"{line_label}成品商品不属于所选成品仓库")

    product_store_ids = _decode_ids(product["store_ids"])
    if product_store_ids and store_id not in product_store_ids:
        raise ValueError(f"{line_label}成品商品不属于当前门店")

    return {
        "warehouse_id": warehouse_id,
        "warehouse_name": warehouse["name"] or "",
        "product_id": product_id,
        "product_code": product["code"] or "",
        "product_name": product["name"] or "",
        "product_specification": product["specification"] or "",
        "variant_id": variant_id,
        "variant_name": variant_name,
        "product_unit": product["unit_name"] or "",
        "quantity": quantity,
        "remark": remark,
    }


def _resolve_finished_items(conn, document, item_rows, payloads=None):
    payloads = payloads if isinstance(payloads, list) else []
    values = []
    for index, item in enumerate(item_rows):
        payload = payloads[index] if index < len(payloads) else None
        values.append(
            _resolve_finished_item_values(
                conn,
                document,
                data=payload,
                fallback=item,
                use_document_fallback=index == 0,
                line_no=index + 1,
            )
        )
    return values


def _draft_finished_items(conn, document, item_rows, payloads=None):
    """Resolve whatever finished-goods information is available for a draft.

    Material issue approval must not wait for production reporting.  This
    helper deliberately keeps incomplete lines (missing product or quantity)
    so the generated production receipt can be completed and audited later.
    """
    payloads = payloads if isinstance(payloads, list) else []
    values = []
    for index, item in enumerate(item_rows):
        item = dict(item)
        payload = payloads[index] if index < len(payloads) and isinstance(payloads[index], dict) else {}

        def pick(keys, fallback=None):
            for key in keys:
                if key in payload:
                    return payload.get(key)
            return fallback

        product_id = _optional_int(
            pick(
                ("finishedProductId", "finished_product_id"),
                item.get("finished_product_id") or (document.get("finished_product_id") if index == 0 else None),
            ),
            "成品商品",
        )
        product = _finished_product_row(conn, product_id) if product_id else None
        if product_id and not product:
            raise ValueError(f"第 {index + 1} 行成品商品不存在或已停用")

        saved_warehouse_id = item.get("finished_warehouse_id") or (
            document.get("finished_warehouse_id") if index == 0 else None
        )
        warehouse_fallback = saved_warehouse_id or document["warehouse_id"]
        warehouse_value = pick(
            ("finishedWarehouseId", "finished_warehouse_id"),
            warehouse_fallback,
        )
        if warehouse_value in (None, ""):
            warehouse_value = warehouse_fallback
        warehouse_explicit = bool(
            saved_warehouse_id
            or any(payload.get(key) not in (None, "") for key in ("finishedWarehouseId", "finished_warehouse_id"))
        )
        if not warehouse_explicit and product and product["warehouse_id"] not in (None, ""):
            warehouse_value = product["warehouse_id"]
        warehouse_id = _optional_int(warehouse_value, "成品入库仓库")
        warehouse = _warehouse_row(conn, warehouse_id) if warehouse_id else None
        if warehouse_id and (not warehouse or (warehouse["status"] or "active") != "active"):
            raise ValueError(f"第 {index + 1} 行成品入库仓库不存在或已停用")
        if warehouse and int(warehouse["store_id"] or 0) not in (0, int(document["store_id"])):
            raise ValueError(f"第 {index + 1} 行成品入库仓库不属于当前门店")

        quantity_value = pick(
            ("finishedQuantity", "producedQuantity", "finished_quantity"),
            item.get("finished_quantity") or (document.get("produced_quantity") if index == 0 else 0),
        )
        quantity = 0 if quantity_value in (None, "") else _positive_number(
            quantity_value, f"第 {index + 1} 行成品入库数量", allow_zero=True,
        )
        remark = _text(
            pick(
                ("finishedRemark", "finished_remark"),
                item.get("finished_remark") or (document.get("finished_remark") if index == 0 else "") or item.get("remark", ""),
            ),
            200,
        )

        if product:
            variant_id, variant_name = _finished_variant_details(
                product,
                pick(("finishedVariantId", "finished_variant_id"), item.get("finished_variant_id") or 0),
                item.get("finished_variant_id") or 0,
                f"第 {index + 1} 行成品入库",
                merged=attribute_stock_merged(conn),
            )
            product_warehouse_id = product["warehouse_id"]
            if product_warehouse_id not in (None, "") and warehouse_id and int(product_warehouse_id) != warehouse_id:
                raise ValueError(f"第 {index + 1} 行成品商品不属于所选成品仓库")
            product_store_ids = _decode_ids(product["store_ids"])
            if product_store_ids and int(document["store_id"]) not in product_store_ids:
                raise ValueError(f"第 {index + 1} 行成品商品不属于当前门店")
            product_code = product["code"] or ""
            product_name = product["name"] or ""
            product_specification = product["specification"] or ""
            product_unit = product["unit_name"] or ""
        else:
            variant_id = item.get("finished_variant_id") or 0
            variant_name = item.get("finished_variant_name") or ""
            product_code = item.get("finished_product_code") or ""
            product_name = item.get("finished_product_name") or ""
            product_specification = item.get("finished_product_specification") or ""
            product_unit = item.get("finished_product_unit") or ""

        values.append({
            "warehouse_id": warehouse_id,
            "warehouse_name": warehouse["name"] if warehouse else item.get("finished_warehouse_name") or "",
            "product_id": product_id,
            "product_code": product_code,
            "product_name": product_name,
            "product_specification": product_specification,
            "variant_id": variant_id,
            "variant_name": variant_name,
            "product_unit": product_unit,
            "quantity": float(quantity),
            "remark": remark,
        })
    return values


def _empty_finished_item():
    return {
        "warehouse_id": None,
        "warehouse_name": "",
        "product_id": None,
        "variant_id": 0,
        "variant_name": "",
        "product_code": "",
        "product_name": "",
        "product_specification": "",
        "product_unit": "",
        "quantity": 0,
        "remark": "",
    }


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


def _serialize_document(conn, row, include_items=True, viewer=None):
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
    document["finishedInboundId"] = document.pop("finished_inbound_id", None)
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
    document["finishedLinked"] = bool(document.pop("finished_linked", 1))
    finished_inbound_status = ""
    actual_produced_quantity = 0.0
    if document["finishedLinked"] and document["finishedInboundId"]:
        inbound = conn.execute(
            "SELECT status FROM stock_inbounds WHERE id = ?",
            (document["finishedInboundId"],),
        ).fetchone()
        finished_inbound_status = inbound["status"] if inbound else ""
        if inbound and inbound["status"] in ("reviewed", "posted"):
            item_columns = {column["name"] for column in conn.execute("PRAGMA table_info(stock_inbound_items)")}
            if {"inbound_id", "received_qty"}.issubset(item_columns):
                actual_produced_quantity = float(conn.execute(
                    "SELECT COALESCE(SUM(received_qty), 0) FROM stock_inbound_items WHERE inbound_id = ?",
                    (document["finishedInboundId"],),
                ).fetchone()[0] or 0)
    document["declaredProducedQuantity"] = declared_produced_quantity
    document["actualProducedQuantity"] = actual_produced_quantity
    document["finishedInboundStatus"] = finished_inbound_status
    document["producedQuantity"] = (
        declared_produced_quantity if document["status"] == "draft" else actual_produced_quantity
    )
    requested_by = document.pop("delete_requested_by", None)
    document["deleteRequestedAt"] = document.pop("delete_requested_at", None)
    can_manage_deletion = bool(viewer and _can_delete_outbound(viewer, row))
    can_request_deletion = can_manage_deletion and admin_permission_granted('admin.inventory.material_outbound.delete')
    deletion_pending = bool(document["deleteRequestedAt"])
    document["canRequestDeletion"] = can_request_deletion and not deletion_pending
    document["canWithdrawDeletion"] = bool(
        can_request_deletion and deletion_pending and requested_by == viewer["id"]
    )
    document["canApproveDeletion"] = bool(
        can_manage_deletion and deletion_pending and admin_permission_granted('admin.inventory.material_outbound.delete_approve')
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
    produced_value = data.get(
        "producedQuantity",
        data.get("produced", existing.get("produced_quantity")),
    )
    produced_quantity = (
        0
        if produced_value in (None, "")
        else _positive_number(produced_value, "成品数量", allow_zero=True)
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
        "produced_quantity": produced_quantity,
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
            produced_quantity, remark, source, created_by, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?, 'touch', ?, ?, ?)
        """,
        (
            f"TEMP-{now.replace('-', '').replace(':', '').replace(' ', '')}-{threading.get_ident()}",
            _today(),
            values["store_id"],
            values["store_name"],
            values["warehouse_id"],
            values["warehouse_name"],
            values["quantity"],
            values["produced_quantity"],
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


def _insert_admin_draft(
    conn,
    values,
    items,
    finished_items,
    document_date,
    finished_linked=True,
):
    now = _now()
    total_quantity = sum(item["quantity"] for item in items)
    produced_quantity = sum(item["quantity"] for item in finished_items)
    first_finished = finished_items[0]
    cursor = conn.execute(
        """
        INSERT INTO material_outbounds (
            document_no, document_date, store_id, store_name,
            warehouse_id, warehouse_name, status, total_quantity,
            produced_quantity, remark, source, created_by, created_at, updated_at,
            finished_product_id, finished_product_code, finished_product_name,
            finished_product_specification, finished_product_unit,
            finished_warehouse_id, finished_warehouse_name, finished_remark,
            finished_linked
        ) VALUES (
            ?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?, 'admin', ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        (
            f"TEMP-{now.replace('-', '').replace(':', '').replace(' ', '')}-{threading.get_ident()}",
            document_date,
            values["store_id"],
            values["store_name"],
            values["warehouse_id"],
            values["warehouse_name"],
            total_quantity,
            produced_quantity,
            values["remark"],
            _operator(conn),
            now,
            now,
            first_finished["product_id"],
            first_finished["product_code"],
            first_finished["product_name"],
            first_finished["product_specification"],
            first_finished["product_unit"],
            first_finished["warehouse_id"],
            first_finished["warehouse_name"],
            first_finished["remark"],
            1 if finished_linked else 0,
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
        finished = finished_items[line_no - 1]
        conn.execute(
            """
            INSERT INTO material_outbound_items (
                outbound_id, line_no, product_id, product_code,
                product_name, specification, unit, quantity, remark, variant_id, variant_name,
                finished_product_id, finished_variant_id, finished_variant_name, finished_product_code,
                finished_product_name, finished_product_specification,
                finished_product_unit, finished_warehouse_id,
                finished_warehouse_name, finished_quantity, finished_remark
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                outbound_id,
                line_no,
                item["product_id"],
                item["product_code"],
                item["product_name"],
                item["specification"],
                item["unit"],
                item["quantity"],
                item["remark"],
                item.get("variant_id", 0),
                item.get("variant_name", ""),
                finished["product_id"],
                finished["variant_id"],
                finished["variant_name"],
                finished["product_code"],
                finished["product_name"],
                finished["product_specification"],
                finished["product_unit"],
                finished["warehouse_id"],
                finished["warehouse_name"],
                finished["quantity"],
                finished["remark"],
            ),
        )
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


def _reverse_inventory(conn, document):
    movements = conn.execute(
        """
        SELECT * FROM stock_movements
        WHERE movement_type = 'out'
          AND receipt_type = 'raw-material'
          AND source_document_id = ?
          AND source_document_no = ?
          AND source_type IN ('material_outbound', 'legacy')
        ORDER BY id
        """,
        (document["id"], document["document_no"]),
    ).fetchall()
    if not movements:
        raise ValueError("该出库单没有对应的库存流水，无法反审核")

    now = _now()
    for movement in movements:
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
            (
                movement["product_type"],
                movement["product_id"],
                movement["variant_id"] or 0,
                movement["warehouse_id"],
                movement["store_id"],
                movement["bin_code"] or "",
                movement["batch_no"] or "",
                float(movement["quantity"] or 0),
                now,
            ),
        )
    conn.execute(
        """
        DELETE FROM stock_movements
        WHERE movement_type = 'out'
          AND receipt_type = 'raw-material'
          AND source_document_id = ?
          AND source_document_no = ?
          AND source_type IN ('material_outbound', 'legacy')
        """,
        (document["id"], document["document_no"]),
    )

    conn.execute(
        """
        UPDATE material_outbound_items SET stock_before = NULL, stock_after = NULL
        WHERE outbound_id = ?
        """,
        (document["id"],),
    )


def _post_finished_inventory(conn, inbound, item, quantity, store_id, warehouse_id):
    now = _now()
    variant_id = stock_variant_id(conn, item["variant_id"])
    conn.execute(
        """
        INSERT INTO stock_balances (
            product_type, product_id, variant_id, warehouse_id, store_id,
            bin_code, batch_no, quantity, updated_at
        ) VALUES ('finished-product', ?, ?, ?, ?, '', '', ?, ?)
        ON CONFLICT(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
        DO UPDATE SET quantity = stock_balances.quantity + excluded.quantity,
                      updated_at = excluded.updated_at
        """,
        (item["product_id"], variant_id, warehouse_id, store_id, quantity, now),
    )
    conn.execute(
        """
        INSERT INTO stock_movements (
            movement_type, receipt_type, source_type, source_document_id,
            source_document_no, source_item_id, product_type,
            product_id, variant_id, warehouse_id, store_id, bin_code, batch_no,
            quantity, unit_price, tax_rate, total_amount, created_at
        ) VALUES (
            'in', 'finished-product', 'stock_inbound', ?, ?, ?, 'finished-product',
            ?, ?, ?, ?, '', '', ?, NULL, 0, 0, ?
        )
        """,
        (
            inbound["id"],
            inbound["document_no"],
            item["id"],
            item["product_id"],
            variant_id,
            warehouse_id,
            store_id,
            quantity,
            now,
        ),
    )
    conn.execute(
        """
        INSERT INTO inventory (product_id, stock, min_stock, max_stock, updated_at)
        VALUES (?, ?, 0, 0, ?)
        ON CONFLICT(product_id) DO UPDATE SET
            stock = COALESCE(inventory.stock, 0) + excluded.stock,
            updated_at = excluded.updated_at
        """,
        (item["product_id"], quantity, now),
    )


def _create_finished_inbound(conn, document, values_list):
    if not values_list:
        raise ValueError("至少需要一条成品入库明细")

    now = _now()
    temporary_no = (
        f"TEMP-FINISHED-{document['id']}-"
        f"{now.replace('-', '').replace(':', '').replace(' ', '')}"
    )
    cursor = conn.execute(
        """
        INSERT INTO stock_inbounds (
            document_no, document_date, receipt_type, store_id, warehouse_id,
            supplier_id, workshop, inspector, quality_no, remark, attachments,
            status, total_quantity, total_tax, total_amount, posted_at,
            created_at, updated_at
        ) VALUES (?, ?, 'finished-product', ?, ?, NULL, '', ?, '', ?, '[]',
                  'reviewed', ?, 0, 0, ?, ?, ?)
        """,
        (
            temporary_no,
            document["document_date"],
            document["store_id"],
            values_list[0]["warehouse_id"],
            _operator(conn),
            document["remark"] or values_list[0]["remark"],
            sum(value["quantity"] for value in values_list),
            now,
            now,
            now,
        ),
    )
    inbound_id = cursor.lastrowid
    document_no = (
        f"SCRK{str(document['document_date']).replace('-', '')[:8]}"
        f"{inbound_id:04d}"
    )
    conn.execute(
        "UPDATE stock_inbounds SET document_no = ? WHERE id = ?",
        (document_no, inbound_id),
    )
    inbound = conn.execute(
        "SELECT * FROM stock_inbounds WHERE id = ?",
        (inbound_id,),
    ).fetchone()
    for line_no, values in enumerate(values_list, start=1):
        item_cursor = conn.execute(
            """
            INSERT INTO stock_inbound_items (
                inbound_id, line_no, product_type, product_id, variant_id, warehouse_id,
                product_code, product_name, specification, unit, expected_qty,
                received_qty, bin_code, batch_no, unit_price, tax_rate,
                tax_amount, total_amount, remark
            ) VALUES (?, ?, 'finished-product', ?, ?, ?, ?, ?, ?, ?, NULL, ?,
                       '', '', NULL, 0, 0, 0, ?)
            """,
            (
                inbound_id,
                line_no,
                values["product_id"],
                values["variant_id"],
                values["warehouse_id"],
                values["product_code"],
                values["product_name"],
                values["product_specification"],
                values["product_unit"],
                values["quantity"],
                values["remark"],
            ),
        )
        conn.execute('UPDATE stock_inbound_items SET variant_name = ? WHERE id = ?',
                     (values['variant_name'], item_cursor.lastrowid))
        item = conn.execute(
            "SELECT * FROM stock_inbound_items WHERE id = ?",
            (item_cursor.lastrowid,),
        ).fetchone()
        _post_finished_inventory(
            conn,
            inbound,
            item,
            values["quantity"],
            document["store_id"],
            values["warehouse_id"],
        )

    return inbound


def _create_finished_inbound_draft(conn, document, values_list):
    """Create the pending production receipt paired with a material issue."""
    if not values_list:
        raise ValueError("至少需要一条成品入库明细")
    existing = conn.execute(
        "SELECT * FROM stock_inbounds WHERE source_material_outbound_id = ?",
        (document["id"],),
    ).fetchone()
    if existing and existing["status"] != "cancelled":
        return existing

    now = _now()
    default_warehouse_id = next(
        (value["warehouse_id"] for value in values_list if value.get("warehouse_id")),
        document["warehouse_id"],
    )
    total_quantity = sum(float(value.get("quantity") or 0) for value in values_list)
    temporary_no = (
        f"TEMP-PRODUCTION-{document['id']}-"
        f"{now.replace('-', '').replace(':', '').replace(' ', '')}"
    )
    if existing:
        inbound_id = existing["id"]
        document_no = existing["document_no"]
        conn.execute(
            """
            UPDATE stock_inbounds SET document_date = ?, store_id = ?, warehouse_id = ?,
                remark = ?, status = 'draft', total_quantity = ?, total_tax = 0,
                total_amount = 0, posted_at = NULL,
                updated_at = ?, version = version + 1 WHERE id = ? AND status = 'cancelled'
            """,
            (
                document["document_date"],
                document["store_id"],
                default_warehouse_id,
                document["remark"] or next((value.get("remark") for value in values_list if value.get("remark")), ""),
                total_quantity,
                now,
                inbound_id,
            ),
        )
        conn.execute("DELETE FROM stock_inbound_items WHERE inbound_id = ?", (inbound_id,))
    else:
        cursor = conn.execute(
            """
            INSERT INTO stock_inbounds (
                document_no, document_date, receipt_type, store_id, warehouse_id,
                supplier_id, purchase_order_id, document_source, source_material_outbound_id,
                workshop, inspector, quality_no, remark, attachments,
                status, total_quantity, total_tax, total_amount, posted_at,
                created_at, updated_at
            ) VALUES (?, ?, 'finished-product', ?, ?, NULL, NULL, 'production', ?,
                      '', ?, '', ?, '[]', 'draft', ?, 0, 0, NULL, ?, ?)
            """,
            (
                temporary_no,
                document["document_date"],
                document["store_id"],
                default_warehouse_id,
                document["id"],
                _operator(conn),
                document["remark"] or next((value.get("remark") for value in values_list if value.get("remark")), ""),
                total_quantity,
                now,
                now,
            ),
        )
        inbound_id = cursor.lastrowid
        document_no = configured_document_number(
            conn,
            "stock_inbound",
            document["document_date"],
            sequence_value=inbound_id,
            exclude_id=inbound_id,
            reserve=True,
        )
        conn.execute(
            "UPDATE stock_inbounds SET document_no = ? WHERE id = ?",
            (document_no, inbound_id),
        )
    for line_no, value in enumerate(values_list, start=1):
        warehouse_id = value.get("warehouse_id") or default_warehouse_id
        conn.execute(
            """
            INSERT INTO stock_inbound_items (
                inbound_id, line_no, product_type, product_id, variant_id, warehouse_id,
                product_code, product_name, specification, unit, expected_qty,
                received_qty, bin_code, batch_no, unit_price, tax_included_price,
                tax_rate, tax_amount, total_amount, remark
            ) VALUES (?, ?, 'finished-product', ?, ?, ?, ?, ?, ?, ?, NULL, ?, '', '',
                      NULL, NULL, 0, 0, 0, ?)
            """,
            (
                inbound_id,
                line_no,
                value.get("product_id"),
                value.get("variant_id") or 0,
                warehouse_id,
                value.get("product_code") or "",
                value.get("product_name") or "",
                value.get("product_specification") or "",
                value.get("product_unit") or "",
                value.get("quantity") or 0,
                value.get("remark") or "",
            ),
        )
        item_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "UPDATE stock_inbound_items SET variant_name = ? WHERE id = ?",
            (value.get("variant_name") or "", item_id),
        )
    inbound = conn.execute(
        "SELECT * FROM stock_inbounds WHERE id = ?", (inbound_id,)
    ).fetchone()
    create_audit_notifications(
        conn,
        "production_inbound",
        inbound_id,
        document_no,
        f"生产完工入库单 {document_no} 待审核，来源原材料出库单 {document['document_no']}",
    )
    return inbound


def _reverse_finished_inbound(conn, document):
    inbound_id = document["finished_inbound_id"]
    if not inbound_id:
        # New linkage is stored on the inbound row; the outbound-side link is
        # retained for older clients and legacy documents.
        inbound_columns = {column["name"] for column in conn.execute("PRAGMA table_info(stock_inbounds)")}
        if "source_material_outbound_id" in inbound_columns:
            inbound = conn.execute(
                "SELECT * FROM stock_inbounds WHERE source_material_outbound_id = ?",
                (document["id"],),
            ).fetchone()
            inbound_id = inbound["id"] if inbound else None
    if not inbound_id:
        return

    inbound = conn.execute(
        "SELECT * FROM stock_inbounds WHERE id = ?",
        (inbound_id,),
    ).fetchone()
    if not inbound:
        raise ValueError("关联的成品入库单不存在")

    # A generated receipt is now a separate pending document.  Removing the
    # material issue may cancel that draft, but an audited receipt must first
    # be reversed through the normal inbound workflow so its stock movement
    # and audit trail are handled explicitly.
    if inbound["status"] == "draft":
        conn.execute(
            "UPDATE stock_inbounds SET status = 'cancelled', posted_at = NULL, updated_at = ? WHERE id = ?",
            (_now(), inbound_id),
        )
        complete_audit_notifications(conn, "production_inbound", inbound_id)
        complete_audit_notifications(conn, "stock_inbound", inbound_id)
        return
    if inbound["status"] == "cancelled":
        return
    if inbound["status"] not in ("reviewed", "posted"):
        raise ValueError("关联的成品入库单状态不允许撤回")
    if "source_material_outbound_id" in inbound.keys() and inbound["source_material_outbound_id"]:
        raise ValueError("关联的成品入库单已审核，请先反审核成品入库单后再撤回原材料出库")

    movements = conn.execute(
        """
        SELECT * FROM stock_movements
        WHERE movement_type = 'in'
          AND receipt_type = 'finished-product'
          AND source_document_id = ?
          AND source_document_no = ?
          AND source_type IN ('stock_inbound', 'legacy')
        ORDER BY id
        """,
        (inbound_id, inbound["document_no"]),
    ).fetchall()
    if not movements:
        raise ValueError("关联的成品入库单没有库存流水")

    now = _now()
    for movement in movements:
        quantity = float(movement["quantity"] or 0)
        balance = conn.execute(
            """
            SELECT quantity FROM stock_balances
            WHERE product_type = ? AND product_id = ? AND warehouse_id = ?
              AND variant_id = ? AND store_id = ? AND bin_code = ? AND batch_no = ?
            """,
            (
                movement["product_type"],
                movement["product_id"],
                movement["warehouse_id"],
                movement["variant_id"] or 0,
                movement["store_id"],
                movement["bin_code"] or "",
                movement["batch_no"] or "",
            ),
        ).fetchone()
        if not balance or float(balance["quantity"] or 0) + _QUANTITY_EPSILON < quantity:
            raise ValueError("当前成品库存不足，无法反审核")
        ensure_stock_removable(conn, movement, quantity)
        conn.execute(
            """
            UPDATE stock_balances
            SET quantity = quantity - ?, updated_at = ?
            WHERE product_type = ? AND product_id = ? AND warehouse_id = ?
              AND variant_id = ? AND store_id = ? AND bin_code = ? AND batch_no = ?
            """,
            (
                quantity,
                now,
                movement["product_type"],
                movement["product_id"],
                movement["warehouse_id"],
                movement["variant_id"] or 0,
                movement["store_id"],
                movement["bin_code"] or "",
                movement["batch_no"] or "",
            ),
        )
        conn.execute(
            """
            UPDATE inventory
            SET stock = COALESCE(stock, 0) - ?, updated_at = ?
            WHERE product_id = ?
            """,
            (quantity, now, movement["product_id"]),
        )

    conn.execute(
        """
        DELETE FROM stock_movements
        WHERE movement_type = 'in'
          AND receipt_type = 'finished-product'
          AND source_document_id = ?
          AND source_document_no = ?
          AND source_type IN ('stock_inbound', 'legacy')
        """,
        (inbound_id, inbound["document_no"]),
    )
    conn.execute("DELETE FROM stock_balances WHERE ABS(quantity) < 0.0000001")
    conn.execute(
        """
        UPDATE stock_inbounds
        SET status = 'cancelled', posted_at = NULL, updated_at = ?
        WHERE id = ?
        """,
        (now, inbound_id),
    )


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


def _delete_document(conn, outbound_id):
    complete_audit_notifications(conn, "material_outbound", outbound_id)
    complete_audit_notifications(conn, _DELETION_NOTIFICATION_TYPE, outbound_id)
    conn.execute("DELETE FROM material_outbound_items WHERE outbound_id = ?", (outbound_id,))
    conn.execute("DELETE FROM material_outbounds WHERE id = ?", (outbound_id,))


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
        return jsonify(_serialize_document(conn, row, viewer=viewer))


@material_outbounds_bp.route("/material-outbounds/admin", methods=["POST"])
@require_admin_permission('admin.inventory.material_outbound.create')
def create_admin_material_outbound():
    data = request.get_json(silent=True) or {}
    try:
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
                finished_linked = _as_bool(data.get("finishedLinked"), True)
                item_payloads = data.get("items")
                document_for_finished = {
                    "store_id": values["store_id"],
                    "warehouse_id": values["warehouse_id"],
                    "remark": values["remark"],
                    "produced_quantity": 0,
                }
                finished_items = (
                    _draft_finished_items(
                        conn,
                        document_for_finished,
                        items,
                        item_payloads,
                    )
                    if finished_linked
                    else [_empty_finished_item() for _ in items]
                )
                outbound_id = _insert_admin_draft(
                    conn,
                    values,
                    items,
                    finished_items,
                    document_date,
                    finished_linked=finished_linked,
                )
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
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                values = _resolve_draft_values(conn, data)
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
                old_items = conn.execute(
                    """
                    SELECT * FROM material_outbound_items
                    WHERE outbound_id = ?
                    ORDER BY line_no, id
                    """,
                    (outbound_id,),
                ).fetchall()
                finished_linked = _as_bool(
                    data.get("finishedLinked"),
                    bool(row["finished_linked"]),
                )
                existing = dict(row)
                if old_items:
                    existing.update(dict(old_items[0]))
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
                item_payloads = data.get("items")
                if not isinstance(item_payloads, list) or not item_payloads:
                    item_payloads = [data]
                document_for_finished = dict(row)
                document_for_finished["store_id"] = values["store_id"]
                document_for_finished["warehouse_id"] = values["warehouse_id"]
                finished_fallback_rows = []
                for index, item in enumerate(items):
                    previous = dict(old_items[index]) if index < len(old_items) else {}
                    previous.update(item)
                    finished_fallback_rows.append(previous)
                finished_items = (
                    _draft_finished_items(
                        conn,
                        document_for_finished,
                        finished_fallback_rows,
                        item_payloads,
                    )
                    if finished_linked
                    else [_empty_finished_item() for _ in items]
                )
                first_finished = finished_items[0]
                finished_total = sum(item["quantity"] for item in finished_items)
                total_quantity = sum(item["quantity"] for item in items)
                now = _now()
                conn.execute(
                    """
                    UPDATE material_outbounds SET
                        document_date = ?, store_id = ?, store_name = ?, warehouse_id = ?,
                        warehouse_name = ?, total_quantity = ?,
                        produced_quantity = ?, remark = ?,
                        finished_product_id = ?, finished_product_code = ?,
                        finished_product_name = ?, finished_product_specification = ?,
                        finished_product_unit = ?, finished_warehouse_id = ?,
                        finished_warehouse_name = ?, finished_remark = ?,
                        finished_linked = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        document_date,
                        values["store_id"],
                        values["store_name"],
                        values["warehouse_id"],
                        values["warehouse_name"],
                        total_quantity,
                        finished_total,
                        values["remark"],
                        first_finished["product_id"],
                        first_finished["product_code"],
                        first_finished["product_name"],
                        first_finished["product_specification"],
                        first_finished["product_unit"],
                        first_finished["warehouse_id"],
                        first_finished["warehouse_name"],
                        first_finished["remark"],
                        1 if finished_linked else 0,
                        now,
                        outbound_id,
                    ),
                )
                conn.execute(
                    "DELETE FROM material_outbound_items WHERE outbound_id = ?",
                    (outbound_id,),
                )
                for line_no, item in enumerate(items, start=1):
                    conn.execute(
                        """
                        INSERT INTO material_outbound_items (
                            outbound_id, line_no, product_id, product_code,
                            product_name, specification, unit, quantity, remark, variant_id, variant_name,
                            finished_product_id, finished_variant_id, finished_variant_name,
                            finished_product_code,
                            finished_product_name, finished_product_specification,
                            finished_product_unit, finished_warehouse_id,
                            finished_warehouse_name, finished_quantity,
                            finished_remark
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            outbound_id,
                            line_no,
                            item["product_id"],
                            item["product_code"],
                            item["product_name"],
                            item["specification"],
                            item["unit"],
                            item["quantity"],
                            item["remark"],
                            item.get("variant_id", 0),
                            item.get("variant_name", ""),
                            finished_items[line_no - 1]["product_id"],
                            finished_items[line_no - 1]["variant_id"],
                            finished_items[line_no - 1]["variant_name"],
                            finished_items[line_no - 1]["product_code"],
                            finished_items[line_no - 1]["product_name"],
                            finished_items[line_no - 1]["product_specification"],
                            finished_items[line_no - 1]["product_unit"],
                            finished_items[line_no - 1]["warehouse_id"],
                            finished_items[line_no - 1]["warehouse_name"],
                            finished_items[line_no - 1]["quantity"],
                            finished_items[line_no - 1]["remark"],
                        ),
                    )
                    _save_remark_tag(conn, item["remark"])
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
    data = request.get_json(silent=True) or {}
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
                if document["status"] != "draft":
                    return jsonify(
                        {"success": False, "message": "只有草稿状态可以审核"}
                    ), 409
                if not all(can_access_scope(get_current_user(), scope_type, scope_id) for scope_type, scope_id in _outbound_scope(document)):
                    return _deletion_forbidden()
                movement_exists = conn.execute(
                    """
                    SELECT 1 FROM stock_movements
                    WHERE movement_type = 'out'
                      AND receipt_type = 'raw-material'
                      AND source_document_id = ?
                      AND source_document_no = ?
                      AND source_type IN ('material_outbound', 'legacy')
                    LIMIT 1
                    """,
                    (outbound_id, document["document_no"]),
                ).fetchone()
                if movement_exists:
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
                finished_linked = bool(document["finished_linked"])
                item_payloads = data.get("items")
                if not isinstance(item_payloads, list) or not item_payloads:
                    item_payloads = [data]
                finished_items = (
                    _draft_finished_items(conn, document, items, item_payloads)
                    if finished_linked
                    else [_empty_finished_item() for _ in items]
                )
                first_finished = finished_items[0]
                finished_total = sum(item["quantity"] for item in finished_items)
                for item in items:
                    _post_inventory(conn, document, item)
                finished_inbound = (
                    _create_finished_inbound_draft(conn, document, finished_items)
                    if finished_linked
                    else None
                )
                now = _now()
                conn.execute(
                    """
                    UPDATE material_outbounds SET
                        status = 'reviewed', audited_by = ?,
                        audited_at = ?, produced_quantity = ?,
                        finished_inbound_id = ?, finished_product_id = ?,
                        finished_product_code = ?, finished_product_name = ?,
                        finished_product_specification = ?, finished_product_unit = ?,
                        finished_warehouse_id = ?, finished_warehouse_name = ?,
                        finished_remark = ?, finished_linked = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        _operator(conn),
                        now,
                        finished_total,
                        finished_inbound["id"] if finished_inbound else None,
                        first_finished["product_id"],
                        first_finished["product_code"],
                        first_finished["product_name"],
                        first_finished["product_specification"],
                        first_finished["product_unit"],
                        first_finished["warehouse_id"],
                        first_finished["warehouse_name"],
                        first_finished["remark"],
                        1 if finished_linked else 0,
                        now,
                        outbound_id,
                    ),
                )
                updated = conn.execute(
                    "SELECT * FROM material_outbounds WHERE id = ?",
                    (outbound_id,),
                ).fetchone()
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
                            "审核成功，原材料已出库，成品入库单已生成，等待审核"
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
                if document["status"] != "reviewed":
                    return jsonify(
                        {"success": False, "message": "当前单据未审核"}
                    ), 409
                if not _can_delete_outbound(get_current_user(), document):
                    return _deletion_forbidden()
                if document["delete_requested_at"]:
                    return jsonify({"success": False, "message": "单据正在删除审核中，不能反审核"}), 409
                _reverse_finished_inbound(conn, document)
                _reverse_inventory(conn, document)
                now = _now()
                conn.execute(
                    """
                    UPDATE material_outbounds SET
                        status = 'draft', audited_by = NULL,
                        audited_at = NULL, updated_at = ?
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
                    f"原材料出库单 {updated['document_no']} 已反审核，请重新审核。",
                    event_version=f"reverse:{now}",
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
            if not _can_delete_outbound(get_current_user(), document):
                return _deletion_forbidden()
            if document["status"] == "reviewed":
                return jsonify(
                    {"success": False, "message": "已审核单据需要提交删除申请"}
                ), 409
            if document["status"] == "cancelled":
                if not admin_permission_granted('admin.inventory.material_outbound.delete'):
                    return jsonify({'success': False, 'message': '没有删除原材料出库单的权限'}), 403
                _delete_document(conn, outbound_id)
                conn.commit()
                broadcast_material_outbound_event(
                    "deleted",
                    outbound_id=outbound_id,
                )
                return jsonify({"success": True, "message": "已作废单据已删除"})
            if not admin_permission_granted('admin.inventory.material_outbound.cancel'):
                return jsonify({'success': False, 'message': '没有作废原材料出库单的权限'}), 403
            conn.execute(
                """
                UPDATE material_outbounds
                SET status = 'cancelled', updated_at = ?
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
                if document["delete_requested_at"]:
                    raise ValueError(f"单据 {document['document_no']} 已提交删除申请")
                if document["status"] not in ("draft", "cancelled", "reviewed") or (
                    (document["status"] == "reviewed") != (document["id"] in reviewed_ids)
                ):
                    raise ValueError(f"单据 {document['document_no']} 状态已变化，请刷新后重试")

            now = _now()
            request_version = uuid4().hex
            for document in documents:
                outbound_id = document["id"]
                if outbound_id not in reviewed_ids:
                    _delete_document(conn, outbound_id)
                    continue
                conn.execute(
                    """
                    UPDATE material_outbounds
                    SET delete_requested_by = ?, delete_requested_at = ?, updated_at = ?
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
            conn.commit()
            action = "deletion-requested" if reviewed_ids else "deleted"
            _broadcast_deletion_changes(ids, action)
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 409
    except Exception:
        current_app.logger.exception("Failed to request material outbound deletion")
        return jsonify({"success": False, "message": "提交删除失败，请重试"}), 500
    return jsonify({
        "success": True,
        "deletedCount": len(ids) - len(reviewed_ids),
        "requestedCount": len(reviewed_ids),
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
            SET delete_requested_by = NULL, delete_requested_at = NULL, updated_at = ?
            WHERE id = ?
            """,
            (_now(), outbound_id),
        )
        complete_audit_notifications(conn, _DELETION_NOTIFICATION_TYPE, outbound_id)
        conn.commit()
        broadcast_material_outbound_event("deletion-withdrawn", outbound_id=outbound_id)
    return jsonify({"success": True, "message": "已撤销删除申请"})


@material_outbounds_bp.route("/material-outbounds/deletion-approvals", methods=["POST"])
@require_admin_permission(_OUTBOUND_PAGE_PERMISSION)
@require_admin_permission('admin.inventory.material_outbound.delete_approve')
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
                if document["status"] != "reviewed" or not document["delete_requested_at"]:
                    raise ValueError(f"单据 {document_no} 不在删除审核中，请刷新后重试")
                try:
                    _reverse_finished_inbound(conn, document)
                    _reverse_inventory(conn, document)
                except ValueError as exc:
                    raise ValueError(f"单据 {document_no} 无法删除：{exc}") from exc
                _delete_document(conn, document["id"])
            conn.commit()
            _broadcast_deletion_changes(ids, "deleted")
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 409
    except Exception:
        current_app.logger.exception("Failed to approve material outbound deletion")
        return jsonify({"success": False, "message": "删除审核失败，请重试"}), 500
    return jsonify({"success": True, "deletedCount": len(ids)})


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
            now = _now()
            conn.execute(
                """
                UPDATE material_outbounds
                SET status = 'draft', updated_at = ?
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
