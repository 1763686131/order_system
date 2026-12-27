"""Purchase order master/detail and approval workflow APIs."""

import threading
import json
import sqlite3
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from uuid import uuid4

from flask import Blueprint, jsonify, request

from utils.system_settings import attribute_stock_merged

from utils.auth import admin_permission_granted, current_identity, require_admin_permission, require_any_admin_permission
from utils.db import get_db
from utils.document_numbers import configured_document_number
from utils.store_visibility import store_is_visible
from utils.purchase_pricing import purchase_line_amounts
from utils.notifications import create_audit_notifications, complete_audit_notifications
from utils.permission_catalog import ADMIN_PURCHASE_ORDER_PERMISSIONS, ADMIN_ROUTE_BRANCH_PERMISSIONS
from utils.supplier_ledger import (
    FinanceError, balance, business_date, cents, check_scope, check_version, idempotent_result,
    inbound_purchase_finance, post_inbound_payables, save_operation, scope_sql, source_summary,
)


purchase_orders_bp = Blueprint("purchase_orders", __name__, url_prefix="/api")
_write_lock = threading.Lock()
_MONEY_QUANT = Decimal("0.01")
_STATUSES = {"draft", "pending", "approved", "partial", "completed", "cancelled", "rejected"}
_PAYMENT_METHODS = {"cash", "wechat", "acceptance", "bank_transfer", "other"}


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _text(value, limit=None):
    value = "" if value is None else str(value).strip()
    return value[:limit] if limit else value


def _number(value, default=Decimal("0")):
    if value in (None, ""):
        return default
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("数值格式不正确")
    if not number.is_finite():
        raise ValueError("数值必须是有限数字")
    return number


def _optional_int(value, field):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field}必须是整数")


def _required_int(value, field):
    parsed = _optional_int(value, field)
    if parsed is None:
        raise ValueError(f"请选择{field}")
    return parsed


def _status(value):
    value = _text(value or "draft").lower()
    if value not in _STATUSES:
        raise ValueError("采购订单状态无效")
    return value


def _product_table(product_type):
    if product_type == "finished-product":
        return "products"
    if product_type == "raw-material":
        return "raw_material_products"
    raise ValueError("商品分类无效")


def _product_exists(conn, product_type, product_id):
    return conn.execute(
        f"SELECT 1 FROM {_product_table(product_type)} WHERE id = ?", (product_id,)
    ).fetchone() is not None


def _normalize_items(conn, raw_items, existing_items=None, store_id=None, preserve_request=False, tax_enabled=False):
    if raw_items is None:
        raw_items = existing_items or []
    if not isinstance(raw_items, list):
        raise ValueError("采购订单明细必须是数组")

    existing_by_id = {
        int(item["id"]): item
        for item in (existing_items or [])
        if item.get("id") is not None
    }
    if preserve_request:
        submitted_ids = [
            _optional_int(item.get("id", item.get("orderItemId")), "明细ID")
            for item in raw_items if isinstance(item, dict) and item.get("productId", item.get("product_id"))
        ]
        if len(submitted_ids) != len(existing_by_id) or set(submitted_ids) != set(existing_by_id):
            raise ValueError("采购申请明细不能增删，请在原明细中填写实际采购数量")
    normalized = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        existing_id = _optional_int(raw.get("id", raw.get("orderItemId")), "明细ID")
        existing = existing_by_id.get(existing_id or -1)
        product_type = _text(
            raw.get("productType", raw.get("product_type", existing.get("product_type") if existing else "raw-material"))
        ) or "raw-material"
        _product_table(product_type)
        product_id = _optional_int(raw.get("productId", raw.get("product_id", existing.get("product_id") if existing else None)), "商品ID")
        product_name = _text(
            raw.get("productName", raw.get("name", raw.get("product_name"))), 160
        )
        if product_id is None and not product_name:
            continue
        if product_id is not None:
            if not _product_exists(conn, product_type, product_id):
                raise ValueError(f"商品 ID {product_id} 不存在")
            product = conn.execute(
                f"""
                SELECT product.code, product.name, product.specification,
                       product.enable_attributes, product.attribute_combinations,
                       unit.name AS unit_name
                FROM {_product_table(product_type)} AS product
                LEFT JOIN units AS unit ON unit.id = product.unit_id
                WHERE product.id = ?
                """,
                (product_id,),
            ).fetchone()
            if product:
                product_name = product_name or product["name"] or ""
                product_code = _text(raw.get("productCode", raw.get("code")), 80) or (product["code"] or "")
                specification = _text(raw.get("specification", raw.get("spec")), 180) or (product["specification"] or "")
                unit = _text(raw.get("unit", raw.get("unitName")), 40) or (product["unit_name"] or "")
            else:
                product_code = _text(raw.get("productCode", raw.get("code")), 80)
                specification = _text(raw.get("specification", raw.get("spec")), 180)
                unit = _text(raw.get("unit", raw.get("unitName")), 40)
        else:
            product_code = _text(raw.get("productCode", raw.get("code")), 80)
            specification = _text(raw.get("specification", raw.get("spec")), 180)
            unit = _text(raw.get("unit", raw.get("unitName")), 40)

        variant_id = _optional_int(
            raw.get("variantId", raw.get("variant_id", existing.get("variant_id") if existing else None)),
            "商品规格ID",
        ) or 0
        if variant_id < 0:
            raise ValueError("商品规格ID无效")
        product_variants = []
        if product_id is not None and product is not None and product["enable_attributes"]:
            try:
                product_variants = json.loads(product["attribute_combinations"] or "[]")
            except (TypeError, ValueError):
                product_variants = []
            if not isinstance(product_variants, list):
                product_variants = []
        if not attribute_stock_merged(conn) and any(
            isinstance(variant, dict) and variant.get("enabled") is not False
            for variant in product_variants
        ) and not variant_id:
            raise ValueError("请选择商品规格")
        variant_name = ''
        if variant_id:
            if product_id is None or product is None or not product["enable_attributes"]:
                raise ValueError("所选商品没有可用规格")
            selected_variant = next((variant for variant in product_variants
                                     if isinstance(variant, dict)
                                     and str(variant.get("id")) == str(variant_id)), None)
            if selected_variant is None:
                raise ValueError("所选商品规格不存在")
            if selected_variant.get("enabled") is False and not (
                existing and int(existing.get("variant_id") or 0) == variant_id
            ):
                raise ValueError("所选商品规格已停用")
            variant_name = _text(selected_variant.get("name"), 180)

        ordered = _number(raw.get("orderedQty", raw.get("quantity", raw.get("qty", raw.get("ordered_qty")))))
        if ordered <= 0:
            raise ValueError("申请数量必须大于 0")
        if preserve_request and (
            ordered != _number(existing["ordered_qty"])
            or product_id != existing["product_id"]
            or product_type != existing["product_type"]
            or variant_id != int(existing.get("variant_id") or 0)
        ):
            raise ValueError("申请物料和申请数量不能修改，请填写实际采购数量")
        actual_value = raw.get("actualPurchaseQty", raw.get(
            "actual_purchase_qty", existing.get("actual_purchase_qty") if existing else None
        ))
        actual = None if actual_value in (None, "") else _number(actual_value)
        if actual is not None and actual <= 0:
            raise ValueError("实际采购数量必须大于 0")
        purchase_quantity = actual if actual is not None else ordered
        price_value = raw.get("unitPrice", raw.get("price", raw.get("unit_price")))
        unit_price = None if price_value in (None, "") else _number(price_value)
        if unit_price is not None and unit_price < 0:
            raise ValueError("采购单价不能为负数")
        included_value = raw.get("taxIncludedPrice", raw.get("tax_included_price"))
        included_price = None if not tax_enabled or included_value in (None, "") else _number(included_value)
        if included_price is not None and included_price < 0:
            raise ValueError("含税单价不能为负数")
        if tax_enabled and unit_price is None and included_price is None:
            raise ValueError("需要发票时请填写含税单价，以计算含税金额")
        amount_value = raw.get("amount", raw.get("totalAmount"))
        amount = (
            (purchase_quantity * unit_price).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)
            if unit_price is not None
            else _number(amount_value) if amount_value not in (None, "")
            else None
        )
        if amount is not None and amount < 0:
            raise ValueError("采购金额不能为负数")
        tax_rate = _number(raw.get("taxRate", raw.get(
            "tax_rate", existing.get("tax_rate", 13) if existing else 13
        ))) if tax_enabled else Decimal("0")
        if tax_rate < 0 or tax_rate > 100:
            raise ValueError("税点必须在 0 到 100 之间")
        tax_base = purchase_quantity * unit_price if unit_price is not None else (amount or Decimal("0"))
        tax_amount = (tax_base * tax_rate / Decimal("100")).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)
        if included_price is not None:
            pricing = purchase_line_amounts(purchase_quantity, unit_price, tax_rate, included_price)
            unit_price = _number(pricing["unit_price"])
            amount = _number(pricing["amount"])
            tax_amount = _number(pricing["tax_amount"])
        warehouse_value = raw.get(
            "warehouseId",
            raw.get("warehouse_id", existing.get("warehouse_id") if existing else None),
        )
        warehouse_id = _optional_int(warehouse_value, "明细仓库ID")
        if warehouse_id is not None:
            warehouse = conn.execute(
                "SELECT store_id FROM warehouses WHERE id = ?", (warehouse_id,)
            ).fetchone()
            if warehouse is None:
                raise ValueError("明细仓库不存在")
            if store_id is not None and warehouse["store_id"] != store_id:
                raise ValueError("明细仓库必须属于申请门店")
        category_id = _optional_int(
            raw.get("categoryId", raw.get("category_id", existing.get("category_id") if existing else None)),
            "分类ID",
        )
        category_name = _text(
            raw.get("categoryName", raw.get("category_name", existing.get("category_name") if existing else "")), 120
        )
        if category_id is not None:
            if warehouse_id is None:
                raise ValueError("选择分类前请先选择仓库")
            warehouse_row = conn.execute(
                "SELECT categories FROM warehouses WHERE id = ?", (warehouse_id,)
            ).fetchone()
            try:
                categories = json.loads(warehouse_row["categories"] or "[]") if warehouse_row else []
            except (TypeError, ValueError):
                categories = []
            category = next((entry for entry in categories if str(entry.get("id")) == str(category_id)), None)
            if not category:
                raise ValueError("明细分类必须属于所选仓库")
            category_name = category_name or _text(category.get("name"), 120)
        supplier_value = raw.get(
            "supplierId",
            raw.get("supplier_id", existing.get("supplier_id") if existing else None),
        )
        supplier_id = _optional_int(supplier_value, "明细供应商ID")
        if supplier_id is not None and not conn.execute(
            "SELECT 1 FROM suppliers WHERE id = ? AND status = 'active'", (supplier_id,)
        ).fetchone():
            raise ValueError("明细供应商不存在或已停用")
        received = _number(existing.get("received_qty", 0) if existing else 0)
        supplied_received = raw.get("receivedQty", raw.get("received_qty"))
        if supplied_received not in (None, "") and _number(supplied_received) != received:
            raise ValueError("已入库数量只能由入库审核更新")
        normalized.append(
            {
                "id": existing_id,
                "line_no": len(normalized) + 1,
                "product_type": product_type,
                "product_id": product_id,
                "variant_id": variant_id,
                "variant_name": variant_name,
                "warehouse_id": warehouse_id,
                "category_id": category_id,
                "category_name": category_name,
                "supplier_id": supplier_id,
                "product_code": product_code,
                "product_name": product_name,
                "specification": specification,
                "unit": unit,
                "ordered_qty": float(ordered),
                "actual_purchase_qty": float(actual) if actual is not None else None,
                "received_qty": float(received),
                "unit_price": float(unit_price) if unit_price is not None else None,
                "tax_included_price": float(included_price) if included_price is not None else None,
                "tax_rate": float(tax_rate),
                "tax_amount": float(tax_amount),
                "amount": float(amount) if amount is not None else None,
                "remark": _text(raw.get("remark"), 500),
            }
        )
    if not normalized:
        raise ValueError("至少添加一条采购明细")
    return normalized


