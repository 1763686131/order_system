"""Permission-scoped inventory aggregates for the admin home page."""

from datetime import datetime
from decimal import Decimal

from flask import Blueprint, jsonify

from routes.stock_inbounds import read_finished_inventory, read_stock_balances, stock_read_filters
from utils.auth import permission_granted, require_admin_permission
from utils.permission_catalog import ADMIN_ROUTE_PERMISSIONS, ADMIN_ROUTE_BRANCH_PERMISSIONS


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
