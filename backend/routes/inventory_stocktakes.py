"""Single-warehouse stocktake drafts and auditable inventory adjustments."""

import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, request

from utils.access_scope import can_access_scope
from utils.auth import current_identity, get_current_user, require_admin_permission
from utils.db import get_db
from utils.permission_catalog import (
ADMIN_AUDIT_NOTIFICATION_PERMISSIONS,
    ADMIN_ROUTE_BRANCH_PERMISSIONS,
)


inventory_stocktakes_bp = Blueprint("inventory_stocktakes", __name__, url_prefix="/api")
_EPSILON = Decimal("0.0000001")


class StocktakeError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _ensure_schema(conn):
    """Create stocktake storage lazily so existing installations upgrade safely."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory_stocktakes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_no TEXT NOT NULL UNIQUE,
            store_id INTEGER NOT NULL,
            warehouse_id INTEGER NOT NULL,
            document_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'audited')),
            version INTEGER NOT NULL DEFAULT 1,
            remark TEXT NOT NULL DEFAULT '',
            created_by TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            audited_by TEXT,
            audited_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory_stocktake_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            stocktake_id INTEGER NOT NULL REFERENCES inventory_stocktakes(id) ON DELETE CASCADE,
            product_type TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            variant_id INTEGER NOT NULL DEFAULT 0,
            bin_code TEXT NOT NULL DEFAULT '',
            batch_no TEXT NOT NULL DEFAULT '',
            snapshot_quantity REAL NOT NULL DEFAULT 0,
            snapshot_movement_id INTEGER NOT NULL DEFAULT 0,
            counted_quantity REAL,
            counted_movement_id INTEGER,
            counted_at TEXT,
            expected_at_count REAL,
            applied_difference REAL,
            UNIQUE(stocktake_id, product_type, product_id, variant_id, bin_code, batch_no)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_inventory_stocktakes_scope_date "
        "ON inventory_stocktakes(store_id, warehouse_id, document_date DESC, id DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_stocktake_items_stocktake "
        "ON inventory_stocktake_items(stocktake_id, id)"
    )


def _number(value, field):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise StocktakeError(f"{field}必须是有效数字")
    if not number.is_finite() or number < 0:
        raise StocktakeError(f"{field}必须是大于或等于零的有限数字")
    return number.quantize(_EPSILON)


def _positive_id(value, field):
    try:
        result = int(value)
    except (TypeError, ValueError):
        result = 0
    if result <= 0:
        raise StocktakeError(f"请选择有效的{field}")
    return result


def _check_scope(user, store_id, warehouse_id):
    if not can_access_scope(user, "store", store_id) or not can_access_scope(user, "warehouse", warehouse_id):
        raise StocktakeError("无权操作该门店或仓库", 403)


def _warehouse(conn, store_id, warehouse_id):
    row = conn.execute(
        """
        SELECT w.id, w.store_id, w.status AS warehouse_status, s.status AS store_status
        FROM warehouses w JOIN stores s ON s.id = w.store_id
        WHERE w.id = ?
        """,
        (warehouse_id,),
    ).fetchone()
    if row is None or int(row["store_id"]) != store_id:
        raise StocktakeError("所选仓库不属于该门店", 400)
    if row["warehouse_status"] != "active" or row["store_status"] != "active":
        raise StocktakeError("只能对启用中的门店和仓库创建盘点", 400)
    return row


def _stocktake_row(conn, stocktake_id):
    row = conn.execute(
        "SELECT * FROM inventory_stocktakes WHERE id = ?", (stocktake_id,)
    ).fetchone()
    if row is None:
        raise StocktakeError("盘点单不存在", 404)
    _check_scope(get_current_user(), row["store_id"], row["warehouse_id"])
    return row


def _movement_delta(conn, item, end_id, document):
    row = conn.execute(
        """
        SELECT COALESCE(SUM(CASE movement_type WHEN 'in' THEN quantity WHEN 'out' THEN -quantity ELSE 0 END), 0)
        FROM stock_movements
        WHERE id > ? AND id <= ?
          AND product_type = ? AND product_id = ? AND variant_id = ?
          AND warehouse_id = ? AND store_id = ? AND bin_code = ? AND batch_no = ?
        """,
        (
            item["snapshot_movement_id"], end_id,
            item["product_type"], item["product_id"], item["variant_id"],
            document["warehouse_id"], document["store_id"], item["bin_code"], item["batch_no"],
        ),
    ).fetchone()[0]
    return Decimal(str(row or 0))


def _serialize_item(conn, item, document):
    product_table = "products" if item["product_type"] == "finished-product" else "raw_material_products"
    product = conn.execute(
        f"""
        SELECT product.name, product.code, product.attribute_combinations, unit.name AS unit_name
        FROM {product_table} AS product
        LEFT JOIN units AS unit ON unit.id = product.unit_id
        WHERE product.id = ?
        """,
        (item["product_id"],),
    ).fetchone()
    variant_name = ""
    if product and item["variant_id"]:
        try:
            variants = json.loads(product["attribute_combinations"] or "[]")
        except (TypeError, ValueError):
            variants = []
        if isinstance(variants, list):
            variant_name = next((str(variant.get("name") or "") for variant in variants
                                 if isinstance(variant, dict)
                                 and str(variant.get("id")) == str(item["variant_id"])), "")
    expected_at_count = item["expected_at_count"]
    difference = None
    if item["counted_quantity"] is not None:
        expected = (
            Decimal(str(item["snapshot_quantity"]))
            + _movement_delta(conn, item, item["counted_movement_id"], document)
            if expected_at_count is None else Decimal(str(expected_at_count))
        )
        difference = float(Decimal(str(item["counted_quantity"])) - expected)
        expected_at_count = float(expected)
    return {
        "id": item["id"],
        "productType": item["product_type"],
        "productId": item["product_id"],
        "productName": product["name"] if product else f"商品#{item['product_id']}",
        "productCode": (product["code"] or "") if product else "",
        "variantName": variant_name,
        "unit": (product["unit_name"] or "") if product else "",
        "variantId": item["variant_id"],
        "warehouseId": document["warehouse_id"],
        "storeId": document["store_id"],
        "binCode": item["bin_code"],
        "batchNo": item["batch_no"],
        "snapshotQuantity": float(item["snapshot_quantity"]),
        "expectedAtCount": expected_at_count,
        "countedQuantity": None if item["counted_quantity"] is None else float(item["counted_quantity"]),
        "difference": difference,
        "countedAt": item["counted_at"],
        "appliedDifference": None if item["applied_difference"] is None else float(item["applied_difference"]),
    }


def _serialize(conn, row, include_items=True):
    document = {
        "id": row["id"],
        "documentNo": row["document_no"],
        "storeId": row["store_id"],
        "warehouseId": row["warehouse_id"],
        "documentDate": row["document_date"],
        "snapshotAt": row["created_at"],
        "status": row["status"],
        "version": row["version"],
        "remark": row["remark"] or "",
        "createdBy": row["created_by"] or "",
        "createdAt": row["created_at"],
        "auditedBy": row["audited_by"] or "",
        "auditedAt": row["audited_at"],
    }
    if include_items:
        items = conn.execute(
            "SELECT * FROM inventory_stocktake_items WHERE stocktake_id = ? ORDER BY id",
            (row["id"],),
        ).fetchall()
        document["items"] = [_serialize_item(conn, item, row) for item in items]
    return document


@inventory_stocktakes_bp.route("/inventory-stocktakes", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
def list_stocktakes():
    with get_db() as conn:
        _ensure_schema(conn)
        user = get_current_user()
        rows = conn.execute(
            "SELECT * FROM inventory_stocktakes ORDER BY document_date DESC, id DESC LIMIT 200"
        ).fetchall()
        result = [
            _serialize(conn, row, include_items=False)
            for row in rows
            if can_access_scope(user, "store", row["store_id"])
            and can_access_scope(user, "warehouse", row["warehouse_id"])
        ]
        return jsonify({"success": True, "items": result})


@inventory_stocktakes_bp.route("/inventory-stocktakes", methods=["POST"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
def create_stocktake():
    data = request.get_json(silent=True) or {}
    try:
        store_id = _positive_id(data.get("storeId"), "门店")
        warehouse_id = _positive_id(data.get("warehouseId"), "仓库")
        document_date = str(data.get("documentDate") or date.today().isoformat()).strip()
        try:
            datetime.strptime(document_date, "%Y-%m-%d")
        except ValueError:
            raise StocktakeError("盘点日期格式必须为 YYYY-MM-DD")
        remark = str(data.get("remark") or "").strip()[:500]
        user = get_current_user()
        _check_scope(user, store_id, warehouse_id)
        with get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            _warehouse(conn, store_id, warehouse_id)
            pending = conn.execute(
                "SELECT 1 FROM inventory_stocktakes WHERE store_id = ? AND warehouse_id = ? AND status = 'draft' LIMIT 1",
                (store_id, warehouse_id),
            ).fetchone()
            if pending:
                raise StocktakeError("该仓库已有未完成盘点单，请先处理后再创建", 409)
            highwater = conn.execute("SELECT COALESCE(MAX(id), 0) FROM stock_movements").fetchone()[0]
            now = _now()
            cursor = conn.execute(
                """
                INSERT INTO inventory_stocktakes (
                    document_no, store_id, warehouse_id, document_date, status,
                    version, remark, created_by, created_at
                ) VALUES ('PENDING', ?, ?, ?, 'draft', 1, ?, ?, ?)
                """,
                (store_id, warehouse_id, document_date, remark, current_identity(), now),
            )
            stocktake_id = cursor.lastrowid
            document_no = f"PD{document_date.replace('-', '')}-{stocktake_id:06d}"
            conn.execute(
                "UPDATE inventory_stocktakes SET document_no = ? WHERE id = ?",
                (document_no, stocktake_id),
            )
            conn.execute(
                """
                INSERT INTO inventory_stocktake_items (
                    stocktake_id, product_type, product_id, variant_id, bin_code,
                    batch_no, snapshot_quantity, snapshot_movement_id
                )
                SELECT ?, product_type, product_id, variant_id, bin_code, batch_no,
                       quantity, ?
                FROM stock_balances
                WHERE store_id = ? AND warehouse_id = ?
                ORDER BY product_type, product_id, variant_id, bin_code, batch_no
                """,
                (stocktake_id, highwater, store_id, warehouse_id),
            )
            row = conn.execute(
                "SELECT * FROM inventory_stocktakes WHERE id = ?", (stocktake_id,)
            ).fetchone()
            return jsonify({"success": True, "stocktake": _serialize(conn, row)}), 201
    except StocktakeError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except Exception as exc:
        return jsonify({"success": False, "message": "创建盘点单失败", "detail": str(exc)}), 500


@inventory_stocktakes_bp.route("/inventory-stocktakes/<int:stocktake_id>", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
def get_stocktake(stocktake_id):
    try:
        with get_db() as conn:
            _ensure_schema(conn)
            row = _stocktake_row(conn, stocktake_id)
            return jsonify({"success": True, "stocktake": _serialize(conn, row)})
    except StocktakeError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status


@inventory_stocktakes_bp.route("/inventory-stocktakes/<int:stocktake_id>/items", methods=["PUT"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
def save_stocktake_counts(stocktake_id):
    data = request.get_json(silent=True) or {}
    items = data.get("items")
    if not isinstance(items, list) or not items:
        return jsonify({"success": False, "message": "请提供要录入的盘点明细"}), 400
    try:
        with get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            row = _stocktake_row(conn, stocktake_id)
            if row["status"] != "draft":
                raise StocktakeError("已审核盘点单不能修改", 409)
            version = data.get("version")
            if version is not None and int(version) != int(row["version"]):
                raise StocktakeError("盘点单已被其他人修改，请刷新后重试", 409)
            highwater = conn.execute("SELECT COALESCE(MAX(id), 0) FROM stock_movements").fetchone()[0]
            now = _now()
            seen = set()
            for entry in items:
                if not isinstance(entry, dict):
                    raise StocktakeError("盘点明细格式不正确")
                try:
                    item_id = int(entry.get("itemId", entry.get("id")))
                except (TypeError, ValueError):
                    item_id = 0
                if item_id <= 0 or item_id in seen:
                    raise StocktakeError("盘点明细编号无效或重复")
                seen.add(item_id)
                quantity = _number(entry.get("countedQuantity"), "实盘数量")
                cursor = conn.execute(
                    """
                    UPDATE inventory_stocktake_items
                    SET counted_quantity = ?, counted_movement_id = ?, counted_at = ?
                    WHERE id = ? AND stocktake_id = ?
                    """,
                    (float(quantity), highwater, now, item_id, stocktake_id),
                )
                if cursor.rowcount != 1:
                    raise StocktakeError("盘点明细不存在或不属于该盘点单", 404)
            conn.execute(
                "UPDATE inventory_stocktakes SET version = version + 1 WHERE id = ?",
                (stocktake_id,),
            )
            updated = conn.execute(
                "SELECT * FROM inventory_stocktakes WHERE id = ?", (stocktake_id,)
            ).fetchone()
            return jsonify({"success": True, "stocktake": _serialize(conn, updated)})
    except StocktakeError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except Exception as exc:
        return jsonify({"success": False, "message": "保存盘点数量失败", "detail": str(exc)}), 500


def _apply_stocktake(conn, document, item_rows):
    now = _now()
    for item in item_rows:
        expected = Decimal(str(item["snapshot_quantity"])) + _movement_delta(
            conn, item, item["counted_movement_id"], document
        )
        difference = Decimal(str(item["counted_quantity"])) - expected
        difference = difference.quantize(_EPSILON)
        conn.execute(
            "UPDATE inventory_stocktake_items SET expected_at_count = ?, applied_difference = ? WHERE id = ?",
            (float(expected), float(difference), item["id"]),
        )
        if abs(difference) < _EPSILON:
            continue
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
                item["product_type"], item["product_id"], item["variant_id"],
                document["warehouse_id"], document["store_id"], item["bin_code"],
                item["batch_no"], float(difference), now,
            ),
        )
        movement_type = "in" if difference > 0 else "out"
        conn.execute(
            """
            INSERT INTO stock_movements (
                movement_type, receipt_type, source_type, source_document_id,
                source_document_no, source_item_id, product_type, product_id,
                variant_id, warehouse_id, store_id, bin_code, batch_no,
                quantity, unit_price, tax_rate, total_amount, created_at
            ) VALUES (?, ?, 'stocktake', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?)
            """,
            (
                movement_type, item["product_type"], document["id"], document["document_no"],
                item["id"], item["product_type"], item["product_id"], item["variant_id"],
                document["warehouse_id"], document["store_id"], item["bin_code"],
                item["batch_no"], float(abs(difference)), now,
            ),
        )
        if item["product_type"] == "finished-product":
            conn.execute(
                """
                INSERT INTO inventory (product_id, stock, min_stock, max_stock, updated_at)
                VALUES (?, ?, 0, 0, ?)
                ON CONFLICT(product_id) DO UPDATE SET
                    stock = COALESCE(inventory.stock, 0) + excluded.stock,
                    updated_at = excluded.updated_at
                """,
                (item["product_id"], float(difference), now),
            )


@inventory_stocktakes_bp.route("/inventory-stocktakes/<int:stocktake_id>/audit", methods=["POST"])
@require_admin_permission(ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["stock_inbound"])
def audit_stocktake(stocktake_id):
    data = request.get_json(silent=True) or {}
    try:
        with get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            document = _stocktake_row(conn, stocktake_id)
            if document["status"] == "audited":
                return jsonify({"success": True, "message": "盘点单已审核", "stocktake": _serialize(conn, document)})
            version = data.get("version")
            if version is not None and int(version) != int(document["version"]):
                raise StocktakeError("盘点单已被其他人修改，请刷新后重试", 409)
            items = conn.execute(
                "SELECT * FROM inventory_stocktake_items WHERE stocktake_id = ? ORDER BY id",
                (stocktake_id,),
            ).fetchall()
            if any(item["counted_quantity"] is None or item["counted_movement_id"] is None for item in items):
                raise StocktakeError("请先录入全部明细的实盘数量", 409)
            _apply_stocktake(conn, document, items)
            now = _now()
            conn.execute(
                """
                UPDATE inventory_stocktakes SET status = 'audited', version = version + 1,
                    audited_by = ?, audited_at = ? WHERE id = ? AND status = 'draft'
                """,
                (current_identity(), now, stocktake_id),
            )
            updated = conn.execute(
                "SELECT * FROM inventory_stocktakes WHERE id = ?", (stocktake_id,)
            ).fetchone()
            return jsonify({"success": True, "message": "盘点审核成功，差异已调整", "stocktake": _serialize(conn, updated)})
    except StocktakeError as exc:
        return jsonify({"success": False, "message": str(exc)}), exc.status
    except Exception as exc:
        return jsonify({"success": False, "message": "盘点审核失败", "detail": str(exc)}), 500