def _purchase_finance_values(conn, data, existing, total_amount, store_id):
    payment_value = data.get("paymentAmount", data.get("payment_amount", existing.get("payment_amount")))
    payment_amount = total_amount if payment_value in (None, "") else _number(payment_value).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)
    other_fees = _number(data.get("otherFees", data.get("other_fees", existing.get("other_fees", 0)))).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)
    current_payment = _number(
        data.get("currentPayment", data.get("current_payment", existing.get("current_payment", 0)))
    ).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)
    invoice_required = data.get("invoiceRequired", existing.get("invoice_required", False))
    if not isinstance(invoice_required, (bool, int)) or invoice_required not in (True, False, 0, 1):
        raise ValueError("需发票必须是布尔值")
    payment_method = _text(data.get("paymentMethod", existing.get("payment_method", ""))).lower()
    if payment_method and payment_method not in _PAYMENT_METHODS:
        raise ValueError("付款方式无效")
    payment_account_id = _optional_int(
        data.get("paymentAccountId", existing.get("payment_account_id")),
        "对公账户ID",
    )
    if payment_amount is not None and payment_amount < 0:
        raise ValueError("折后金额不能为负数")
    if other_fees < 0:
        raise ValueError("其它费用不能为负数")
    if current_payment < 0:
        raise ValueError("已付金额不能为负数")
    if current_payment > 0 and not payment_method:
        raise ValueError("填写已付金额时请选择付款方式")
    settlement_account = _text(
        data.get("settlementAccount", data.get("settlement_account", existing.get("settlement_account"))),
        160,
    )
    if payment_method == "bank_transfer":
        if current_payment > 0 and payment_account_id is None:
            raise ValueError("请选择对公付款账户")
        if payment_account_id is not None:
            account = conn.execute(
                "SELECT account_name FROM bank_accounts WHERE id = ? AND store_id = ?",
                (payment_account_id, store_id),
            ).fetchone()
            if not account:
                raise ValueError("对公付款账户不存在或不属于申请门店")
            settlement_account = account["account_name"]
    else:
        payment_account_id = None
    if payment_method == "other" and current_payment > 0 and not settlement_account:
        raise ValueError("请填写其它付款方式说明")
    return {
        "payment_amount": float(payment_amount) if payment_amount is not None else None,
        "other_fees": float(other_fees),
        "settlement_account": settlement_account,
        "current_payment": float(current_payment),
        "invoice_required": int(bool(invoice_required)),
        "payment_method": payment_method,
        "payment_account_id": payment_account_id,
    }


def _order_values(conn, data, existing=None, audit=False):
    existing = existing or {}
    order_date = business_date(data.get("orderDate", data.get("order_date", existing.get("order_date"))))
    supplier_value = data.get("supplierId", data.get("supplier_id", existing.get("supplier_id")))
    supplier_id = _optional_int(supplier_value, "供应商ID")
    if supplier_id is not None and not conn.execute(
        "SELECT 1 FROM suppliers WHERE id = ? AND status = 'active'", (supplier_id,)
    ).fetchone():
        raise ValueError("供应商不存在或已停用")
    requested_status = _status(data.get("status", existing.get("status", "draft")))
    if requested_status not in ("draft", "pending"):
        raise ValueError("新建或编辑采购订单只能保存为草稿或待审核")
    store_id = _optional_int(data.get("storeId", data.get("store_id", existing.get("store_id"))), "门店ID")
    if store_id is None or not conn.execute('SELECT 1 FROM stores WHERE id = ?', (store_id,)).fetchone():
        raise ValueError("请选择有效申请门店")
    check_scope(store_id)
    items = _normalize_items(
        conn, data.get("items"), existing.get("_items"), store_id,
        preserve_request=audit,
        tax_enabled=bool(data.get("invoiceRequired", existing.get("invoice_required", False))),
    )
    # Keep existing callers that submit one master supplier compatible.
    if supplier_id is not None:
        for item in items:
            if item["supplier_id"] is None:
                item["supplier_id"] = supplier_id
    item_suppliers = {item["supplier_id"] for item in items if item["supplier_id"] is not None}
    supplier_id = (
        next(iter(item_suppliers))
        if len(item_suppliers) == 1 and all(item["supplier_id"] is not None for item in items)
        else None
    )
    total_quantity = sum(Decimal(str(
        item["actual_purchase_qty"] if item["actual_purchase_qty"] is not None else item["ordered_qty"]
    )) for item in items)
    total_amount = sum(
        (Decimal(str(item["amount"])) for item in items if item["amount"] is not None),
        Decimal("0"),
    ).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)
    total_tax = sum((Decimal(str(item["tax_amount"])) for item in items), Decimal("0"))
    return {
        **_purchase_finance_values(conn, data, existing, total_amount + total_tax, store_id),
        "order_no": existing["order_no"] if existing.get("purchase_review") else _text(
            data.get("orderNo", data.get("order_no", existing.get("order_no"))), 80
        ),
        "order_date": order_date,
        "expected_date": _text(data.get("expectedDate", data.get("expected_date", existing.get("expected_date"))), 20),
        "store_id": store_id,
        "supplier_id": supplier_id,
        "remark": _text(data.get("remark", existing.get("remark")), 500),
        "purchaser": _text(data.get("purchaser", existing.get("purchaser")), 80),
        "creator": _text(data.get("creator", existing.get("creator")), 80),
        "status": requested_status,
        "items": items,
        "total_quantity": float(total_quantity),
        "total_amount": float(total_amount),
    }


def _supplier_payable(conn, supplier_ids):
    supplier_ids = sorted({int(supplier_id) for supplier_id in supplier_ids if supplier_id is not None})
    if not supplier_ids:
        return 0.0
    return sum(balance(conn, supplier_id)["payableBalance"] for supplier_id in supplier_ids)


def _receipt_percent(received, planned):
    if not planned:
        return 0
    if planned - received <= 1e-7:
        return 100
    return min(99.99, float((Decimal(str(received)) * 100 / Decimal(str(planned))).quantize(
        _MONEY_QUANT, rounding=ROUND_HALF_UP)))


