"""Same-store warehouse-to-warehouse inventory transfers."""

import json
import sqlite3
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, request

from utils.access_scope import accessible_scope_ids, can_access_scope
from utils.auth import get_current_user, require_admin_permission
from utils.db import get_db
from utils.document_numbers import DocumentNumberError, configured_document_number
from utils.permission_catalog import ADMIN_ROUTE_BRANCH_PERMISSIONS
from utils.store_visibility import store_visibility_sql
from utils.system_settings import attribute_stock_merged


warehouse_transfers_bp = Blueprint("warehouse_transfers", __name__, url_prefix="/api")
TRANSFER_SOURCE = "warehouse_transfer"
EPSILON = Decimal("0.0000001")


class _TransferStockModeChanged(ValueError):
    def __init__(self, merged):
        super().__init__("属性库存口径已变更，请刷新商品后按当前口径重新录入。")
        self.merged = merged


def _ensure_schema(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS warehouse_transfers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_no TEXT NOT NULL UNIQUE,
            store_id INTEGER NOT NULL,
            source_warehouse_id INTEGER NOT NULL,
            destination_warehouse_id INTEGER NOT NULL,
            document_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'posted',
            remark TEXT NOT NULL DEFAULT '',
            created_by TEXT NOT NULL DEFAULT '',
            request_key TEXT UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK (source_warehouse_id <> destination_warehouse_id),
            CHECK (status IN ('posted', 'cancelled'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS warehouse_transfer_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transfer_id INTEGER NOT NULL REFERENCES warehouse_transfers(id) ON DELETE CASCADE,
            line_no INTEGER NOT NULL,
            product_type TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            variant_id INTEGER NOT NULL DEFAULT 0,
            selected_variant_id INTEGER,
            selected_variant_name TEXT,
            bin_code TEXT NOT NULL DEFAULT '',
            batch_no TEXT NOT NULL DEFAULT '',
            quantity REAL NOT NULL CHECK (quantity > 0),
            unit_price REAL NOT NULL DEFAULT 0,
            remark TEXT NOT NULL DEFAULT '',
            UNIQUE (transfer_id, line_no)
        )
        """
    )
    columns = {column["name"] for column in conn.execute("PRAGMA table_info(warehouse_transfer_items)")}
    for name, definition in (
        ("selected_variant_id", "INTEGER"),
        ("selected_variant_name", "TEXT"),
        ("remark", "TEXT NOT NULL DEFAULT ''"),
    ):
        if name in columns:
            continue
        try:
            conn.execute(f"ALTER TABLE warehouse_transfer_items ADD COLUMN {name} {definition}")
        except sqlite3.OperationalError as exc:
            if "duplicate column name" not in str(exc).lower():
                raise
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_warehouse_transfers_scope "
        "ON warehouse_transfers(store_id, document_date DESC, id DESC)"
    )


def _clean_text(value, limit):
    return "".join(character for character in str(value or "") if ord(character) >= 32).strip()[:limit]


def _positive_id(value, label):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = 0
    if parsed <= 0:
        raise ValueError(f"请选择有效的{label}")
    return parsed


def _positive_quantity(value):
    try:
        quantity = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("调拨数量必须是有效数字")
    if not quantity.is_finite() or quantity <= 0:
        raise ValueError("调拨数量必须大于 0")
    quantity = quantity.quantize(EPSILON)
    if not quantity:
        raise ValueError("调拨数量必须大于 0")
    return quantity


def _parse_date(value):
    text = str(value or date.today().isoformat()).strip()
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise ValueError("单据日期格式应为 YYYY-MM-DD")


def _variant_map(raw):
    try:
        variants = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return {}
    if not isinstance(variants, list):
        return {}
    result = {}
    for variant in variants:
        if not isinstance(variant, dict):
            continue
        try:
            variant_id = int(str(variant.get("id")))
        except (TypeError, ValueError):
            continue
        if variant_id > 0:
            result[variant_id] = str(variant.get("name") or "")
    return result


def _warehouse_category_names(conn, warehouse_id):
    row = conn.execute("SELECT categories FROM warehouses WHERE id = ?", (warehouse_id,)).fetchone()
    if row is None:
        return {}
    try:
        categories = json.loads(row["categories"] or "[]")
    except (TypeError, ValueError):
        categories = []
    if not isinstance(categories, list):
        return {}
    return {
        str(category.get("id")): str(category.get("name") or "")
        for category in categories
        if isinstance(category, dict) and category.get("id") is not None
    }


def _product_category_name(row, warehouse_id, category_names):
    try:
        assignments = json.loads(row["warehouse_categories"] or "{}")
    except (TypeError, ValueError):
        assignments = {}
    category_ids = assignments.get(str(warehouse_id), []) if isinstance(assignments, dict) else []
    if not isinstance(category_ids, list) or not category_ids:
        primary_warehouse = row["product_warehouse_id"]
        category_ids = [row["category_id"]] if primary_warehouse in (None, warehouse_id) else []
    return "、".join(dict.fromkeys(
        category_names[str(identifier)]
        for identifier in category_ids
        if category_names.get(str(identifier), "")
    ))


def _product_fields(row, warehouse_id, category_names, variant_name):
    product_code = row["product_code"] or ""
    return {
        "productType": row["product_type"],
        "productId": row["product_id"],
        "productName": row["product_name"] or f"商品 #{row['product_id']}",
        "productCode": product_code,
        "modelCode": product_code,
        "specification": row["specification"] or "",
        "unit": row["unit_name"] or "",
        "variantId": row["variant_id"] or 0,
        "variantName": variant_name,
        "attributeSpecification": variant_name,
        "categoryName": _product_category_name(row, warehouse_id, category_names),
        "binCode": row["bin_code"] or "",
        "batchNo": row["batch_no"] or "",
        "quantity": round(float(row["quantity"] or 0), 7),
    }


def _serialize(conn, row, include_items=True):
    item = dict(row)
    result = {
        "id": item["id"],
        "documentNo": item["document_no"],
        "storeId": item["store_id"],
        "sourceWarehouseId": item["source_warehouse_id"],
        "destinationWarehouseId": item["destination_warehouse_id"],
        "documentDate": item["document_date"],
        "status": item["status"],
        "remark": item["remark"] or "",
        "createdBy": item["created_by"] or "",
        "createdAt": item["created_at"] or "",
    }
    if include_items:
        rows = conn.execute(
            """
            SELECT line.*, COALESCE(product.name, material.name, '') AS product_name,
                   COALESCE(product.code, material.code, '') AS product_code,
                   COALESCE(product.specification, material.specification, '') AS specification,
                   COALESCE(product_unit.name, material_unit.name, '') AS unit_name,
                   COALESCE(product.attribute_combinations, material.attribute_combinations, '[]') AS attribute_combinations,
                   COALESCE(product.category, material.category) AS category_id,
                   COALESCE(product.warehouse_categories, material.warehouse_categories, '{}') AS warehouse_categories,
                   COALESCE(product.warehouse_id, material.warehouse_id) AS product_warehouse_id
            FROM warehouse_transfer_items AS line
            LEFT JOIN products AS product
              ON line.product_type = 'finished-product' AND product.id = line.product_id
            LEFT JOIN units AS product_unit ON product_unit.id = product.unit_id
            LEFT JOIN raw_material_products AS material
              ON line.product_type = 'raw-material' AND material.id = line.product_id
            LEFT JOIN units AS material_unit ON material_unit.id = material.unit_id
            WHERE line.transfer_id = ? ORDER BY line.line_no, line.id
            """,
            (item["id"],),
        ).fetchall()
        category_names = _warehouse_category_names(conn, item["source_warehouse_id"])
        result["items"] = [
            _serialize_transfer_line(line, category_names, item["source_warehouse_id"])
            for line in rows
        ]
    return result


def _serialize_transfer_line(line, category_names, warehouse_id):
    variant_id = line["selected_variant_id"]
    variant_name = line["selected_variant_name"]
    if variant_id is None:
        variant_id = line["variant_id"] or 0
        variant_name = _variant_map(line["attribute_combinations"]).get(variant_id, "")
    return {
        "id": line["id"],
        "lineNo": line["line_no"],
        **_product_fields(line, warehouse_id, category_names, variant_name or ""),
        "selectedVariantId": variant_id,
        "unitPrice": round(float(line["unit_price"] or 0), 6),
        "remark": line["remark"] or "",
    }


def _check_selected_attribute(value, variant_id, line_no):
    if value is None:
        return
    try:
        submitted_variant_id = int(str(value))
    except (TypeError, ValueError):
        raise ValueError(f"第 {line_no} 行请选择有效的属性规格")
    if submitted_variant_id != variant_id:
        raise ValueError(f"第 {line_no} 行属性规格与调出库存不一致，请重新选择")


def _visible(row, user):
    return can_access_scope(user, "store", row["store_id"]) and can_access_scope(
        user, "warehouse", row["source_warehouse_id"]
    ) and can_access_scope(user, "warehouse", row["destination_warehouse_id"])


def _source_unit_price(conn, balance_id):
    row = conn.execute(
        """
        SELECT COALESCE(SUM(quantity * COALESCE(unit_price, 0)) / NULLIF(SUM(quantity), 0), 0)
        FROM stock_movements
        WHERE movement_type = 'in' AND source_type <> 'sales_shipment_reversal'
          AND product_type = (SELECT product_type FROM stock_balances WHERE id = ?)
          AND product_id = (SELECT product_id FROM stock_balances WHERE id = ?)
          AND COALESCE(variant_id, 0) = (SELECT COALESCE(variant_id, 0) FROM stock_balances WHERE id = ?)
          AND warehouse_id = (SELECT warehouse_id FROM stock_balances WHERE id = ?)
          AND store_id = (SELECT store_id FROM stock_balances WHERE id = ?)
          AND COALESCE(bin_code, '') = (SELECT COALESCE(bin_code, '') FROM stock_balances WHERE id = ?)
          AND COALESCE(batch_no, '') = (SELECT COALESCE(batch_no, '') FROM stock_balances WHERE id = ?)
        """,
        (balance_id,) * 7,
    ).fetchone()[0]
    return float(row or 0)


def _check_finished_reservations(conn, location, transfer_quantity, *, merged):
    product_type, product_id, variant_id, store_id, warehouse_id = location
    if product_type != "finished-product":
        return
    stock = conn.execute(
        """
        SELECT COALESCE(SUM(quantity), 0) FROM stock_balances
        WHERE product_type = ? AND product_id = ? AND (? OR variant_id = ?)
          AND store_id = ? AND warehouse_id = ?
        """,
        (product_type, product_id, int(merged), variant_id, store_id, warehouse_id),
    ).fetchone()[0]
    reserved = conn.execute(
        """
        SELECT COALESCE(SUM(quantity), 0) FROM sales_stock_reservations
        WHERE product_id = ? AND (? OR variant_id = ?)
          AND store_id = ? AND warehouse_id = ?
        """,
        (product_id, int(merged), variant_id, store_id, warehouse_id),
    ).fetchone()[0]
    if Decimal(str(stock or 0)) - transfer_quantity < Decimal(str(reserved or 0)) - EPSILON:
        raise ValueError("调出后会影响该仓库的销售预占，请减少调拨数量")


def _stock_mode(conn, data):
    merged = attribute_stock_merged(conn)
    if "attributeStockMerged" in data:
        submitted = data["attributeStockMerged"]
        if not isinstance(submitted, bool):
            raise ValueError("属性库存口径格式不正确")
        if submitted != merged:
            raise _TransferStockModeChanged(merged)
    return merged


def _lot_key(row, merged):
    return (
        row["product_type"], row["product_id"], 0 if merged else row["variant_id"],
        row["store_id"], row["warehouse_id"], row["bin_code"], row["batch_no"],
    )


def _lot_rows(conn, lot):
    product_type, product_id, _, store_id, warehouse_id, bin_code, batch_no = lot
    return conn.execute(
        """
        SELECT * FROM stock_balances
        WHERE product_type = ? AND product_id = ? AND store_id = ? AND warehouse_id = ?
          AND bin_code = ? AND batch_no = ?
        ORDER BY id
        """,
        (product_type, product_id, store_id, warehouse_id, bin_code, batch_no),
    ).fetchall()


def _prepare_transfer_lines(conn, items, store_id, warehouse_id, *, merged):
    lots_by_id, rows_by_lot = {}, {}
    requested_by_lot = defaultdict(Decimal)
    normalized = []
    for index, raw in enumerate(items, 1):
        if not isinstance(raw, dict):
            raise ValueError(f"第 {index} 行调拨明细无效")
        balance_id = _positive_id(raw.get("balanceId"), f"第 {index} 行库存")
        quantity = _positive_quantity(raw.get("quantity"))
        if balance_id not in lots_by_id:
            row = conn.execute("SELECT * FROM stock_balances WHERE id = ?", (balance_id,)).fetchone()
            if not row or row["warehouse_id"] != warehouse_id or row["store_id"] != store_id:
                raise ValueError("库存明细已变化或不属于当前调出仓库，请刷新后重试")
            lot = _lot_key(row, merged)
            if lot not in rows_by_lot:
                rows_by_lot[lot] = _lot_rows(conn, lot) if merged else [row]
            lots_by_id[balance_id] = lot
        lot = lots_by_id[balance_id]
        _check_selected_attribute(raw.get("selectedVariantId"), lot[2], index)
        requested_by_lot[lot] += quantity
        normalized.append((lot, quantity, _clean_text(raw.get("remark"), 500)))

    balances_remaining, lots_remaining = {}, {}
    requested_by_location = defaultdict(Decimal)
    for lot, rows in rows_by_lot.items():
        for row in rows:
            balances_remaining[row["id"]] = Decimal(str(row["quantity"]))
        # A negative legacy variant is part of the shared lot's ledger balance.
        lot_quantity = sum(balances_remaining[row["id"]] for row in rows)
        requested = requested_by_lot[lot]
        if lot_quantity.quantize(EPSILON) < requested:
            raise ValueError("调拨数量超过调出仓当前库存，请刷新库存后重试")
        lots_remaining[lot] = lot_quantity
        requested_by_location[lot[:5]] += min(requested, lot_quantity)
    for location, quantity in requested_by_location.items():
        _check_finished_reservations(conn, location, quantity, merged=merged)

    prices = {}
    lines = []
    for lot, requested, remark in normalized:
        # Match the picker precision for validation but cap the movement at the real
        # on-hand quantity when its SQLite representation rounded up on display.
        quantity = min(requested, lots_remaining[lot])
        lots_remaining[lot] -= quantity
        remaining = quantity
        allocations = []
        # Only positive physical rows can be moved. Keep their original variant,
        # batch and bin in both warehouses so a later mode switch retains provenance.
        for row in rows_by_lot[lot]:
            if remaining <= 0:
                break
            balance_id = row["id"]
            allocated = min(balances_remaining[balance_id], remaining)
            if allocated <= 0:
                continue
            if balance_id not in prices:
                prices[balance_id] = _source_unit_price(conn, balance_id)
            allocations.append((row, allocated, prices[balance_id]))
            balances_remaining[balance_id] -= allocated
            remaining -= allocated
        lines.append((lot, quantity, remark, allocations))
    return lines


def _post_transfer_allocation(conn, row, quantity, unit_price, destination_id, transfer_id, document_no, item_id, now):
    product_type, product_id, variant_id, store_id, source_id, bin_code, batch_no = _lot_key(row, False)
    conn.execute(
        "UPDATE stock_balances SET quantity = quantity - ?, updated_at = ? WHERE id = ?",
        (float(quantity), now, row["id"]),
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
        (product_type, product_id, variant_id, destination_id, store_id, bin_code, batch_no, float(quantity), now),
    )
    for movement_type, warehouse_id in (("out", source_id), ("in", destination_id)):
        conn.execute(
            """
            INSERT INTO stock_movements (
                movement_type, receipt_type, source_type, source_document_id,
                source_document_no, source_item_id, product_type, product_id,
                variant_id, warehouse_id, store_id, bin_code, batch_no,
                quantity, unit_price, tax_rate, total_amount, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
            """,
            (
                movement_type, product_type, TRANSFER_SOURCE, transfer_id, document_no,
                item_id, product_type, product_id, variant_id, warehouse_id, store_id,
                bin_code, batch_no, float(quantity), unit_price,
                round(float(quantity) * unit_price, 2), now,
            ),
        )


def _create_transfer(conn, user, data):
    _ensure_schema(conn)
    store_id = _positive_id(data.get("storeId"), "门店")
    source_id = _positive_id(data.get("sourceWarehouseId"), "调出仓库")
    destination_id = _positive_id(data.get("destinationWarehouseId"), "调入仓库")
    if source_id == destination_id:
        raise ValueError("调出仓库和调入仓库不能相同")
    document_date = _parse_date(data.get("documentDate"))
    request_key = _clean_text(data.get("requestKey"), 100)
    if not request_key:
        raise ValueError("缺少请求标识，请刷新后重试")
    items = data.get("items")
    if not isinstance(items, list) or not items or len(items) > 300:
        raise ValueError("请至少选择一条调拨明细，单次最多 300 行")

    existing = conn.execute(
        "SELECT * FROM warehouse_transfers WHERE request_key = ?", (request_key,)
    ).fetchone()
    if existing:
        if not _visible(existing, user):
            raise PermissionError("无权查看该调拨单")
        return _serialize(conn, existing), False

    warehouses = conn.execute(
        "SELECT id, store_id, status FROM warehouses WHERE id IN (?, ?)",
        (source_id, destination_id),
    ).fetchall()
    by_id = {row["id"]: row for row in warehouses}
    if len(by_id) != 2 or any(row["store_id"] != store_id for row in warehouses):
        raise ValueError("首版仅支持同一门店内的跨仓调拨")
    if any(row["status"] != "active" for row in warehouses):
        raise ValueError("调拨仓库必须处于启用状态")
    if not can_access_scope(user, "store", store_id):
        raise PermissionError("无权操作该门店")
    if not can_access_scope(user, "warehouse", source_id) or not can_access_scope(user, "warehouse", destination_id):
        raise PermissionError("无权操作调出或调入仓库")

    merged = _stock_mode(conn, data)
    lines = _prepare_transfer_lines(conn, items, store_id, source_id, merged=merged)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    created_by = str(user.get("displayName") or user.get("name") or user.get("username") or "")[:120]
    cursor = conn.execute(
        """
        INSERT INTO warehouse_transfers (
            document_no, store_id, source_warehouse_id, destination_warehouse_id,
            document_date, status, remark, created_by, request_key, created_at
        ) VALUES ('', ?, ?, ?, ?, 'posted', ?, ?, ?, ?)
        """,
        (
            store_id, source_id, destination_id, document_date,
            _clean_text(data.get("remark"), 500), created_by, request_key, now,
        ),
    )
    transfer_id = cursor.lastrowid
    document_no = configured_document_number(
        conn, "warehouse_transfer", document_date,
        sequence_value=transfer_id, exclude_id=transfer_id, reserve=True,
    )
    conn.execute("UPDATE warehouse_transfers SET document_no = ? WHERE id = ?", (document_no, transfer_id))

    for line_no, (lot, quantity, remark, allocations) in enumerate(lines, 1):
        product_type, product_id, variant_id, _, _, bin_code, batch_no = lot
        unit_price = sum(allocated * Decimal(str(price)) for _, allocated, price in allocations) / quantity
        item_cursor = conn.execute(
            """
            INSERT INTO warehouse_transfer_items (
                transfer_id, line_no, product_type, product_id, variant_id, bin_code, batch_no,
                quantity, unit_price, remark
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (transfer_id, line_no, product_type, product_id, variant_id, bin_code, batch_no,
             float(quantity), float(unit_price), remark),
        )
        for row, allocated, price in allocations:
            _post_transfer_allocation(
                conn, row, allocated, price, destination_id, transfer_id, document_no, item_cursor.lastrowid, now,
            )
    if not merged:
        conn.executemany(
            """
            DELETE FROM stock_balances
            WHERE product_type = ? AND product_id = ? AND variant_id = ? AND store_id = ?
              AND warehouse_id IN (?, ?) AND bin_code = ? AND batch_no = ? AND ABS(quantity) < 0.0000001
            """,
            [(*lot[:5], destination_id, *lot[5:]) for lot in dict.fromkeys(line[0] for line in lines)],
        )
    row = conn.execute("SELECT * FROM warehouse_transfers WHERE id = ?", (transfer_id,)).fetchone()
    return _serialize(conn, row), True


@warehouse_transfers_bp.route("/warehouse-transfer-balances", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["transfers"])
def list_transfer_balances():
    user = get_current_user()
    warehouse_id = request.args.get("warehouseId", type=int)
    store_id = request.args.get("storeId", type=int)
    if not warehouse_id or not store_id:
        return jsonify({"success": False, "message": "请选择门店和调出仓库"}), 400
    if not can_access_scope(user, "store", store_id) or not can_access_scope(user, "warehouse", warehouse_id):
        return jsonify({"success": False, "message": "无权查看该仓库库存"}), 403
    with get_db() as conn:
        conn.execute("BEGIN")
        warehouse = conn.execute(
            "SELECT store_id FROM warehouses WHERE id = ?", (warehouse_id,)
        ).fetchone()
        if not warehouse or int(warehouse["store_id"] or 0) != int(store_id):
            return jsonify({"success": False, "message": "仓库不属于所选门店"}), 400
        merged = attribute_stock_merged(conn)
        rows = conn.execute(
            """
            WITH lots AS (
                SELECT MIN(id) AS balance_id, product_type, product_id,
                       CASE WHEN :merged THEN 0 ELSE variant_id END AS stock_variant_id,
                       warehouse_id, store_id, bin_code, batch_no, SUM(quantity) AS quantity
                FROM stock_balances
                WHERE store_id = :store_id AND warehouse_id = :warehouse_id
                GROUP BY product_type, product_id, stock_variant_id, warehouse_id, store_id, bin_code, batch_no
                HAVING SUM(quantity) > 0
            )
            SELECT balance.*, balance.stock_variant_id AS variant_id,
                   COALESCE(product.name, material.name, '') AS product_name,
                   COALESCE(product.code, material.code, '') AS product_code,
                   COALESCE(product.specification, material.specification, '') AS specification,
                   COALESCE(product_unit.name, material_unit.name, '') AS unit_name,
                   COALESCE(product.attribute_combinations, material.attribute_combinations, '[]') AS attribute_combinations,
                   COALESCE(product.category, material.category) AS category_id,
                   COALESCE(product.warehouse_categories, material.warehouse_categories, '{}') AS warehouse_categories,
                   COALESCE(product.warehouse_id, material.warehouse_id) AS product_warehouse_id
            FROM lots AS balance
            LEFT JOIN products AS product
              ON balance.product_type = 'finished-product' AND product.id = balance.product_id
            LEFT JOIN units AS product_unit ON product_unit.id = product.unit_id
            LEFT JOIN raw_material_products AS material
              ON balance.product_type = 'raw-material' AND material.id = balance.product_id
            LEFT JOIN units AS material_unit ON material_unit.id = material.unit_id
            ORDER BY balance.product_type, product_name COLLATE NOCASE, balance.product_id,
                     balance.stock_variant_id, balance.batch_no, balance.bin_code, balance.balance_id
            """,
            {"store_id": store_id, "warehouse_id": warehouse_id, "merged": merged},
        ).fetchall()
        category_names = _warehouse_category_names(conn, warehouse_id)
        response = jsonify({
            "success": True,
            "attributeStockMerged": merged,
            "items": [
                _serialize_transfer_balance(row, category_names, warehouse_id, merged)
                for row in rows
            ],
        })
        response.headers["Cache-Control"] = "no-store"
        return response


def _serialize_transfer_balance(row, category_names, warehouse_id, merged):
    variant_id = row["variant_id"] or 0
    variant_name = _variant_map(row["attribute_combinations"]).get(variant_id, "") if variant_id else ""
    return {
        **_product_fields(row, warehouse_id, category_names, variant_name),
        "attributeOptions": [],
        "attributeStockMerged": merged,
        "balanceId": row["balance_id"],
        "warehouseId": row["warehouse_id"], "storeId": row["store_id"],
    }


@warehouse_transfers_bp.route("/warehouse-transfers", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["transfers"])
def list_transfers():
    user = get_current_user()
    store_id = request.args.get("storeId", type=int)
    with get_db() as conn:
        _ensure_schema(conn)
        sql = "SELECT transfer.* FROM warehouse_transfers AS transfer WHERE 1 = 1"
        params = []
        if store_id is not None:
            if not can_access_scope(user, "store", store_id):
                return jsonify({"success": False, "message": "无权查看该门店的调拨记录"}), 403
            sql += " AND transfer.store_id = ?"
            params.append(store_id)
        for dimension in ("store", "warehouse"):
            allowed = accessible_scope_ids(user, dimension)
            if allowed is None:
                continue
            if not allowed:
                sql += " AND 1 = 0"
                continue
            placeholders = ",".join("?" for _ in allowed)
            if dimension == "store":
                sql += f" AND transfer.store_id IN ({placeholders})"
                params.extend(sorted(allowed))
            else:
                sql += f" AND transfer.source_warehouse_id IN ({placeholders})"
                sql += f" AND transfer.destination_warehouse_id IN ({placeholders})"
                params.extend(sorted(allowed))
                params.extend(sorted(allowed))
        sql += store_visibility_sql("transfer.store_id")
        sql += " ORDER BY transfer.id DESC LIMIT 200"
        rows = conn.execute(sql, params).fetchall()
        return jsonify({"success": True, "items": [_serialize(conn, row, include_items=False) for row in rows]})


@warehouse_transfers_bp.route("/warehouse-transfers/<int:transfer_id>", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["transfers"])
def get_transfer(transfer_id):
    user = get_current_user()
    with get_db() as conn:
        _ensure_schema(conn)
        row = conn.execute("SELECT * FROM warehouse_transfers WHERE id = ?", (transfer_id,)).fetchone()
        if not row:
            return jsonify({"success": False, "message": "调拨单不存在"}), 404
        if not _visible(row, user):
            return jsonify({"success": False, "message": "无权查看该调拨单"}), 403
        return jsonify({"success": True, "transfer": _serialize(conn, row)})


@warehouse_transfers_bp.route("/warehouse-transfers", methods=["POST"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["transfers"])
def create_transfer():
    data = request.get_json(silent=True) or {}
    try:
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            transfer, created = _create_transfer(conn, get_current_user(), data)
        return jsonify({"success": True, "transfer": transfer, "created": created}), 201 if created else 200
    except PermissionError as exc:
        return jsonify({"success": False, "message": str(exc)}), 403
    except DocumentNumberError as exc:
        return jsonify(exc.payload), exc.status
    except _TransferStockModeChanged as exc:
        return jsonify({
            "success": False,
            "message": str(exc),
            "code": "TRANSFER_STOCK_MODE_CHANGED",
            "attributeStockMerged": exc.merged,
        }), 409
    except (ValueError, InvalidOperation) as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500
