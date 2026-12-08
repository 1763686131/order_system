"""Account-scoped export field layouts for administrative pages."""

import json

from flask import Blueprint, jsonify, request

from utils.auth import get_current_user, permission_granted, require_admin_access
from utils.db import get_db


export_settings_bp = Blueprint("export_settings", __name__, url_prefix="/api/export-settings")

EXPORT_SCOPES = {
    "sales-orders": (
        ("admin.route.sales.orders", "admin.sales.order.export"),
        ("serial", "orderNumber", "date", "customer", "receiver", "phone", "address",
         "goods", "quantity", "unit", "unitPrice", "receivable", "received", "unreceived",
         "status", "remark"),
    ),
    "customers": (("admin.route.sales.customers",),
                  ("code", "name", "store", "contactPerson", "phone", "address",
                   "primaryMoney", "secondaryMoney", "status", "createdAt")),
    "suppliers": (("admin.route.purchase.suppliers",),
                  ("code", "name", "store", "contactPerson", "phone", "address",
                   "primaryMoney", "secondaryMoney", "status", "createdAt")),
    "purchase-inbound": (("admin.route.purchase.inbound",),
                         ("documentNo", "type", "date", "supplier", "purchaseQuantity",
                          "inboundQuantity", "amount", "status")),
    "purchase-orders": (("admin.route.purchase.orders",),
                        ("documentNo", "type", "date", "store", "supplier", "plannedQuantity",
                         "estimatedAmount", "currentPayment", "paymentStatus", "status")),
    "supplier-payments": (("admin.route.finance.supplier_payments",),
                          ("documentDate", "documentNo", "store", "party", "partyCode", "amount",
                           "writeoff", "advance", "creator", "status", "method", "account", "remark")),
    "payment-history": (("admin.route.finance.payment_history",),
                        ("documentDate", "documentNo", "store", "party", "partyCode", "amount",
                         "discount", "writeoff", "advance", "creator", "status", "method", "account", "remark")),
    "receivables": (("admin.route.finance.receivables",),
                    ("party", "partyCode", "store", "contact", "phone", "initialDebt",
                     "receivableIncrease", "debtRecovered", "discountAmount", "receivable")),
    "payables": (("admin.route.finance.payables",),
                 ("party", "partyCode", "store", "contact", "phone", "confirmedPayable",
                  "allocatedAmount", "prepaymentBalance", "creditBalance", "netSettlement", "payableBalance")),
    "employees": (("admin.employee.detail",),
                  ("name", "employeeNo", "username", "department", "position", "phone", "email",
                   "employmentStatus", "accountStatus", "hireDate", "gender", "nation", "birthDate",
                   "politicalStatus", "maritalStatus", "healthStatus", "nativePlace", "educationLevel",
                   "major", "graduationSchool", "graduationDate", "workYears", "idCard",
                   "currentAddress", "residentialAddress", "emergencyContact", "emergencyPhone")),
}


def normalize_settings(scope, value):
    allowed = EXPORT_SCOPES[scope][1]
    source = value if isinstance(value, dict) else {}
    requested_order = source.get("columnOrder")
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
    if len(hidden) >= len(allowed):
        hidden.remove(order[-1])
    return {"columnOrder": order, "hiddenKeys": hidden}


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
    try:
        stored = json.loads(row["settings_json"]) if row else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        stored = {}
    return jsonify({"settings": normalize_settings(scope, stored)})


@export_settings_bp.route("/<scope>", methods=["PUT"])
@require_admin_access
def put_export_settings(scope):
    scope, error = _scope_for_request(scope)
    if error:
        return error
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("settings"), dict):
        return jsonify({"success": False, "message": "导出字段设置无效"}), 400
    settings = normalize_settings(scope, data["settings"])
    user = get_current_user()
    with get_db() as conn:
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