def _serialize_item(row):
    item = dict(row)
    ordered = float(item.pop("ordered_qty", 0) or 0)
    actual = item.pop("actual_purchase_qty")
    purchase_quantity = float(actual) if actual is not None else ordered
    received = float(item.pop("received_qty", 0) or 0)
    amount = item.pop("amount", None)
    item["orderItemId"] = item.pop("id", None)
    item["productId"] = item.pop("product_id", None)
    item["variantId"] = int(item.pop("variant_id", 0) or 0)
    item["variantName"] = item.pop("variant_name", "") or (item.get("specification") if item["variantId"] else "") or ""
    item["warehouseId"] = item.pop("warehouse_id", None)
    item["warehouseName"] = ""
    supplier_id = item.pop("supplier_id", None)
    item["productType"] = item.pop("product_type", "raw-material")
    item["categoryId"] = item.pop("category_id", None)
    item["categoryName"] = item.pop("category_name", "") or ""
    item["productCode"] = item.pop("product_code", "") or ""
    item["productName"] = item.pop("product_name", "") or ""
    item["specification"] = item.pop("specification", "") or ""
    item["unit"] = item.pop("unit", "") or ""
    item["orderedQty"] = ordered
    item["actualPurchaseQty"] = float(actual) if actual is not None else None
    item["effectivePurchaseQty"] = purchase_quantity
    item["receivedQty"] = received
    item["remainingQty"] = max(0, purchase_quantity - received)
    item["overReceivedQty"] = max(0, received - purchase_quantity)
    item["fulfillmentProgress"] = _receipt_percent(received, purchase_quantity)
    item["unitPrice"] = item.pop("unit_price", None)
    item["amount"] = amount
    item["taxRate"] = item.pop("tax_rate", 0) or 0
    item["taxAmount"] = item.pop("tax_amount", 0) or 0
    item["taxIncludedAmount"] = (
        float((_number(amount) + _number(item["taxAmount"])).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP))
        if amount is not None else None
    )
    included_price = item.pop("tax_included_price", None)
    item["priceBasis"] = "included" if included_price is not None else "exclusive"
    item["taxIncludedPrice"] = included_price if included_price is not None else (
        float((_number(item["unitPrice"]) * (1 + _number(item["taxRate"]) / 100)).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )) if item["unitPrice"] is not None else None
    )
    item["supplierId"] = supplier_id
    item["supplierName"] = ""
    return item


def _serialize_order(conn, row, include_items=True):
    order = dict(row)
    order["reviewHistory"] = json.loads(order.pop("purchase_review", None) or "[]")
    order["shortClosure"] = json.loads(order.pop("short_closure", None) or "null")
    supplier = conn.execute(
        "SELECT supplier_name FROM suppliers WHERE id = ?", (row["supplier_id"],)
    ).fetchone()
    order["orderId"] = order.pop("id", None)
    order["orderNo"] = order.pop("order_no", "")
    order["sourceType"] = order.pop("source_type")
    order["orderDate"] = order.pop("order_date", "")
    order["expectedDate"] = order.pop("expected_date", "") or ""
    order["storeId"] = order.pop("store_id", None)
    store = conn.execute(
        "SELECT name FROM stores WHERE id = ?", (order["storeId"],)
    ).fetchone()
    order["storeName"] = store["name"] if store else ""
    order["supplierId"] = order.pop("supplier_id", None)
    order["supplierName"] = supplier["supplier_name"] if supplier else ""
    order["purchaser"] = order.pop("purchaser", "") or ""
    order["creator"] = order.pop("creator", "") or ""
    order["paymentAmount"] = order.pop("payment_amount", None)
    order["otherFees"] = order.pop("other_fees", 0) or 0
    order["settlementAccount"] = order.pop("settlement_account", "") or ""
    order["currentPayment"] = order.pop("current_payment", 0) or 0
    pending = order["status"] in ("draft", "pending", "rejected")
    previous = _active_order_payment(conn, row["id"]) if pending else None
    order["paidAmount"] = -previous["delta_cents"] / 100 if previous else (0 if pending else order["currentPayment"])
    order["pendingPayment"] = pending and order["currentPayment"] > 0
    order["invoiceRequired"] = bool(order.pop("invoice_required", 0))
    order["paymentMethod"] = order.pop("payment_method", "") or ""
    order["paymentAccountId"] = order.pop("payment_account_id", None)
    order["totalQuantity"] = order.pop("total_quantity", 0) or 0
    order["totalAmount"] = order.pop("total_amount", 0) or 0
    order["auditedBy"] = order.pop("audited_by", "") or ""
    order["auditedAt"] = order.pop("audited_at", None)
    order["createdBy"] = order.pop("created_by", "") or ""
    order["createdAt"] = order.pop("created_at", "") or ""
    order["updatedAt"] = order.pop("updated_at", "") or ""
    order["inboundDeletedAt"] = order.pop("inbound_deleted_at", None)
    if include_items:
        items = conn.execute(
            "SELECT * FROM purchase_order_items WHERE order_id = ? ORDER BY line_no, id",
            (row["id"],),
        ).fetchall()
        order["items"] = [_serialize_item(item) for item in items]
        supplier_ids = [item["supplierId"] for item in order["items"] if item["supplierId"] is not None]
        supplier_rows = {}
        if supplier_ids:
            placeholders = ",".join("?" for _ in set(supplier_ids))
            supplier_rows = {
                row["id"]: row["supplier_name"]
                for row in conn.execute(
                    f"SELECT id, supplier_name FROM suppliers WHERE id IN ({placeholders})",
                    tuple(sorted(set(supplier_ids))),
                ).fetchall()
            }
        for item in order["items"]:
            item["supplierName"] = supplier_rows.get(item["supplierId"], "")
        warehouse_ids = {item["warehouseId"] for item in order["items"] if item["warehouseId"] is not None}
        warehouse_rows = {}
        if warehouse_ids:
            placeholders = ",".join("?" for _ in warehouse_ids)
            warehouse_rows = {
                warehouse["id"]: warehouse["name"]
                for warehouse in conn.execute(
                    f"SELECT id, name FROM warehouses WHERE id IN ({placeholders})",
                    tuple(sorted(warehouse_ids)),
                ).fetchall()
            }
        for item in order["items"]:
            item["warehouseName"] = warehouse_rows.get(item["warehouseId"], "")
        if not order["supplierName"]:
            order["supplierName"] = "、".join(dict.fromkeys(
                item["supplierName"] for item in order["items"] if item["supplierName"]
            ))
        order["orderItems"] = order["items"]
    selected_supplier_ids = [
        item["supplierId"] for item in order.get("items", [])
        if item.get("supplierId") is not None
    ]
    if include_items:
        order["totalTaxAmount"] = round(sum(item["taxAmount"] for item in order["items"]), 2)
    else:
        order["totalTaxAmount"] = float(conn.execute(
            "SELECT COALESCE(SUM(tax_amount), 0) FROM purchase_order_items WHERE order_id = ?",
            (row["id"],),
        ).fetchone()[0])
    order["totalTaxIncludedAmount"] = round(order["totalAmount"] + order["totalTaxAmount"], 2)
    order_payable_base = (
        float(order["paymentAmount"])
        if order["paymentAmount"] is not None
        else order["totalTaxIncludedAmount"]
    )
    order["estimatedAmount"] = max(0.0, order_payable_base + float(order["otherFees"] or 0))
    order.update(source_summary(conn, "purchase_order_id", row["id"]))
    estimated_amount = float(order["estimatedAmount"] or 0)
    current_payment = float(order["paidAmount"] or 0)
    if order["shortClosure"] and order["shortClosure"]["status"] == "closed":
        estimated_amount = order["confirmedPayable"]
        order["estimatedAmount"] = estimated_amount
    order["estimatedUnpaidAmount"] = max(0.0, round(estimated_amount - current_payment, 2))
    order["prepaidAmount"] = max(0.0, round(current_payment - estimated_amount, 2))
    order["purchasePaymentStatus"] = (
        "prepaid" if order["prepaidAmount"] > 0 else
        "paid" if order["estimatedUnpaidAmount"] <= 0 else
        "partial" if current_payment > 0 else
        "unpaid"
    )
    order["orderPayable"] = order["confirmedPayable"]
    order["currentPayable"] = (
        order["unpaidAmount"] if order["payableCount"] else
        max(0.0, round(order["estimatedAmount"] - current_payment, 2))
    )
    order["unpaidAmount"] = order["currentPayable"]
    if not order["payableCount"]:
        order["invoiceStatus"] = "unbilled" if order["invoiceRequired"] else "not_required"
        order["paymentStatus"] = (
            "paid" if order["currentPayable"] <= 0 else
            "partial" if current_payment > 0 else "unpaid"
        )
    order["supplierPayable"] = _supplier_payable(conn, selected_supplier_ids)
    from utils.purchase_invoice_orders import order_invoice_summary
    order.update(order_invoice_summary(
        conn, row["id"], order["billedAmount"], order["confirmedPayable"], order["invoiceStatus"],
    ))
    items = order.get("items", [])
    order["requestedTotalQuantity"] = sum(item["orderedQty"] for item in items)
    order["actualTotalQuantity"] = (
        sum(item["actualPurchaseQty"] for item in items)
        if items and all(item["actualPurchaseQty"] is not None for item in items) else None
    )
    planned = [item for item in items if item["effectivePurchaseQty"] > 0]
    units = {(item["unit"] or "").strip() for item in planned}
    order["progressBasis"] = "quantity" if len(units) == 1 else "lines"
    order["completedLineCount"] = sum(item["remainingQty"] <= 0.0000001 for item in planned)
    order["totalLineCount"] = len(planned)
    order["receivedQuantity"] = sum(item["receivedQty"] for item in items)
    receipts = conn.execute(
        """SELECT COUNT(*) AS count,
                  MAX(CASE WHEN procurement_audited_at IS NOT NULL THEN id END) AS origin_id,
                  MAX(CASE WHEN procurement_audited_at IS NOT NULL THEN document_no END) AS origin_no,
                  MAX(CASE WHEN procurement_audited_at IS NOT NULL THEN settlement_type END) AS settlement_type
           FROM stock_inbounds WHERE purchase_order_id = ?""",
        (row["id"],),
    ).fetchone()
    order["inboundCount"] = receipts["count"]
    if receipts["origin_id"]:
        order["originInboundId"] = receipts["origin_id"]
        order["originInboundNo"] = receipts["origin_no"]
        order["settlementType"] = receipts["settlement_type"]
    order["hasInbound"] = order["inboundCount"] > 0
    if order["progressBasis"] == "quantity":
        target = sum(item["effectivePurchaseQty"] for item in planned)
        fulfilled = sum(item["effectivePurchaseQty"] if item["remainingQty"] <= 1e-7
                        else max(0, item["receivedQty"]) for item in planned)
    else:
        target, fulfilled = len(planned), order["completedLineCount"]
    order["fulfillmentProgress"] = _receipt_percent(fulfilled, target)
    return order


