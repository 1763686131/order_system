"""Account-scoped export field layouts for administrative pages."""

import json

from flask import Blueprint, jsonify, request

from utils.auth import get_current_user, permission_granted, require_admin_access
from utils.db import get_db
from utils.export_templates import business_template_choices


export_settings_bp = Blueprint("export_settings", __name__, url_prefix="/api/export-settings")

EXPORT_SCOPES = {
    "sales-orders": (
        ("admin.route.sales.orders", "admin.sales.order.export"),
        ("serial", "orderNumber", "date", "customer", "receiver", "phone", "address",
         "goods", "quantity", "unit", "unitPrice", "amount", "totalAmount", "receivable", "received", "unreceived",
         "status", "remark"),
    ),
    "reconciliation": (
        ("admin.route.finance.receivables", "admin.finance.customer_statement.export"),
        ("serial", "date", "orderNumber", "receiver", "address", "goods", "unit",
         "quantity", "unitPrice", "amount", "totalAmount", "businessType", "debtChange", "currentDebt"),
    ),
    "customers": (("admin.route.sales.customers", "admin.sales.customer.export"),
                  ("code", "name", "store", "contactPerson", "phone", "address",
                   "primaryMoney", "secondaryMoney", "status", "createdAt")),
    "suppliers": (("admin.route.purchase.suppliers", "admin.purchase.supplier.export"),
                  ("code", "name", "store", "contactPerson", "phone", "address",
                   "primaryMoney", "secondaryMoney", "status", "createdAt")),
    "purchase-inbound": (("admin.route.purchase.inbound", "admin.inventory.stock_inbound.export"),
                         ("documentNo", "type", "date", "supplier", "purchaseQuantity",
                          "inboundQuantity", "amount", "status")),
    "purchase-orders": (("admin.route.purchase.orders", "admin.purchase.order.export"),
                        ("documentNo", "type", "date", "store", "supplier", "plannedQuantity",
                         "estimatedAmount", "currentPayment", "paymentStatus", "status")),
    "supplier-payments": (("admin.route.finance.supplier_payments", "admin.finance.supplier_payment.export"),
                          ("documentDate", "documentNo", "store", "party", "partyCode", "amount",
                           "writeoff", "advance", "creator", "status", "method", "account", "remark")),
    "payment-history": (("admin.route.finance.payment_history", "admin.finance.payment_receipt.export"),
                        ("documentDate", "documentNo", "store", "party", "partyCode", "amount",
                         "discount", "writeoff", "advance", "creator", "status", "method", "account", "remark")),
    "receivables": (("admin.route.finance.receivables", "admin.finance.receivable.export"),
                    ("party", "partyCode", "store", "contact", "phone", "initialDebt",
                     "receivableIncrease", "debtRecovered", "discountAmount", "receivable")),
    "payables": (("admin.route.finance.payables", "admin.finance.payable.export"),
                 ("party", "partyCode", "store", "contact", "phone", "confirmedPayable",
                  "allocatedAmount", "prepaymentBalance", "creditBalance", "netSettlement", "payableBalance")),
    "employees": (("admin.employee.detail",),
                  ("name", "employeeNo", "username", "department", "position", "phone", "email",
                   "employmentStatus", "accountStatus", "hireDate", "gender", "nation", "birthDate",
                   "politicalStatus", "maritalStatus", "healthStatus", "nativePlace", "educationLevel",
                   "major", "graduationSchool", "graduationDate", "workYears", "idCard",
                   "currentAddress", "residentialAddress", "emergencyContact", "emergencyPhone")),
}


def normalize_settings(scope, value, published_templates=None):
    allowed = EXPORT_SCOPES[scope][1]
    source = value if isinstance(value, dict) else {}
    requested_order = source.get("columnOrder")
    had_requested_order = isinstance(requested_order, list) and bool(requested_order)
    requested_order = requested_order if isinstance(requested_order, list) else []
    order = []
    for key in requested_order:
        if isinstance(key, str) and key in allowed and key not in order:
            order.append(key)
    order.extend(key for key in allowed if key not in order)

    requested_hidden = source.get("hiddenKeys")
    requested_hidden = requested_hidden if isinstance(requested_hidden, list) else []
    hidden = list(dict.fromkeys(
        key for key in requested_hidden if isinstance(key, str) and key in allowed
    ))
    default_template_id = 0 if scope in ("sales-orders", "reconciliation") else None
    requested_template_id = source.get("templateId", default_template_id)
    if scope in ("sales-orders", "reconciliation") and not had_requested_order and requested_template_id == 0:
        default_template = next((item for item in (published_templates or []) if item["id"] == 0), None)
        if default_template:
            order = [key for key in default_template["columnOrder"] if key in allowed]
            hidden = [key for key in default_template["hiddenKeys"] if key in allowed]
    elif scope == "sales-orders" and not any(key in requested_order for key in ("amount", "totalAmount")):
        hidden.extend(key for key in ("amount", "totalAmount") if key not in hidden)
    if len(hidden) >= len(allowed):
        hidden.remove(order[-1])
    result = {"columnOrder": order, "hiddenKeys": hidden}
    if scope in ("sales-orders", "reconciliation"):
        template_ids = {item["id"] for item in (published_templates or [])}
        template_id = requested_template_id
        result["templateId"] = template_id if type(template_id) is int and template_id in template_ids else None
        selected = next((item for item in (published_templates or []) if item["id"] == result["templateId"]), None)
        result["templateLayout"] = selected.get("layout") if selected else None
    return result


def _scope_for_request(scope):
    if scope not in EXPORT_SCOPES:
        return None, (jsonify({"success": False, "message": "导出配置范围不存在"}), 404)
    permissions, _ = EXPORT_SCOPES[scope]
    if not all(permission_granted(code) for code in permissions):
        return None, (jsonify({"success": False, "message": "没有访问该页面导出配置的权限"}), 403)
    return scope, None


@export_settings_bp.route("/<scope>", methods=["GET"])
@require_admin_access
def get_export_settings(scope):
    scope, error = _scope_for_request(scope)
    if error:
        return error
    user = get_current_user()
    with get_db() as conn:
        row = conn.execute(
            "SELECT settings_json FROM user_export_settings WHERE user_id = ? AND scope = ?",
            (user["id"], scope),
        ).fetchone()
        templates = business_template_choices(conn, scope) if scope in ("sales-orders", "reconciliation") else []
    try:
        stored = json.loads(row["settings_json"]) if row else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        stored = {}
    return jsonify({
        "settings": normalize_settings(scope, stored, templates),
        "templates": templates,
    })


@export_settings_bp.route("/<scope>", methods=["PUT"])
@require_admin_access
def put_export_settings(scope):
    scope, error = _scope_for_request(scope)
    if error:
        return error
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("settings"), dict):
        return jsonify({"success": False, "message": "导出字段设置无效"}), 400
    user = get_current_user()
    with get_db() as conn:
        templates = business_template_choices(conn, scope) if scope in ("sales-orders", "reconciliation") else []
        settings = normalize_settings(scope, data["settings"], templates)
        conn.execute(
            """
            INSERT INTO user_export_settings (user_id, scope, settings_json, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, scope) DO UPDATE SET
                settings_json = excluded.settings_json,
                updated_at = excluded.updated_at
            """,
            (user["id"], scope, json.dumps(settings, ensure_ascii=False, separators=(",", ":"))),
        )
    return jsonify({"settings": settings})
