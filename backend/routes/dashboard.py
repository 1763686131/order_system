"""Permission-scoped inventory aggregates for the admin home page."""

import json
from datetime import datetime
from decimal import Decimal

from flask import Blueprint, jsonify

from routes.stock_inbounds import read_finished_inventory, read_stock_balances, stock_read_filters
from utils.access_scope import can_access_scope
from utils.auth import get_current_user, permission_granted, require_admin_permission
from utils.permission_catalog import ADMIN_ROUTE_PERMISSIONS, ADMIN_ROUTE_BRANCH_PERMISSIONS
from utils.supplier_ledger import scope_sql
from utils.db import get_db


dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/admin/dashboard")


@dashboard_bp.route("/inventory", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_PERMISSIONS["dashboard"])
def inventory_summary():
    inventory_permissions = ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]
    allowed_types = {
        product_type
        for product_type, permission in (
            ("finished-product", inventory_permissions["products"]),
            ("raw-material", inventory_permissions["materials"]),
        )
        if permission_granted(permission)
    }
    if not allowed_types:
        return jsonify({"success": False, "message": "当前账号没有库存读取权限"}), 403

    filters = stock_read_filters(active_only=True)
    balances = [row for row in read_stock_balances(**filters) if row['productType'] in allowed_types]
    amount = sum(
        (Decimal(str(row["inventoryAmount"])) for row in balances),
        Decimal("0"),
    )
    products_summary = None
    if "finished-product" in allowed_types:
        products = read_finished_inventory(balances=balances, **filters)
        enabled_products = [product for product in products if product['enabled']]
        products_summary = {
            "total": len(products),
            "enabled": len(enabled_products),
            "disabled": len(products) - len(enabled_products),
            "lowStock": sum(product['availableQuantity'] <= 0 or product['availableQuantity'] < product['minStock']
                            for product in enabled_products),
        }

    return jsonify({
        "success": True,
        "inventoryAmount": float(amount.quantize(Decimal("0.01"))),
        "productTypes": sorted(allowed_types),
        "products": products_summary,
        "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


@dashboard_bp.route("/purchase-todos", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_PERMISSIONS["dashboard"])
def purchase_todos():
    """Counts actionable purchase exceptions within the caller's visible scope."""
    purchase_permissions = ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]
    can_read_orders = permission_granted(purchase_permissions["orders"])
    can_read_inbound = permission_granted(purchase_permissions["inbound"])
    overdue_receipts = None
    pending_supplier = None
    today = datetime.now().strftime("%Y-%m-%d")
    user = get_current_user()

    with get_db() as conn:
        if can_read_orders and can_read_inbound:
            scoped, params = scope_sql(alias="po")
            rows = conn.execute(
                """SELECT po.id, po.store_id, po.short_closure
                   FROM purchase_orders AS po
                   WHERE po.expected_date <> '' AND po.expected_date < ?
                     AND po.status IN ('approved', 'partial')"""
                + scoped + " ORDER BY po.id",
                [today, *params],
            ).fetchall()
            overdue_receipts = 0
            for order in rows:
                try:
                    closure = json.loads(order["short_closure"] or "{}")
                except (TypeError, ValueError):
                    closure = {}
                if isinstance(closure, dict) and closure.get("status") in ("pending", "closed"):
                    continue

                item_rows = conn.execute(
                    """SELECT warehouse_id,
                              MAX(COALESCE(actual_purchase_qty, ordered_qty) - COALESCE(received_qty, 0), 0) AS remaining
                       FROM purchase_order_items WHERE order_id = ? GROUP BY warehouse_id""",
                    (order["id"],),
                ).fetchall()
                has_visible_remaining = any(
                    float(item["remaining"] or 0) > 0.0000001
                    and (item["warehouse_id"] is None
                         or can_access_scope(user, "warehouse", item["warehouse_id"]))
                    for item in item_rows
                )
                if has_visible_remaining:
                    overdue_receipts += 1

        if can_read_inbound:
            scoped, params = scope_sql(alias="inbound")
            rows = conn.execute(
                """SELECT inbound.id, inbound.store_id, inbound.warehouse_id
                   FROM stock_inbounds AS inbound
                   WHERE inbound.document_source = 'other'
                     AND inbound.purchase_order_id IS NULL
                     AND inbound.settlement_type = 'pending_supplier'
                     AND inbound.procurement_audited_at IS NULL
                     AND inbound.status IN ('reviewed', 'posted')"""
                + scoped + " ORDER BY inbound.id",
                params,
            ).fetchall()
            pending_supplier = 0
            for inbound in rows:
                item_rows = conn.execute(
                    """SELECT warehouse_id, supplier_id, supplier_assignment_status, unit_price
                       FROM stock_inbound_items WHERE inbound_id = ?""",
                    (inbound["id"],),
                ).fetchall()
                has_visible_pending_item = any(
                    (item["warehouse_id"] is None
                     or can_access_scope(user, "warehouse", item["warehouse_id"]))
                    and (item["supplier_assignment_status"] != "confirmed"
                         or item["supplier_id"] is None
                         or item["unit_price"] is None)
                    for item in item_rows
                )
                if has_visible_pending_item:
                    pending_supplier += 1

    return jsonify({
        "success": True,
        "overdueReceipts": overdue_receipts,
        "pendingSupplier": pending_supplier,
        "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