def _serialize_received_purchase_order(conn, row):
    """Show an independent warehouse receipt in the procurement order queue."""
    from routes.stock_inbounds import _serialize_document

    inbound = _serialize_document(conn, row)
    posted = row["status"] in ("reviewed", "posted")
    items = []
    for source in inbound["items"]:
        warehouse = conn.execute(
            "SELECT name FROM warehouses WHERE id = ?", (source["warehouseId"],),
        ).fetchone()
        quantity = float(source["receivedQty"])
        items.append({
            **source, "orderItemId": source["id"], "inboundItemId": source["id"],
            "warehouseName": warehouse["name"] if warehouse else "",
            "orderedQty": quantity, "actualPurchaseQty": quantity,
            "effectivePurchaseQty": quantity, "warehouseReceivedQty": quantity,
            "receivedQty": quantity if posted else 0, "remainingQty": 0 if posted else quantity,
            "fulfillmentProgress": 100 if posted else 0,
            "amount": None if source["unitPrice"] is None else
                round(source["totalAmount"] - source["taxAmount"], 2),
        })
    completed = bool(inbound["procurementAuditedAt"])
    finance = inbound_purchase_finance(row)
    payment_amount = finance.get("payment_amount", inbound["totalAmount"])
    other_fees = finance.get("other_fees", 0)
    current_payment = finance.get("current_payment", inbound["allocatedAmount"])
    estimated_amount = 0 if inbound["settlementType"] == "none" else round(payment_amount + other_fees, 2)
    payment_status = inbound["paymentStatus"] if inbound["payableCount"] else (
        "paid" if estimated_amount <= current_payment else "partial" if current_payment else "unpaid"
    )
    return {
        **inbound, "orderId": f"warehouse-inbound-{row['id']}",
        "sourceType": "warehouse-inbound", "inboundId": row["id"],
        "orderNo": inbound["documentNo"], "orderDate": inbound["documentDate"],
        "status": "completed" if completed else "rejected" if row["status"] == "rejected" else "pending",
        "auditedAt": inbound["procurementAuditedAt"], "auditedBy": inbound["procurementAuditedBy"],
        "inboundStatus": inbound["status"], "expectedDate": inbound["documentDate"],
        "items": items, "orderItems": items,
        "totalTaxAmount": inbound["totalTax"],
        "totalTaxIncludedAmount": inbound["totalAmount"],
        "requestedTotalQuantity": inbound["totalQuantity"],
        "actualTotalQuantity": inbound["totalQuantity"],
        "receivedQuantity": inbound["totalQuantity"] if posted else 0, "fulfillmentProgress": 100 if posted else 0,
        "progressBasis": "quantity" if len({item["unit"] for item in items}) == 1 else "lines",
        "completedLineCount": len(items) if posted else 0, "totalLineCount": len(items),
        "inboundCount": int(posted), "hasInbound": posted, "batches": [inbound],
        "estimatedAmount": estimated_amount, "paymentAmount": payment_amount,
        "currentPayment": current_payment, "otherFees": other_fees,
        "estimatedUnpaidAmount": max(0, round(estimated_amount - current_payment, 2)),
        "prepaidAmount": max(0, round(current_payment - estimated_amount, 2)),
        "purchasePaymentStatus": payment_status,
        "invoiceRequired": bool(finance.get("invoice_required", inbound["invoiceStatus"] != "not_required")),
        "paymentMethod": finance.get("payment_method", ""),
        "paymentAccountId": finance.get("payment_account_id"),
        "settlementAccount": finance.get("settlement_account", ""),
        "remark": finance.get("remark", inbound.get("remark", "")),
        "creator": inbound.get("created_by", ""), "purchaser": finance.get("purchaser", ""),
    }


def _existing_values(conn, order_id):
    row = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
    if not row:
        return None, None
    values = dict(row)
    values["_items"] = [
        dict(item)
        for item in conn.execute(
            "SELECT * FROM purchase_order_items WHERE order_id = ? ORDER BY line_no, id", (order_id,)
        ).fetchall()
    ]
    return row, values


def _insert_items(conn, order_id, items):
    for item in items:
        cursor = conn.execute(
            """
            INSERT INTO purchase_order_items (
                order_id, line_no, product_type, product_id, variant_id, product_code, product_name,
                supplier_id, warehouse_id, category_id, category_name, specification, unit,
                ordered_qty, actual_purchase_qty, received_qty, unit_price, tax_included_price, tax_rate, tax_amount, amount, remark
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id, item["line_no"], item["product_type"], item["product_id"], item["variant_id"],
                item["product_code"], item["product_name"], item["supplier_id"], item["warehouse_id"],
                item["category_id"], item["category_name"], item["specification"], item["unit"],
                item["ordered_qty"], item["actual_purchase_qty"], item["received_qty"], item["unit_price"],
                item.get("tax_included_price"), item["tax_rate"], item["tax_amount"], item["amount"], item["remark"],
            ),
        )
        item["id"] = cursor.lastrowid
        conn.execute('UPDATE purchase_order_items SET variant_name = ? WHERE id = ?',
                     (item.get('variant_name', ''), item['id']))


def _validate_audit_items(conn, items, store_id):
    if not items:
        raise ValueError("采购订单没有有效明细")
    if any(float(item.get("ordered_qty") or 0) <= 0 for item in items):
        raise ValueError("采购数量必须大于 0")
    if any(item.get("actual_purchase_qty") is None or float(item["actual_purchase_qty"]) <= 0 for item in items):
        raise ValueError("审核前请为每项物料补充实际采购数量")
    if any(item.get("supplier_id") is None for item in items):
        raise ValueError("审核前请为每项物料补充采购供应商")
    if any(item.get("unit_price") is None for item in items):
        raise ValueError("审核前请为每项物料补充采购单价")
    supplier_ids = {int(item["supplier_id"]) for item in items}
    placeholders = ",".join("?" for _ in supplier_ids)
    active_supplier_count = conn.execute(
        f"SELECT COUNT(*) AS count FROM suppliers WHERE status = 'active' AND id IN ({placeholders}) "
        "AND (store_id IS NULL OR store_id = ?)",
        (*sorted(supplier_ids), store_id),
    ).fetchone()["count"]
    if active_supplier_count != len(supplier_ids):
        raise ValueError("采购明细中存在不存在或已停用的供应商")
    return next(iter(supplier_ids)) if len(supplier_ids) == 1 else None


def _make_order_no(conn, order_date, order_id, number_type="purchase_order"):
    return configured_document_number(
        conn, number_type, order_date,
        sequence_value=order_id, exclude_id=order_id, reserve=True,
    )


def _active_order_payment(conn, order_id):
    return conn.execute(
        """SELECT t.* FROM bank_account_transactions t
           WHERE t.source_type = 'purchase_order_payment' AND t.source_id = ?
             AND t.reversal_of_id IS NULL
             AND NOT EXISTS (
                 SELECT 1 FROM bank_account_transactions r WHERE r.reversal_of_id = t.id
             )
           ORDER BY t.id DESC LIMIT 1""",
        (order_id,),
    ).fetchone()

def _reverse_order_bank_payment(conn, order_id):
    original = _active_order_payment(conn, order_id)
    if not original:
        return
    account = conn.execute(
        "SELECT * FROM bank_accounts WHERE id = ? AND store_id = ?",
        (original["bank_account_id"], original["store_id"]),
    ).fetchone()
    if not account:
        raise FinanceError("原对公账户不存在，无法冲销付款", 409)
    balance_cents = cents(account["balance"], nonnegative=False)
    restored_cents = balance_cents - original["delta_cents"]
    reversal_date = max(_now()[:10], original["business_date"])
    conn.execute(
        """INSERT INTO bank_account_transactions (
            bank_account_id, store_id, business_date, source_type, source_id, document_no,
            document_version, delta_cents, balance_after_cents, created_by, created_at, reversal_of_id
        ) VALUES (?, ?, ?, 'purchase_order_payment', ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            account["id"], original["store_id"], reversal_date, order_id, original["document_no"],
            original["document_version"], -original["delta_cents"], restored_cents,
            current_identity(), _now(), original["id"],
        ),
    )
    conn.execute(
        "UPDATE bank_accounts SET balance = ?, updated_at = ? WHERE id = ?",
        (float(Decimal(restored_cents) / 100), _now(), account["id"]),
    )


def _post_order_bank_payment(conn, order, source_type="purchase_order_payment"):
    payment_cents = cents(order["current_payment"])
    # Older pending orders may already have a payment. Keep a matching entry intact.
    previous = _active_order_payment(conn, order["id"])
    if previous:
        if (order["payment_method"] == "bank_transfer"
                and order["payment_account_id"] == previous["bank_account_id"]
                and order["store_id"] == previous["store_id"] and payment_cents == -previous["delta_cents"]):
            return
        _reverse_order_bank_payment(conn, order["id"])
    if order["payment_method"] != "bank_transfer" or payment_cents <= 0:
        return
    account = conn.execute(
        "SELECT * FROM bank_accounts WHERE id = ? AND store_id = ?",
        (order["payment_account_id"], order["store_id"]),
    ).fetchone()
    if not account:
        raise FinanceError("对公付款账户不存在或不属于申请门店", 409)
    balance_cents = cents(account["balance"], nonnegative=False)
    if balance_cents < payment_cents:
        raise FinanceError("对公账户余额不足，无法入账", 409)
    balance_after = balance_cents - payment_cents
    business_date = order["order_date"]
    conn.execute(
        """INSERT INTO bank_account_transactions (
            bank_account_id, store_id, business_date, source_type, source_id, document_no,
            document_version, delta_cents, balance_after_cents, created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            account["id"], order["store_id"], business_date, source_type, order["id"], order["order_no"],
            order["version"], -payment_cents, balance_after, current_identity(), _now(),
        ),
    )
    conn.execute(
        "UPDATE bank_accounts SET balance = ?, updated_at = ? WHERE id = ?",
        (float(Decimal(balance_after) / 100), _now(), account["id"]),
    )


def _convert_independent_receipt(conn, receipt, items, finance):
    """Create the purchase order and link the original receipt in the audit transaction."""
    from routes.stock_inbounds import _complete_inbound_audit_notifications, _post_items

    order_items = [{
        **item,
        "inbound_item_id": item["id"],
        "category_id": None,
        "category_name": "",
        "ordered_qty": item["received_qty"],
        "actual_purchase_qty": item["received_qty"],
        "amount": round(item["total_amount"] - item["tax_amount"], 2),
    } for item in items]
    supplier_ids = {item["supplier_id"] for item in order_items}
    supplier_id = next(iter(supplier_ids)) if len(supplier_ids) == 1 else None
    audited_at = _now()
    auditor = current_identity()
    order_id = conn.execute(
        """INSERT INTO purchase_orders (
               order_no, order_date, expected_date, store_id, supplier_id, remark,
               purchaser, creator, payment_amount, other_fees, settlement_account, current_payment,
               invoice_required, payment_method, payment_account_id, status, total_quantity, total_amount,
               audited_by, audited_at, created_by, created_at, updated_at
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?, ?, ?, ?, ?, ?, ?)""",
        (
            f"TEMP-{uuid4().hex}", receipt["document_date"], receipt["document_date"],
            receipt["store_id"], supplier_id, finance["remark"], finance["purchaser"], auditor,
            finance["payment_amount"], finance["other_fees"], finance["settlement_account"],
            finance["current_payment"], finance["invoice_required"], finance["payment_method"],
            finance["payment_account_id"], receipt["total_quantity"],
            round(receipt["total_amount"] - receipt["total_tax"], 2), auditor, audited_at,
            auditor, receipt["created_at"], audited_at,
        ),
    ).lastrowid
    conn.execute("UPDATE purchase_orders SET order_no = ?, purchase_review = ? WHERE id = ?",
                 (_make_order_no(conn, receipt["document_date"], order_id), receipt["purchase_review"], order_id))
    _insert_items(conn, order_id, order_items)
    for order_item, inbound_item in zip(order_items, items):
        inbound_item["purchase_order_item_id"] = order_item["id"]
        conn.execute(
            """UPDATE stock_inbound_items SET purchase_order_item_id = ?, expected_qty = received_qty
               WHERE id = ? AND inbound_id = ?""",
            (order_item["id"], order_item["inbound_item_id"], receipt["id"]),
        )
        if inbound_item["payable_transaction_id"]:
            conn.execute(
                """UPDATE supplier_account_transactions SET purchase_order_id = ?, purchase_order_item_id = ?
                   WHERE source_type = 'stock_inbound' AND source_id = ? AND source_item_id = ?""",
                (order_id, order_item["id"], receipt["id"], inbound_item["id"]),
            )
    conn.execute(
        """UPDATE stock_inbounds SET purchase_order_id = ?, document_source = 'purchase-order',
           supplier_id = ?, procurement_finance = ?, procurement_audited_by = ?, procurement_audited_at = ?,
           status = 'reviewed', posted_at = COALESCE(posted_at, ?),
           audited_by = CASE WHEN status = 'draft' THEN ? ELSE audited_by END,
           updated_at = ?, version = version + 1 WHERE id = ?""",
        (order_id, supplier_id, json.dumps(finance, ensure_ascii=False), auditor, audited_at,
         audited_at, auditor, audited_at, receipt["id"]),
    )
    linked_receipt = conn.execute("SELECT * FROM stock_inbounds WHERE id = ?", (receipt["id"],)).fetchone()
    if receipt["status"] == "draft":
        _post_items(conn, linked_receipt, items)
    order = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
    _post_order_bank_payment(conn, order)
    post_inbound_payables(conn, linked_receipt, items)
    _complete_inbound_audit_notifications(conn, receipt["id"])
    return order


@purchase_orders_bp.route("/purchase-orders", methods=["GET"])
@require_any_admin_permission('admin.route.purchase.orders', 'admin.route.purchase.inbound', 'admin.route.purchase.returns', 'admin.route.purchase.invoices')
def list_purchase_orders():
    requested_status = _text(request.args.get("status"))
    try:
        if requested_status:
            requested_status = _status(requested_status)
        with get_db() as conn:
            sql = "SELECT * FROM purchase_orders WHERE 1 = 1"
            scoped, params = scope_sql(alias="purchase_orders")
            sql += scoped
            if requested_status:
                sql += " AND status = ?"
                params.append(requested_status)
            sql += " ORDER BY order_date DESC, id DESC"
            rows = conn.execute(sql, params).fetchall()
            orders = [_serialize_order(conn, row) for row in rows]
            can_read_purchase_orders = admin_permission_granted(
                ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"]
            )
            if can_read_purchase_orders and request.args.get("excludeWarehouseInbound") != "1":
                scoped, inbound_params = scope_sql(alias="stock_inbounds")
                received = conn.execute(
                    """SELECT * FROM stock_inbounds WHERE purchase_order_id IS NULL AND document_source = 'other'
                       AND status IN ('draft', 'rejected', 'reviewed', 'posted')
                       AND (settlement_type = 'pending_supplier' OR procurement_audited_at IS NOT NULL)"""
                    + scoped + " ORDER BY document_date DESC, id DESC", inbound_params,
                ).fetchall()
                for row in received:
                    warehouse_ids = [line["warehouse_id"] or row["warehouse_id"] for line in conn.execute(
                        "SELECT warehouse_id FROM stock_inbound_items WHERE inbound_id = ?", (row["id"],),
                    )]
                    try:
                        check_scope(row["store_id"], [row["warehouse_id"], *warehouse_ids])
                    except FinanceError:
                        continue
                    order = _serialize_received_purchase_order(conn, row)
                    if not requested_status or order["status"] == requested_status:
                        orders.append(order)
            orders.sort(key=lambda order: (order["orderDate"], order["createdAt"]), reverse=True)
            return jsonify(orders)
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400


@purchase_orders_bp.route("/purchase-orders/inbound/<int:inbound_id>", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"])
def get_received_purchase_order(inbound_id):
    from routes.supplier_finance import inbound_row
    from routes.stock_inbounds import is_independent_purchase

    try:
        with get_db() as conn:
            row, _ = inbound_row(conn, inbound_id, require_pending=False, allow_converted=True)
            if row["purchase_order_id"]:
                order = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (row["purchase_order_id"],)).fetchone()
                return jsonify(_serialize_order(conn, order))
            if row["status"] not in ("draft", "rejected", "reviewed", "posted") or not (
                is_independent_purchase(row) or row["procurement_audited_at"]
            ):
                raise FinanceError("该单据不在采购审核流程中", 409)
            return jsonify(_serialize_received_purchase_order(conn, row))
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status


@purchase_orders_bp.route("/purchase-orders/inbound/<int:inbound_id>/audit", methods=["POST"])
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"])
def audit_received_purchase_order(inbound_id):
    from routes.supplier_finance import inbound_row, update_inbound_purchasing
    from routes.stock_inbounds import _document_values, _inbound_has_stock_movements, is_independent_purchase

    if not admin_permission_granted(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"]):
        return jsonify({"success": False, "message": "无权查看采购订单"}), 403
    data = request.get_json(silent=True) or {}
    try:
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row, items = inbound_row(conn, inbound_id, require_pending=False, allow_converted=True)
                replay, token = idempotent_result(conn, f"received-purchase:{inbound_id}:audit", data)
                if replay:
                    return jsonify(replay)
                if row["procurement_audited_at"]:
                    raise FinanceError("该入库单已完成采购审核", 409)
                if not is_independent_purchase(row):
                    raise FinanceError("该单据不在采购审核流程中", 409)
                if row["status"] not in ("reviewed", "posted"):
                    if row["status"] != "draft":
                        raise FinanceError("该单据不在采购审核流程中", 409)
                    if _inbound_has_stock_movements(conn, row):
                        raise FinanceError("待审单据已有库存流水，请检查单据状态", 409)
                    _document_values(conn, {}, existing=dict(row, _items=items), for_post=True)
                check_version(data, row)
                requested = data.get("items")
                if not items or not isinstance(requested, list) or len(requested) != len(items):
                    raise ValueError("采购审核必须提交全部入库明细")
                by_id = {item["id"]: item for item in items}
                submitted_ids = set()
                for item in requested:
                    if not isinstance(item, dict):
                        raise ValueError("采购明细格式不正确")
                    item_id = _required_int(item.get("inboundItemId"), "入库明细ID")
                    source = by_id.get(item_id)
                    if not source or item_id in submitted_ids:
                        raise ValueError("采购明细必须对应原入库单且不能重复")
                    submitted_ids.add(item_id)
                    for field in ("orderedQty", "actualPurchaseQty", "receivedQty", "warehouseReceivedQty"):
                        if field in item and _number(item[field]) != _number(source["received_qty"]):
                            raise ValueError("仓库实收数量不能由采购审核修改")
                    for field, column in (
                        ("productId", "product_id"), ("variantId", "variant_id"),
                        ("warehouseId", "warehouse_id"),
                    ):
                        if field in item and _optional_int(item[field], field) != source[column]:
                            raise ValueError("仓库入库物料和仓库不能由采购审核修改")
                    for field, column in (("batchNo", "batch_no"), ("productType", "product_type")):
                        if field in item and item[field] != source[column]:
                            raise ValueError("仓库入库类型和批次不能由采购审核修改")
                if data.get("storeId") is not None and _optional_int(data["storeId"], "门店") != row["store_id"]:
                    raise ValueError("入库门店不能由采购审核修改")
                if data.get("orderDate") is not None and data["orderDate"] != row["document_date"]:
                    raise ValueError("入库日期不能由采购审核修改")
                updated = update_inbound_purchasing(conn, row, items, data, allow_draft=True)
                finance = {
                    **_purchase_finance_values(
                        conn, data, {"invoice_required": True, **inbound_purchase_finance(row)},
                        _number(updated["total_amount"]), row["store_id"],
                    ),
                    "purchaser": _text(data.get("purchaser"), 80),
                    "remark": _text(data.get("remark", row["remark"]), 500),
                }
                if updated["settlement_type"] == "none":
                    if finance["current_payment"] > 0:
                        raise ValueError("无需结算的单据不能填写已付金额")
                    finance.update(payment_amount=0, other_fees=0, invoice_required=0,
                                   payment_method="", payment_account_id=None, settlement_account="")
                current_items = [dict(item) for item in conn.execute(
                    "SELECT * FROM stock_inbound_items WHERE inbound_id = ? ORDER BY line_no, id",
                    (inbound_id,),
                ).fetchall()]
                order = _convert_independent_receipt(conn, updated, current_items, finance)
                return jsonify(save_operation(conn, token, {
                    "success": True, "message": "采购审核通过，已生成采购订单并完成入库",
                    "purchaseOrder": _serialize_order(conn, order),
                }))
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except (ValueError, TypeError) as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except sqlite3.IntegrityError as exc:
        if "purchase_orders.order_no" in str(exc):
            return jsonify({"success": False, "message": "采购订单号冲突，审核未完成"}), 409
        raise


@purchase_orders_bp.route("/purchase-orders/<int:order_id>", methods=["GET"])
@require_any_admin_permission('admin.route.purchase.orders', 'admin.route.purchase.inbound', 'admin.purchase.order.edit')
def get_purchase_order(order_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            return jsonify({"success": False, "message": "采购订单不存在"}), 404
        if not store_is_visible(conn, row["store_id"]):
            return jsonify({"success": False, "message": "所属门店已停用"}), 404
        try:
            check_scope(row["store_id"])
        except FinanceError as exc:
            return jsonify({"success": False, "message": str(exc)}), exc.status
        return jsonify(_serialize_order(conn, row))


@purchase_orders_bp.route("/purchase-orders/<int:order_id>/available-inbound", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
def get_available_inbound(order_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            return jsonify({"success": False, "message": "采购订单不存在"}), 404
        if not store_is_visible(conn, row["store_id"]):
            return jsonify({"success": False, "message": "所属门店已停用"}), 404
        if json.loads(row["short_closure"] or "{}").get("status") == "pending":
            return jsonify({"success": False, "message": "短收结案待采购确认，暂不能继续收货"}), 409
        if row["status"] not in ("approved", "partial"):
            return jsonify({"success": False, "message": "采购订单未审核或已完成入库，不能创建补充入库"}), 409
        try:
            check_scope(row["store_id"])
        except FinanceError as exc:
            return jsonify({"success": False, "message": str(exc)}), exc.status
        order = _serialize_order(conn, row)
        first_inbound = conn.execute(
            "SELECT document_no FROM stock_inbounds WHERE purchase_order_id = ? ORDER BY id LIMIT 1",
            (order_id,),
        ).fetchone()
        order["inboundDocumentNo"] = first_inbound["document_no"] if first_inbound else ""
        return jsonify(order)


@purchase_orders_bp.route("/purchase-orders", methods=["POST"])
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS["create"])
def create_purchase_order():
    data = request.get_json(silent=True) or {}
    return _create_purchase_order(data, "purchase-order")


def _warehouse_application(data, *, default_status):
    """New and revised warehouse requests contain only the applicant's fields."""
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ValueError("采购申请明细必须是数组")
    application = {
        key: data.get(key) for key in (
            "orderDate", "expectedDate", "storeId", "creator", "remark",
        )
    }
    application["items"] = [
        {key: item.get(key) for key in (
            "productType", "productId", "variantId", "productCode", "productName", "warehouseId",
            "categoryId", "categoryName", "specification", "unit", "orderedQty", "remark",
        )}
        for item in data["items"] if isinstance(item, dict)
    ]
    application["status"] = data.get("status", default_status)
    return application


@purchase_orders_bp.route("/purchase-inbound-applications", methods=["POST"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS['create'])
def create_purchase_application():
    try:
        application = _warehouse_application(request.get_json(silent=True), default_status="pending")
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    return _create_purchase_order(application, "inbound-application")


@purchase_orders_bp.route("/purchase-inbound-applications/<int:order_id>", methods=["PUT"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS['edit'])
def update_purchase_application(order_id):
    data = request.get_json(silent=True) or {}
    try:
        application = _warehouse_application(data, default_status="draft")
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row, existing = _existing_values(conn, order_id)
                if not row or row["source_type"] != "inbound-application":
                    return jsonify({"success": False, "message": "采购申请不存在"}), 404
                if row["status"] not in ("draft", "pending", "rejected"):
                    return jsonify({"success": False, "message": "采购申请已审核，不能编辑"}), 409
                check_scope(row["store_id"])
                check_version(data, row)
                if any(item["received_qty"] for item in existing["_items"]) or conn.execute(
                    "SELECT 1 FROM stock_inbounds WHERE purchase_order_id = ? LIMIT 1",
                    (order_id,),
                ).fetchone():
                    raise FinanceError("采购申请已被入库，不能修改", 409)
                # A reversed audit can leave invoice, price and actual quantity on the
                # order. Rebuild from the request alone, keeping its identity and history.
                values = _order_values(conn, application)
                complete_audit_notifications(conn, "purchase_application_correction", order_id)
                now = _now()
                conn.execute(
                    """
                    UPDATE purchase_orders SET order_date = ?, expected_date = ?, store_id = ?,
                        supplier_id = ?, remark = ?, purchaser = ?, creator = ?, payment_amount = ?,
                        other_fees = ?, settlement_account = ?, current_payment = ?, invoice_required = ?,
                        payment_method = ?, payment_account_id = ?, status = ?,
                        total_quantity = ?, total_amount = ?, updated_at = ?, version = version + 1
                    WHERE id = ?
                    """,
                    (
                        values["order_date"], values["expected_date"],
                        values["store_id"], values["supplier_id"], values["remark"], values["purchaser"],
                        values["creator"], values["payment_amount"], values["other_fees"],
                        values["settlement_account"], values["current_payment"], values["invoice_required"],
                        values["payment_method"], values["payment_account_id"], values["status"],
                        values["total_quantity"], values["total_amount"], now, order_id,
                    ),
                )
                conn.execute("DELETE FROM purchase_order_items WHERE order_id = ?", (order_id,))
                _insert_items(conn, order_id, values["items"])
                updated = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
                if row["status"] == "pending":
                    complete_audit_notifications(conn, "purchase_order", order_id)
                if values["status"] == "pending":
                    create_audit_notifications(
                        conn, "purchase_order", order_id, updated["order_no"],
                        f"采购订单 {updated['order_no']} 已提交，请及时审核。",
                        event_version=f"submitted:{updated['version']}",
                    )
                return jsonify({"success": True, "purchaseOrder": _serialize_order(conn, updated)})
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception as exc:
        if "UNIQUE constraint failed: purchase_orders.order_no" in str(exc):
            return jsonify({"success": False, "message": "采购订单号已存在"}), 409
        return jsonify({"success": False, "message": "采购申请更新失败", "detail": str(exc)}), 500


def _create_purchase_order(data, source_type):
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                values = _order_values(conn, data)
                now = _now()
                cursor = conn.execute(
                    """
                    INSERT INTO purchase_orders (
                        order_no, order_date, expected_date, store_id, supplier_id, remark,
                        purchaser, creator, payment_amount, other_fees, settlement_account,
                        current_payment, invoice_required, payment_method, payment_account_id,
                        status, total_quantity, total_amount, created_by, created_at, updated_at, source_type
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        values["order_no"] or f"TEMP-{now.replace(' ', '').replace(':', '').replace('-', '')}",
                        values["order_date"], values["expected_date"], values["store_id"], values["supplier_id"],
                        values["remark"], values["purchaser"], values["creator"], values["payment_amount"],
                        values["other_fees"], values["settlement_account"], values["current_payment"],
                        values["invoice_required"], values["payment_method"], values["payment_account_id"],
                        values["status"], values["total_quantity"], values["total_amount"],
                        current_identity(), now, now, source_type,
                    ),
                )
                order_id = cursor.lastrowid
                if not values["order_no"]:
                    conn.execute(
                        "UPDATE purchase_orders SET order_no = ? WHERE id = ?",
                        (_make_order_no(
                            conn, values["order_date"], order_id,
                            "purchase_application" if source_type == "inbound-application" else "purchase_order",
                        ), order_id),
                    )
                _insert_items(conn, order_id, values["items"])
                row = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
                if values["status"] == "pending":
                    create_audit_notifications(
                        conn, "purchase_order", order_id, row["order_no"],
                        f"采购订单 {row['order_no']} 已提交，请及时审核。",
                    )
                return jsonify({"success": True, "id": order_id, "purchaseOrder": _serialize_order(conn, row)}), 201
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception as exc:
        if "UNIQUE constraint failed: purchase_orders.order_no" in str(exc):
            return jsonify({"success": False, "message": "采购订单号已存在"}), 409
        return jsonify({"success": False, "message": "采购订单保存失败", "detail": str(exc)}), 500


@purchase_orders_bp.route("/purchase-orders/<int:order_id>", methods=["PUT"])
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS["edit"])
def update_purchase_order(order_id):
    data = request.get_json(silent=True) or {}
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row, existing = _existing_values(conn, order_id)
                if not row:
                    return jsonify({"success": False, "message": "采购订单不存在"}), 404
                if row["source_type"] == "inbound-application":
                    raise FinanceError("请在采购执行中修改采购申请", 409)
                if row["status"] not in ("draft", "pending", "rejected"):
                    return jsonify({"success": False, "message": "已审核或已入库的采购订单不能编辑"}), 409
                check_scope(row["store_id"])
                check_version(data, row)
                if any(float(item.get("received_qty") or 0) > 0 for item in existing["_items"]):
                    return jsonify({"success": False, "message": "已有入库数量的采购订单不能编辑"}), 409
                values = _order_values(conn, data, existing)
                now = _now()
                conn.execute(
                    """
                    UPDATE purchase_orders SET order_no = ?, order_date = ?, expected_date = ?, store_id = ?,
                        supplier_id = ?, remark = ?, purchaser = ?, creator = ?, payment_amount = ?,
                        other_fees = ?, settlement_account = ?, current_payment = ?, invoice_required = ?,
                        payment_method = ?, payment_account_id = ?, status = ?,
                        total_quantity = ?, total_amount = ?, updated_at = ?, version = version + 1
                    WHERE id = ?
                    """,
                    (
                        values["order_no"] or row["order_no"], values["order_date"], values["expected_date"],
                        values["store_id"], values["supplier_id"], values["remark"], values["purchaser"],
                        values["creator"], values["payment_amount"], values["other_fees"],
                        values["settlement_account"], values["current_payment"], values["invoice_required"],
                        values["payment_method"], values["payment_account_id"], values["status"],
                        values["total_quantity"], values["total_amount"], now, order_id,
                    ),
                )
                conn.execute("DELETE FROM purchase_order_items WHERE order_id = ?", (order_id,))
                _insert_items(conn, order_id, values["items"])
                updated = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
                if row["status"] == "pending":
                    complete_audit_notifications(conn, "purchase_order", order_id)
                if values["status"] == "pending":
                    create_audit_notifications(
                        conn, "purchase_order", order_id, updated["order_no"],
                        f"采购订单 {updated['order_no']} 已提交，请及时审核。",
                        event_version=f"submitted:{updated['version']}",
                    )
                return jsonify({"success": True, "purchaseOrder": _serialize_order(conn, updated)})
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception as exc:
        if "UNIQUE constraint failed: purchase_orders.order_no" in str(exc):
            return jsonify({"success": False, "message": "采购订单号已存在"}), 409
        return jsonify({"success": False, "message": "采购订单更新失败", "detail": str(exc)}), 500


@purchase_orders_bp.route("/purchase-orders/<int:order_id>", methods=["DELETE"])
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS["delete"])
def delete_purchase_order(order_id):
    with _write_lock:
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
            if not row:
                return jsonify({"success": False, "message": "采购订单不存在"}), 404
            if row["status"] not in ("draft", "pending"):
                return jsonify({"success": False, "message": "已审核或已入库的采购订单不能删除"}), 409
            try:
                check_scope(row["store_id"])
                check_version(request.get_json(silent=True) or {}, row)
            except FinanceError as exc:
                return jsonify({"success": False, "message": str(exc)}), exc.status
            if conn.execute("SELECT 1 FROM stock_inbounds WHERE purchase_order_id = ?", (order_id,)).fetchone():
                return jsonify({"success": False, "message": "订单已被入库，不能删除"}), 409
            from utils.purchase_invoice_orders import order_has_invoices
            if order_has_invoices(conn, order_id):
                return jsonify({"success": False, "message": "采购订单已有发票记录，不能删除"}), 409
            _reverse_order_bank_payment(conn, order_id)
            complete_audit_notifications(conn, "purchase_order", order_id)
            conn.execute("DELETE FROM purchase_order_items WHERE order_id = ?", (order_id,))
            conn.execute("DELETE FROM purchase_orders WHERE id = ?", (order_id,))
            return jsonify({"success": True, "deleted": True})


@purchase_orders_bp.route("/purchase-inbound-applications/<int:order_id>", methods=["DELETE"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"])
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS['delete'])
def delete_purchase_inbound_application(order_id):
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM purchase_orders WHERE id = ?", (order_id,)
                ).fetchone()
                if not row or row["source_type"] != "inbound-application":
                    return jsonify({"success": False, "message": "采购申请不存在"}), 404
                if row["status"] not in ("draft", "pending"):
                    return jsonify({"success": False, "message": "采购订单审核通过后不能删除"}), 409
                check_scope(row["store_id"])
                check_version(request.get_json(silent=True) or {}, row)
                if conn.execute(
                    "SELECT 1 FROM stock_inbounds WHERE purchase_order_id = ? LIMIT 1",
                    (order_id,),
                ).fetchone():
                    return jsonify({"success": False, "message": "采购申请已被入库，不能删除"}), 409
                from utils.purchase_invoice_orders import order_has_invoices
                if order_has_invoices(conn, order_id):
                    raise FinanceError("采购申请已有发票记录，不能删除", 409)
                complete_audit_notifications(conn, "purchase_order", order_id)
                conn.execute("DELETE FROM purchase_order_items WHERE order_id = ?", (order_id,))
                conn.execute("DELETE FROM purchase_orders WHERE id = ?", (order_id,))
                return jsonify({"success": True, "deleted": True})
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status


def _review_reason(data):
    reason = data.get("reason")
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 300:
        raise FinanceError("请填写原因，最多 300 字")
    return reason.strip()


def _require_current_version(data, row):
    if data.get("version") is None:
        raise FinanceError("缺少单据版本，请刷新后重试", 409)
    check_version(data, row)


@purchase_orders_bp.post("/purchase-orders/<int:document_id>/reject", defaults={"inbound": False})
@purchase_orders_bp.post("/purchase-orders/inbound/<int:document_id>/reject", defaults={"inbound": True})
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"])
def reject_purchase_document(document_id, inbound):
    from routes.supplier_finance import inbound_row
    from routes.stock_inbounds import _complete_inbound_audit_notifications, _inbound_has_stock_movements

    if not admin_permission_granted(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"]):
        return jsonify({"success": False, "message": "无权退回采购单据"}), 403
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "退回信息格式有误"}), 400
    try:
        with _write_lock, get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if inbound:
                row, items = inbound_row(conn, document_id)
                if row["status"] != "draft" or row["procurement_audited_at"] or _inbound_has_stock_movements(conn, row):
                    raise FinanceError("仅未入库的待审核独立入库单可退回", 409)
                document_no = row["document_no"]
            else:
                row, existing = _existing_values(conn, document_id)
                if not row:
                    raise FinanceError("采购单据不存在", 404)
                check_scope(row["store_id"])
                if row["status"] != "pending":
                    raise FinanceError("仅待审核采购单据可退回", 409)
                items = existing["_items"]
                document_no = row["order_no"]
            _require_current_version(data, row)
            item_id = _optional_int(data.get("itemId"), "明细编号")
            if item_id is not None and not any(item["id"] == item_id for item in items):
                raise FinanceError("退回明细与单据不匹配，请刷新")
            now = _now()
            reason = _review_reason(data)
            history = json.loads(row["purchase_review"] or "[]")
            history.append({
                "by": current_identity(), "at": now, "version": row["version"], "reason": reason,
                "lines": [{"number": i, "productName": item["product_name"], "unit": item["unit"],
                           "quantity": item["received_qty" if inbound else "ordered_qty"],
                           "batchNo": item.get("batch_no") or "", "flagged": item["id"] == item_id}
                          for i, item in enumerate(items, 1)],
            })
            table = "stock_inbounds" if inbound else "purchase_orders"
            conn.execute(
                f"UPDATE {table} SET status = 'rejected', purchase_review = ?, updated_at = ?, version = version + 1 WHERE id = ?",
                (json.dumps(history, ensure_ascii=False), now, document_id),
            )
            if inbound:
                _complete_inbound_audit_notifications(conn, document_id)
            else:
                complete_audit_notifications(conn, "purchase_order", document_id)
            if inbound or row["source_type"] == "inbound-application":
                scope = [("store", row["store_id"])]
                scope.extend(("warehouse", item["warehouse_id"]) for item in items if item["warehouse_id"])
                create_audit_notifications(
                    conn, "purchase_inbound_correction" if inbound else "purchase_application_correction",
                    document_id, document_no, f"{document_no} 已退回，请修改后重新提交。{reason}",
                    event_version=str(row["version"]), recipient_scope=scope,
                )
            return jsonify({"success": True, "message": "已退回修改"})
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400


@purchase_orders_bp.post("/purchase-orders/<int:order_id>/short-close")
def resolve_short_receipt(order_id):
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "结案信息格式有误"}), 400
    action = data.get("action")
    if action not in ("request", "approve", "decline"):
        return jsonify({"success": False, "message": "请选择短收结案操作"}), 400
    is_request = action == "request"
    branch = "inbound" if is_request else "orders"
    if not admin_permission_granted(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"][branch]) or (
            not admin_permission_granted(ADMIN_PURCHASE_ORDER_PERMISSIONS['edit' if is_request else 'audit'])):
        return jsonify({"success": False, "message": "无权处理短收结案"}), 403
    try:
        with _write_lock, get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row, existing = _existing_values(conn, order_id)
            if not row:
                raise FinanceError("采购订单不存在", 404)
            check_scope(row["store_id"], [item["warehouse_id"] for item in existing["_items"] if item["warehouse_id"]])
            _require_current_version(data, row)
            closure = json.loads(row["short_closure"] or "{}")
            if row["status"] != "partial" or row["inbound_deleted_at"]:
                raise FinanceError("仅部分入库的订单可申请短收结案", 409)
            if is_request == (closure.get("status") == "pending"):
                raise FinanceError("短收申请状态已变化，请刷新", 409)
            now = _now()
            status = "partial"
            if is_request:
                if conn.execute("SELECT 1 FROM stock_inbounds WHERE purchase_order_id = ? AND status = 'draft'",
                                (order_id,)).fetchone():
                    raise FinanceError("请先处理未完成的收货草稿", 409)
                history = closure.pop("history", [])
                if closure:
                    history.append(closure)
                closure = {"status": "pending", "reason": _review_reason(data), "requestedBy": current_identity(),
                           "requestedAt": now, "history": history}
                create_audit_notifications(
                    conn, "purchase_short_close", order_id, row["order_no"],
                    f"{row['order_no']} 申请短收结案。{closure['reason']}", event_version=str(row["version"]),
                    recipient_scope=[("store", row["store_id"])],
                )
            else:
                if action == "approve":
                    summary = _serialize_order(conn, row)
                    if summary["advanceBilledAmount"] > 0:
                        raise FinanceError("仍有已开票未到货金额，请先处理发票差额", 409)
                    status = "completed"
                else:
                    closure["declineReason"] = _review_reason(data)
                closure.update(status="closed" if action == "approve" else "declined",
                               reviewedAt=now, reviewedBy=current_identity())
                complete_audit_notifications(conn, "purchase_short_close", order_id)
            conn.execute(
                """UPDATE purchase_orders SET status = ?, short_closure = ?, updated_at = ?,
                   version = version + 1 WHERE id = ?""",
                (status, json.dumps(closure, ensure_ascii=False), now, order_id),
            )
            updated = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
            return jsonify({"success": True, "purchaseOrder": _serialize_order(conn, updated)})
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status


@purchase_orders_bp.route("/purchase-orders/<int:order_id>/audit", methods=["POST"])
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"])
def audit_purchase_order(order_id):
    if not admin_permission_granted(ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"]):
        return jsonify({"success": False, "message": "无权审核采购订单"}), 403
    data = request.get_json(silent=True) or {}
    try:
        with _write_lock:
            with get_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row, existing = _existing_values(conn, order_id)
                if not row:
                    return jsonify({"success": False, "message": "采购订单不存在"}), 404
                check_scope(row["store_id"])
                replay, token = idempotent_result(conn, f"purchase-order:{order_id}:audit", data)
                if replay:
                    return jsonify(replay)
                if row["status"] in ("approved", "partial", "completed"):
                    return jsonify(save_operation(conn, token, {
                        "success": True, "purchaseOrder": _serialize_order(conn, row),
                    }))
                if row["status"] != "pending":
                    return jsonify({"success": False, "message": "只有待审核采购订单可以审核"}), 409
                check_version(data, row)
                audit_items = existing["_items"]
                audit_values = None
                if data.get("items") is not None:
                    audit_values = _order_values(conn, {**data, "status": "pending"}, existing, audit=True)
                    audit_items = audit_values["items"]
                master_supplier_id = _validate_audit_items(conn, audit_items, audit_values["store_id"] if audit_values else row["store_id"])
                if audit_values is not None:
                    now = _now()
                    conn.execute(
                        """
                        UPDATE purchase_orders SET order_no = ?, order_date = ?, expected_date = ?,
                            store_id = ?, supplier_id = ?, remark = ?, purchaser = ?, creator = ?,
                            payment_amount = ?, other_fees = ?, settlement_account = ?, current_payment = ?,
                            invoice_required = ?, payment_method = ?, payment_account_id = ?,
                            status = ?, total_quantity = ?, total_amount = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            audit_values["order_no"] or row["order_no"], audit_values["order_date"],
                            audit_values["expected_date"], audit_values["store_id"], master_supplier_id,
                            audit_values["remark"], audit_values["purchaser"], audit_values["creator"],
                            audit_values["payment_amount"], audit_values["other_fees"],
                            audit_values["settlement_account"], audit_values["current_payment"],
                            audit_values["invoice_required"], audit_values["payment_method"],
                            audit_values["payment_account_id"],
                            "pending", audit_values["total_quantity"], audit_values["total_amount"], now, order_id,
                        ),
                    )
                    conn.execute("DELETE FROM purchase_order_items WHERE order_id = ?", (order_id,))
                    _insert_items(conn, order_id, audit_values["items"])
                now = _now()
                conn.execute(
                    "UPDATE purchase_orders SET status = 'approved', supplier_id = ?, audited_by = ?, audited_at = ?, updated_at = ?, version = version + 1 WHERE id = ?",
                    (master_supplier_id, current_identity(), now, now, order_id),
                )
                complete_audit_notifications(conn, "purchase_order", order_id)
                updated = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
                _post_order_bank_payment(conn, updated)
                return jsonify(save_operation(conn, token, {"success": True, "message": "采购订单审核成功", "purchaseOrder": _serialize_order(conn, updated)}))
    except FinanceError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception as exc:
        return jsonify({"success": False, "message": "采购订单审核失败", "detail": str(exc)}), 500


@purchase_orders_bp.route("/purchase-orders/<int:order_id>/audit", methods=["DELETE"])
@require_admin_permission(ADMIN_PURCHASE_ORDER_PERMISSIONS["reverse_audit"])
def reverse_audit_purchase_order(order_id):
    with _write_lock:
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
            if not row:
                return jsonify({"success": False, "message": "采购订单不存在"}), 404
            if row["status"] not in ("approved",):
                return jsonify({"success": False, "message": "只有已审核且尚未入库的采购订单可以反审核"}), 409
            try:
                check_scope(row["store_id"])
                check_version(request.get_json(silent=True) or {}, row)
            except FinanceError as exc:
                return jsonify({"success": False, "message": str(exc)}), exc.status
            if conn.execute("SELECT 1 FROM stock_inbounds WHERE purchase_order_id = ?", (order_id,)).fetchone():
                return jsonify({"success": False, "message": "订单已被入库，请先处理关联入库单"}), 409
            from utils.purchase_invoice_orders import order_has_invoices
            if order_has_invoices(conn, order_id, active_only=True):
                return jsonify({"success": False, "message": "采购订单已有发票，请先撤销确认并删除相关发票再反审核"}), 409
            received = conn.execute(
                "SELECT COALESCE(SUM(received_qty), 0) AS quantity FROM purchase_order_items WHERE order_id = ?",
                (order_id,),
            ).fetchone()["quantity"]
            if float(received or 0) > 0:
                return jsonify({"success": False, "message": "采购订单已有入库数量，不能反审核"}), 409
            try:
                _reverse_order_bank_payment(conn, order_id)
            except FinanceError as exc:
                return jsonify({"success": False, "message": str(exc)}), exc.status
            now = _now()
            conn.execute(
                "UPDATE purchase_orders SET status = 'pending', audited_by = NULL, audited_at = NULL, updated_at = ?, version = version + 1 WHERE id = ?",
                (now, order_id),
            )
            updated = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
            create_audit_notifications(
                conn, "purchase_order", order_id, updated["order_no"],
                f"采购订单 {updated['order_no']} 已反审核，请重新审核。",
                event_version=f"reverse:{now}",
            )
            return jsonify({"success": True, "message": "采购订单已反审核", "purchaseOrder": _serialize_order(conn, updated)})
