"""Single-warehouse stocktake drafts and auditable inventory adjustments."""

import json
import sqlite3
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256

from flask import Blueprint, jsonify, request

from utils.access_scope import accessible_scope_ids, can_access_scope
from utils.auth import admin_permission_granted, current_identity, get_current_user, require_admin_permission
from utils.db import get_db
from utils.document_numbers import DocumentNumberError, configured_document_number
from utils.permission_catalog import (
    ADMIN_ROUTE_BRANCH_PERMISSIONS,
)
from utils.sales_stock import SalesStockError, ensure_stock_removable
from utils.system_settings import allow_negative_raw_material, allow_negative_stock, attribute_stock_merged


inventory_stocktakes_bp = Blueprint("inventory_stocktakes", __name__, url_prefix="/api")
_EPSILON = Decimal("0.0000001")
_PRODUCT_TABLES = {"finished-product": "products", "raw-material": "raw_material_products"}
_MAX_SELECTED_ITEMS = 1000
_STOCKTAKE_AUDIT_PERMISSION = 'admin.inventory.stocktake.audit'
_STOCKTAKE_SOURCE = "stocktake"
_STOCKTAKE_REVERSAL = "stocktake_reversal"


class StocktakeError(ValueError):
    def __init__(self, message, status=400, **details):
        super().__init__(message)
        self.status = status
        self.details = details

    def response(self):
        return jsonify({"success": False, "message": str(self), **self.details}), self.status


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
            attribute_stock_merged INTEGER CHECK (attribute_stock_merged IN (0, 1)),
            version INTEGER NOT NULL DEFAULT 1,
            remark TEXT NOT NULL DEFAULT '',
            created_by TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            audited_by TEXT,
            audited_at TEXT,
            unaudited_by TEXT,
            unaudited_at TEXT,
            deleted_by TEXT,
            deleted_at TEXT,
            request_key TEXT,
            request_fingerprint TEXT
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
            selected_variant_id INTEGER NOT NULL DEFAULT 0,
            bin_code TEXT NOT NULL DEFAULT '',
            batch_no TEXT NOT NULL DEFAULT '',
            snapshot_quantity REAL NOT NULL DEFAULT 0,
            snapshot_movement_id INTEGER NOT NULL DEFAULT 0,
            counted_quantity REAL,
            counted_movement_id INTEGER,
            counted_at TEXT,
            expected_at_count REAL,
            applied_difference REAL,
            remark TEXT NOT NULL DEFAULT '',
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
    for table, name, definition in (
        ("inventory_stocktakes", "request_key", "TEXT"),
        ("inventory_stocktakes", "request_fingerprint", "TEXT"),
        ("inventory_stocktakes", "attribute_stock_merged", "INTEGER"),
        ("inventory_stocktakes", "unaudited_by", "TEXT"),
        ("inventory_stocktakes", "unaudited_at", "TEXT"),
        ("inventory_stocktakes", "deleted_by", "TEXT"),
        ("inventory_stocktakes", "deleted_at", "TEXT"),
        ("inventory_stocktake_items", "remark", "TEXT NOT NULL DEFAULT ''"),
        ("inventory_stocktake_items", "selected_variant_id", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if name not in {column["name"] for column in conn.execute(f"PRAGMA table_info({table})")}:
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
            except sqlite3.OperationalError as error:
                # A simultaneous startup request may have already added the column.
                if "duplicate column name" not in str(error).lower():
                    raise
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_inventory_stocktakes_request_key "
        "ON inventory_stocktakes(request_key) WHERE request_key IS NOT NULL"
    )


def _number(value, field, *, signed=False):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise StocktakeError(f"{field}必须是有效数字")
    if not number.is_finite() or (not signed and number < 0):
        qualifier = "" if signed else "大于或等于零的"
        raise StocktakeError(f"{field}必须是{qualifier}有限数字")
    try:
        return number.quantize(_EPSILON)
    except InvalidOperation:
        raise StocktakeError(f"{field}超出允许范围")


def _positive_id(value, field, *, allow_zero=False):
    try:
        result = int(str(value))
    except (TypeError, ValueError):
        result = -1
    if result < (0 if allow_zero else 1) or result > 2**63 - 1:
        raise StocktakeError(f"请选择有效的{field}")
    return result


def _request_data():
    data = request.get_json(silent=True)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise StocktakeError("盘点单数据格式不正确")
    return data


def _inline_post_requested(data):
    post = data.get("postStock", False)
    if not isinstance(post, bool):
        raise StocktakeError("过账选项格式不正确")
    return post


def _reject_inline_post():
    raise StocktakeError("请先保存盘点单，再到盘点列表审核过账", 409)


def _check_document_version(data, document, *, required=False, allow_retry=False):
    version = data.get("version")
    if version is None and required:
        raise StocktakeError("缺少盘点单版本，请刷新后重试", 409)
    if version is not None:
        submitted = _positive_id(version, "盘点单版本")
        current = document["version"]
        if submitted != current and not (allow_retry and submitted == current - 1):
            raise StocktakeError("盘点单已被其他人修改，请刷新后重试", 409)


def _recorded_stock_mode(document):
    value = document["attribute_stock_merged"] if document is not None else None
    return bool(value) if value is not None else None


def _document_stock_mode(conn, document):
    recorded = _recorded_stock_mode(document)
    if recorded is not None:
        return recorded
    # Older sheets have no stored switch. Do not silently hide distinct exact-key
    # rows or append aggregate counts if those old keys overlap separate balances.
    has_split_rows = conn.execute(
        """
        SELECT 1 FROM inventory_stocktake_items AS item
        WHERE item.stocktake_id = ? AND (
            item.variant_id <> 0 OR (? AND EXISTS (
                SELECT 1 FROM stock_balances AS balance
                WHERE balance.store_id = ? AND balance.warehouse_id = ?
                  AND balance.product_type = item.product_type AND balance.product_id = item.product_id
                  AND balance.bin_code = item.bin_code AND balance.batch_no = item.batch_no
                  AND balance.variant_id <> 0 AND balance.quantity <> 0
            ))
        ) LIMIT 1
        """,
        (document["id"], document["status"] == "draft", document["store_id"], document["warehouse_id"]),
    ).fetchone()
    return False if has_split_rows else None


def _check_stock_mode(data, merged, recorded=None):
    if "attributeStockMerged" in data and not isinstance(data["attributeStockMerged"], bool):
        raise StocktakeError("属性库存口径格式不正确")
    submitted = data.get("attributeStockMerged", merged)
    if recorded is not None and recorded != merged:
        message = "这张盘点单按之前的属性库存口径录入。请恢复原设置后继续，或按当前设置重新建单。"
    elif submitted != merged:
        message = "属性库存口径已变更，请刷新商品后按当前口径重新录入。"
    else:
        return
    raise StocktakeError(
        message, 409, code="STOCKTAKE_MODE_CHANGED", attributeStockMerged=merged,
        documentAttributeStockMerged=recorded,
    )


def _selected_request_fingerprint(user, store_id, warehouse_id, document_date, remark, post, items):
    payload = {
        "userId": user.get("id") or user.get("username"),
        "storeId": store_id, "warehouseId": warehouse_id, "documentDate": document_date,
        "remark": remark, "postStock": post, "items": items,
    }
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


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


def _stocktake_row(conn, stocktake_id, *, allow_deleted=False):
    row = conn.execute(
        "SELECT * FROM inventory_stocktakes WHERE id = ?", (stocktake_id,)
    ).fetchone()
    if row is None:
        raise StocktakeError("盘点单不存在", 404)
    _check_scope(get_current_user(), row["store_id"], row["warehouse_id"])
    if row["deleted_at"] and not allow_deleted:
        raise StocktakeError("盘点单已删除，仅可查看历史记录", 409, code="STOCKTAKE_DELETED")
    return row


def _json_list(value):
    try:
        entries = json.loads(value or "[]")
    except (TypeError, ValueError):
        return []
    return entries if isinstance(entries, list) else []


def _product_select(product_type):
    return f"""
        SELECT product.id, product.name, product.code, product.specification, product.enabled,
               product.enable_attributes, product.attribute_combinations, product.store_ids,
               product.warehouse_id, product.category, product.warehouse_categories,
               unit.name AS unit_name
        FROM {_PRODUCT_TABLES[product_type]} AS product
        LEFT JOIN units AS unit ON unit.id = product.unit_id
    """


def _product_row(conn, product_type, product_id):
    return conn.execute(f"{_product_select(product_type)} WHERE product.id = ?", (product_id,)).fetchone()


def _catalog_product_in_scope(product, store_id, warehouse_id):
    if product is None or product["enabled"] == 0:
        return False
    try:
        store_ids = json.loads(product["store_ids"] or "[]")
    except (TypeError, ValueError):
        return False
    return (
        isinstance(store_ids, list) and (not store_ids or str(store_id) in {str(value) for value in store_ids})
        and (not product["warehouse_id"] or str(product["warehouse_id"]) == str(warehouse_id))
    )


def _product_variants(product, *, active_only=False):
    if product is None:
        return {}
    variants = {}
    for entry in _json_list(product["attribute_combinations"]):
        if not isinstance(entry, dict) or (active_only and entry.get("enabled") in (False, 0, "0")):
            continue
        try:
            identifier = _positive_id(entry.get("id"), "商品属性")
        except StocktakeError:
            continue
        variants[identifier] = str(entry.get("name") or "")
    return variants


def _warehouse_category_names(conn, warehouse_id):
    row = conn.execute("SELECT categories FROM warehouses WHERE id = ?", (warehouse_id,)).fetchone()
    if row is None:
        return {}
    categories = _json_list(row["categories"])
    return {
        str(category.get("id")): str(category.get("name") or "")
        for category in categories if isinstance(category, dict) and category.get("id") is not None
    }


def _product_fields(
    product, product_id, variant_id, variants=None, category_names=None, warehouse_id=None,
    *, include_attribute_options=True,
):
    if variants is None:
        variants = _product_variants(product)
    model_code = (product["code"] or "") if product else ""
    attribute_specification = variants.get(variant_id, "")
    category_id = product["category"] if product else None
    category_ids = []
    if product:
        try:
            assignments = json.loads(product["warehouse_categories"] or "{}")
        except (TypeError, ValueError):
            assignments = {}
        assigned_categories = (
            assignments.get(str(warehouse_id), []) if isinstance(assignments, dict) else []
        )
        if isinstance(assigned_categories, list) and assigned_categories:
            category_ids = assigned_categories
        elif warehouse_id is None or str(product["warehouse_id"] or "") == str(warehouse_id):
            category_ids = [category_id] if category_id is not None else []
    category_name = "、".join(
        category_names.get(str(identifier), "")
        for identifier in category_ids
        if category_names and category_names.get(str(identifier), "")
    )
    category_id = category_ids[0] if category_ids else None
    attribute_options = {}
    if include_attribute_options:
        if product and product["enable_attributes"]:
            attribute_options = _product_variants(product, active_only=True)
        if variant_id and variant_id not in attribute_options and attribute_specification:
            attribute_options[variant_id] = attribute_specification
    return {
        "productName": product["name"] if product else f"商品 #{product_id}",
        "productCode": (product["code"] or "") if product else "",
        "modelCode": model_code,
        "attributeSpecification": attribute_specification,
        "variantName": attribute_specification,
        "specification": (product["specification"] or "") if product else "",
        "attributeOptions": [
            {"variantId": identifier, "name": name}
            for identifier, name in attribute_options.items()
        ],
        "categoryId": category_id,
        "categoryIds": category_ids,
        "categoryName": category_name,
        "unit": (product["unit_name"] or "") if product else "",
    }


def _stock_key(row):
    return row["product_type"], row["product_id"], row["variant_id"], row["bin_code"], row["batch_no"]


def _public_key(key):
    product_type, product_id, variant_id, bin_code, batch_no = key
    return {
        "productType": product_type, "productId": product_id, "variantId": variant_id,
        "binCode": bin_code, "batchNo": batch_no,
    }


def _balance_for_key(conn, store_id, warehouse_id, key):
    return conn.execute(
        """
        SELECT * FROM stock_balances
        WHERE store_id = ? AND warehouse_id = ? AND product_type = ? AND product_id = ?
          AND variant_id = ? AND bin_code = ? AND batch_no = ?
        """,
        (store_id, warehouse_id, *key),
    ).fetchone()


def _book_quantity(balance):
    return _number(balance["quantity"] if balance else 0, "账面数量", signed=True)


def _quantity_for_key(conn, store_id, warehouse_id, key, *, merged):
    if not merged:
        return _book_quantity(_balance_for_key(conn, store_id, warehouse_id, key))
    product_type, product_id, _, bin_code, batch_no = key
    quantity = conn.execute(
        """
        SELECT COALESCE(SUM(quantity), 0) FROM stock_balances
        WHERE store_id = ? AND warehouse_id = ? AND product_type = ? AND product_id = ?
          AND bin_code = ? AND batch_no = ?
        """,
        (store_id, warehouse_id, product_type, product_id, bin_code, batch_no),
    ).fetchone()[0]
    return _number(quantity, "账面数量", signed=True)


def _stocktake_balances(conn, store_id, warehouse_id, *, merged, types):
    # Where stock is merged, a physical count covers a product's entire batch/bin,
    # including variant balances left over from before the setting was changed.
    columns = (
        "COALESCE(MIN(CASE WHEN variant_id = 0 THEN id END), MIN(id)) AS id, "
        "product_type, product_id, 0 AS variant_id, bin_code, batch_no, SUM(quantity) AS quantity"
        if merged else "id, product_type, product_id, variant_id, bin_code, batch_no, quantity"
    )
    where_types = ",".join("?" for _ in types)
    grouping = "GROUP BY product_type, product_id, bin_code, batch_no" if merged else ""
    return conn.execute(
        f"""
        SELECT {columns} FROM stock_balances
        WHERE store_id = ? AND warehouse_id = ? AND product_type IN ({where_types})
        {grouping}
        ORDER BY product_type, product_id, variant_id, bin_code, batch_no
        """,
        (store_id, warehouse_id, *types),
    )


def _book_changed(key, quantity, item_id=None):
    return StocktakeError(
        "该商品的账面库存已变动，请刷新账面数量后核对实盘数",
        409, code="STOCKTAKE_BOOK_CHANGED", currentBookQuantity=float(quantity),
        **_public_key(key), **({"itemId": item_id} if item_id is not None else {}),
    )


def _check_book_quantity(entry, key, quantity, item_id=None):
    if entry.get("bookQuantity") is not None:
        displayed = _number(entry["bookQuantity"], "账面数量", signed=True)
        if displayed != quantity:
            raise _book_changed(key, quantity, item_id)


def _key_from_entry(entry):
    product_type = str(entry.get("productType") or "").strip()
    if product_type not in _PRODUCT_TABLES:
        raise StocktakeError("请选择成品或原材料库存")
    product_id = _positive_id(entry.get("productId"), "商品")
    variant_id = _positive_id(entry.get("variantId") or 0, "商品属性", allow_zero=True)
    bin_code = str(entry.get("binCode") or "").strip()
    batch_no = str(entry.get("batchNo") or "").strip()
    if len(bin_code) > 80 or len(batch_no) > 80:
        raise StocktakeError("批次号和库位最多填写 80 个字符")
    return product_type, product_id, variant_id, bin_code, batch_no


def _resolve_selected_balance(conn, entry, store_id, warehouse_id, *, merged):
    variant_fields = ("variantId", "stockVariantId", "selectedVariantId")
    supplied_variants = {
        _positive_id(entry[name] or 0, "商品属性", allow_zero=True)
        for name in variant_fields if name in entry
    }
    if merged and supplied_variants - {0}:
        raise StocktakeError("属性库存已合并，请按商品重新选择盘点库存。", 409)
    if len(supplied_variants) > 1:
        raise StocktakeError("商品属性与库存明细不一致，请重新选择", 409)

    if entry.get("balanceId") not in (None, ""):
        balance_id = _positive_id(entry["balanceId"], "库存明细")
        balance = conn.execute(
            "SELECT * FROM stock_balances WHERE id = ? AND store_id = ? AND warehouse_id = ?",
            (balance_id, store_id, warehouse_id),
        ).fetchone()
        if balance is None:
            if "productType" in entry and "productId" in entry:
                key = _key_from_entry(entry)
                key = (key[0], key[1], next(iter(supplied_variants), 0), key[3], key[4])
                raise _book_changed(key, _quantity_for_key(conn, store_id, warehouse_id, key, merged=merged))
            raise StocktakeError("该库存明细已不可用，请刷新后重新选择", 409, code="STOCKTAKE_BOOK_CHANGED")
        key = _stock_key(balance)
        if merged:
            key = (key[0], key[1], 0, key[3], key[4])
        for name, value in _public_key(key).items():
            if name not in variant_fields and name in entry and str(entry[name] or "") != str(value or ""):
                raise StocktakeError("库存明细和商品规格、批次或库位不一致，请重新选择", 409)
        if supplied_variants - {key[2]}:
            raise StocktakeError("商品属性与库存明细不一致，请重新选择", 409)
        return key, (
            _quantity_for_key(conn, store_id, warehouse_id, key, merged=True)
            if merged else _book_quantity(balance)
        )

    key = _key_from_entry(entry)
    product_type, product_id, _, bin_code, batch_no = key
    variant_id = next(iter(supplied_variants), 0)
    key = (product_type, product_id, variant_id, bin_code, batch_no)
    balance = _balance_for_key(conn, store_id, warehouse_id, key)
    if balance is not None:
        return key, (
            _quantity_for_key(conn, store_id, warehouse_id, key, merged=True)
            if merged else _book_quantity(balance)
        )
    product = _product_row(conn, product_type, product_id)
    if product is None:
        raise StocktakeError("所选商品不存在，请刷新商品列表后重试", 404)
    if not _catalog_product_in_scope(product, store_id, warehouse_id):
        raise StocktakeError("所选商品未启用或未配置到当前门店和仓库")
    variants = _product_variants(product, active_only=True) if product["enable_attributes"] else {}
    if variant_id and variant_id not in variants:
        raise StocktakeError("所选商品属性已不可用，请重新选择")
    if not merged and variants and not variant_id:
        raise StocktakeError("该商品需要选择属性规格")
    return key, _quantity_for_key(conn, store_id, warehouse_id, key, merged=merged)


def _selected_count_rows(conn, rows, store_id, warehouse_id, *, merged):
    if len(rows) > _MAX_SELECTED_ITEMS:
        raise StocktakeError(f"单张盘点单最多录入 {_MAX_SELECTED_ITEMS} 条商品明细")
    result = {}
    for entry in rows:
        if not isinstance(entry, dict):
            raise StocktakeError("盘点明细格式不正确")
        key, book = _resolve_selected_balance(
            conn, entry, store_id, warehouse_id, merged=merged
        )
        if key in result:
            raise StocktakeError("同一商品、规格、批次和库位只能录入一次")
        _check_book_quantity(entry, key, book)
        counted = _number(entry.get("countedQuantity"), "实盘数量")
        result[key] = (book, counted, str(entry.get("remark") or "").strip()[:500])
    return result


def _insert_selected_count_rows(conn, stocktake_id, rows, highwater, now):
    conn.executemany(
        """
        INSERT INTO inventory_stocktake_items (
            stocktake_id, product_type, product_id, variant_id, bin_code, batch_no,
            snapshot_quantity, snapshot_movement_id, counted_quantity, counted_movement_id,
            counted_at, expected_at_count, remark
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            (stocktake_id, *key, float(book), highwater, float(counted), highwater, now, float(book), remark)
            for key, (book, counted, remark) in rows.items()
        ),
    )


def _movement_delta(conn, item, end_id, document):
    row = conn.execute(
        """
        SELECT COALESCE(SUM(CASE movement_type WHEN 'in' THEN quantity WHEN 'out' THEN -quantity ELSE 0 END), 0)
        FROM stock_movements
        WHERE id > ? AND id <= ?
          AND product_type = ? AND product_id = ? AND (? OR variant_id = ?)
          AND warehouse_id = ? AND store_id = ? AND bin_code = ? AND batch_no = ?
        """,
        (
            item["snapshot_movement_id"], end_id,
            item["product_type"], item["product_id"], bool(_recorded_stock_mode(document)), item["variant_id"],
            document["warehouse_id"], document["store_id"], item["bin_code"], item["batch_no"],
        ),
    ).fetchone()[0]
    return Decimal(str(row or 0))


def _serialize_item(conn, item, document, products, category_names, merged):
    key = _stock_key(item)
    product_key = key[:2]
    if product_key not in products:
        product = (_product_row(conn, *product_key) if key[0] in _PRODUCT_TABLES else None)
        products[product_key] = product, _product_variants(product)
    product, variants = products[product_key]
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
        **_public_key(key),
        **_product_fields(
            product, key[1], item["selected_variant_id"] or key[2], variants,
            category_names,
            document["warehouse_id"],
            include_attribute_options=False,
        ),
        "selectedVariantId": item["selected_variant_id"] or key[2],
        "attributeStockMerged": merged,
        "warehouseId": document["warehouse_id"],
        "storeId": document["store_id"],
        "snapshotQuantity": float(item["snapshot_quantity"]),
        "bookQuantity": float(item["snapshot_quantity"]) if expected_at_count is None else expected_at_count,
        "expectedAtCount": expected_at_count,
        "countedQuantity": None if item["counted_quantity"] is None else float(item["counted_quantity"]),
        "difference": difference,
        "countedAt": item["counted_at"],
        "appliedDifference": None if item["applied_difference"] is None else float(item["applied_difference"]),
        "remark": item["remark"] or "",
    }


def _serialize(conn, row, include_items=True, *, merged=None):
    merged = attribute_stock_merged(conn) if merged is None else merged
    document = {
        "id": row["id"],
        "documentNo": row["document_no"],
        "storeId": row["store_id"],
        "warehouseId": row["warehouse_id"],
        "documentDate": row["document_date"],
        "snapshotAt": row["created_at"],
        "status": row["status"],
        "attributeStockMerged": merged,
        "documentAttributeStockMerged": (
            _document_stock_mode(conn, row) if include_items else _recorded_stock_mode(row)
        ),
        "version": row["version"],
        "remark": row["remark"] or "",
        "createdBy": row["created_by"] or "",
        "createdAt": row["created_at"],
        "auditedBy": row["audited_by"] or "",
        "auditedAt": row["audited_at"],
        "unauditedBy": row["unaudited_by"] or "",
        "unauditedAt": row["unaudited_at"],
        "isDeleted": bool(row["deleted_at"]),
        "deletedBy": row["deleted_by"] or "",
        "deletedAt": row["deleted_at"],
    }
    if include_items:
        items = conn.execute(
            "SELECT * FROM inventory_stocktake_items WHERE stocktake_id = ? ORDER BY id",
            (row["id"],),
        ).fetchall()
        products = {}
        category_names = _warehouse_category_names(conn, row["warehouse_id"])
        document["items"] = [
            _serialize_item(conn, item, row, products, category_names, merged) for item in items
        ]
        document["itemCount"] = len(items)
        document["countedItemCount"] = sum(item["counted_quantity"] is not None for item in items)
    else:
        document["itemCount"] = row["item_count"]
        document["countedItemCount"] = row["counted_item_count"]
    return document


@inventory_stocktakes_bp.route("/inventory-stocktakes", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
def list_stocktakes():
    user = get_current_user()
    conditions, parameters = ["d.deleted_at IS NULL"], []
    for scope in ("store", "warehouse"):
        ids = accessible_scope_ids(user, scope)
        if ids is not None:
            if not ids:
                return jsonify({"success": True, "items": []})
            conditions.append(f"d.{scope}_id IN ({','.join('?' for _ in ids)})")
            parameters.extend(sorted(ids))
    where = "WHERE " + " AND ".join(conditions)
    with get_db() as conn:
        _ensure_schema(conn)
        rows = conn.execute(
            f"""
            SELECT d.*,
                (SELECT COUNT(*) FROM inventory_stocktake_items WHERE stocktake_id = d.id) AS item_count,
                (SELECT COUNT(counted_quantity) FROM inventory_stocktake_items WHERE stocktake_id = d.id) AS counted_item_count
            FROM inventory_stocktakes d {where}
            ORDER BY d.document_date DESC, d.id DESC LIMIT 200
            """,
            parameters,
        ).fetchall()
        merged = attribute_stock_merged(conn)
        variance_by_stocktake = defaultdict(dict)
        stocktake_by_id = {row["id"]: row for row in rows}
        if stocktake_by_id:
            stocktake_ids = list(stocktake_by_id)
            placeholders = ",".join("?" for _ in stocktake_ids)
            counted_rows = conn.execute(
                f"""
                SELECT item.*, COALESCE(product_unit.name, material_unit.name, '') AS unit_name
                FROM inventory_stocktake_items AS item
                LEFT JOIN products AS product
                  ON item.product_type = 'finished-product' AND product.id = item.product_id
                LEFT JOIN units AS product_unit ON product_unit.id = product.unit_id
                LEFT JOIN raw_material_products AS material
                  ON item.product_type = 'raw-material' AND material.id = item.product_id
                LEFT JOIN units AS material_unit ON material_unit.id = material.unit_id
                WHERE item.stocktake_id IN ({placeholders}) AND item.counted_quantity IS NOT NULL
                """,
                stocktake_ids,
            ).fetchall()
            for item in counted_rows:
                document = stocktake_by_id[item["stocktake_id"]]
                expected = (
                    Decimal(str(item["expected_at_count"]))
                    if item["expected_at_count"] is not None
                    else Decimal(str(item["snapshot_quantity"]))
                    + _movement_delta(conn, item, item["counted_movement_id"], document)
                )
                difference = Decimal(str(item["counted_quantity"])) - expected
                if difference > _EPSILON:
                    key = item["unit_name"] or ""
                    totals = variance_by_stocktake[item["stocktake_id"]].setdefault(
                        key, {"gain": Decimal(0), "loss": Decimal(0)}
                    )
                    totals["gain"] += difference
                elif difference < -_EPSILON:
                    key = item["unit_name"] or ""
                    totals = variance_by_stocktake[item["stocktake_id"]].setdefault(
                        key, {"gain": Decimal(0), "loss": Decimal(0)}
                    )
                    totals["loss"] -= difference
        summaries = []
        for row in rows:
            summary = _serialize(conn, row, include_items=False, merged=merged)
            summary["varianceByUnit"] = [
                {"unit": unit, "gain": round(float(totals["gain"]), 7), "loss": round(float(totals["loss"]), 7)}
                for unit, totals in sorted(variance_by_stocktake[row["id"]].items())
                if totals["gain"] > _EPSILON or totals["loss"] > _EPSILON
            ]
            summaries.append(summary)
        return jsonify({
            "success": True,
            "items": summaries,
        })


@inventory_stocktakes_bp.route("/inventory-stocktakes/options", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
def stocktake_options():
    """Provide live stock identities and eligible zero-book catalog entries for one warehouse."""
    try:
        store_id = _positive_id(request.args.get("storeId"), "门店")
        warehouse_id = _positive_id(request.args.get("warehouseId"), "仓库")
        selected_type = request.args.get("productType", "").strip()
        search = request.args.get("search", "").strip().casefold()
        if selected_type not in (*_PRODUCT_TABLES, "", "all"):
            raise StocktakeError("请选择成品或原材料库存")
        types = (selected_type,) if selected_type in _PRODUCT_TABLES else tuple(_PRODUCT_TABLES)
        _check_scope(get_current_user(), store_id, warehouse_id)
        with get_db() as conn:
            conn.execute("BEGIN")
            _warehouse(conn, store_id, warehouse_id)
            category_names = _warehouse_category_names(conn, warehouse_id)
            merged = attribute_stock_merged(conn)
            products = {
                product_type: {
                    row["id"]: (row, _product_variants(row))
                    for row in conn.execute(_product_select(product_type))
                }
                for product_type in types
            }
            options, represented = [], set()
            for balance in _stocktake_balances(conn, store_id, warehouse_id, merged=merged, types=types):
                key = _stock_key(balance)
                product_type, product_id, variant_id = key[:3]
                represented.add(key[:3])
                product, variants = products[product_type].get(product_id, (None, {}))
                options.append({
                    "id": f"balance:{balance['id']}", "balanceId": balance["id"],
                    "storeId": store_id, "warehouseId": warehouse_id,
                    **_public_key(key), **_product_fields(
                        product, product_id, variant_id, variants, category_names, warehouse_id,
                        include_attribute_options=not merged,
                    ),
                    "stockVariantId": variant_id,
                    "selectedVariantId": variant_id,
                    "attributeStockMerged": merged,
                    "bookQuantity": float(_book_quantity(balance)),
                })
            for product_type, catalog in products.items():
                for product_id, (product, variants) in catalog.items():
                    if not _catalog_product_in_scope(product, store_id, warehouse_id):
                        continue
                    active_variants = (
                        _product_variants(product, active_only=True)
                        if not merged and product["enable_attributes"] else {}
                    )
                    for variant_id in active_variants or (0,):
                        if (product_type, product_id, variant_id) in represented:
                            continue
                        key = (product_type, product_id, variant_id, "", "")
                        options.append({
                            "id": f"catalog:{product_type}:{product_id}:{variant_id}", "balanceId": None,
                            "storeId": store_id, "warehouseId": warehouse_id,
                            **_public_key(key), **_product_fields(
                                product, product_id, variant_id, variants, category_names, warehouse_id,
                                include_attribute_options=not merged,
                            ),
                            "stockVariantId": variant_id,
                            "selectedVariantId": variant_id,
                            "attributeStockMerged": merged,
                            "bookQuantity": 0,
                        })
            if search:
                fields = ("productName", "productCode", "variantName", "specification", "batchNo", "binCode")
                options = [option for option in options if any(search in str(option[name]).casefold() for name in fields)]
            options.sort(key=lambda option: (
                option["productType"], option["productName"], option["productId"], option["variantId"],
                option["binCode"], option["batchNo"],
            ))
            response = jsonify({"success": True, "data": options, "attributeStockMerged": merged})
            response.headers["Cache-Control"] = "no-store"
            return response
    except StocktakeError as exc:
        return exc.response()


@inventory_stocktakes_bp.route("/inventory-stocktakes", methods=["POST"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
@require_admin_permission('admin.inventory.stocktake.create')
def create_stocktake():
    try:
        data = _request_data()
        store_id = _positive_id(data.get("storeId"), "门店")
        warehouse_id = _positive_id(data.get("warehouseId"), "仓库")
        document_date = str(data.get("documentDate") or date.today().isoformat()).strip()
        try:
            datetime.strptime(document_date, "%Y-%m-%d")
        except ValueError:
            raise StocktakeError("盘点日期格式必须为 YYYY-MM-DD")
        remark = str(data.get("remark") or "").strip()[:500]
        post = _inline_post_requested(data)
        selected = "items" in data
        items = data.get("items")
        request_key = data.get("requestKey") if selected else None
        if selected:
            if not isinstance(items, list) or not items:
                raise StocktakeError("请至少录入一条商品明细")
            if len(items) > _MAX_SELECTED_ITEMS:
                raise StocktakeError(f"单张盘点单最多录入 {_MAX_SELECTED_ITEMS} 条商品明细")
            if not isinstance(request_key, str) or not request_key.strip() or len(request_key) > 100:
                raise StocktakeError("缺少有效的盘点保存凭据，请重新打开录入")
            request_key = request_key.strip()
        user = get_current_user()
        _check_scope(user, store_id, warehouse_id)
        fingerprint = (
            _selected_request_fingerprint(user, store_id, warehouse_id, document_date, remark, post, items)
            if selected else None
        )
        with get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            if selected:
                existing = conn.execute(
                    "SELECT * FROM inventory_stocktakes WHERE request_key = ?", (request_key,)
                ).fetchone()
                if existing:
                    if existing["deleted_at"]:
                        raise StocktakeError("盘点单已删除，请新建盘点单", 409, code="STOCKTAKE_DELETED")
                    if existing["request_fingerprint"] != fingerprint:
                        raise StocktakeError(
                            "该保存凭据已用于另一笔录入，请先查看已保存的盘点记录",
                            409, code="STOCKTAKE_REQUEST_KEY_REUSED",
                        )
                    return jsonify({"success": True, "stocktake": _serialize(conn, existing), "created": False})
            if post:
                _reject_inline_post()
            _warehouse(conn, store_id, warehouse_id)
            merged = attribute_stock_merged(conn)
            _check_stock_mode(data, merged)
            if selected:
                counted = _selected_count_rows(conn, items, store_id, warehouse_id, merged=merged)
            else:
                # Existing clients use a single draft for collecting the entire warehouse snapshot.
                pending = conn.execute(
                    "SELECT 1 FROM inventory_stocktakes WHERE store_id = ? AND warehouse_id = ? "
                    "AND status = 'draft' AND deleted_at IS NULL LIMIT 1",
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
                    version, attribute_stock_merged, remark, created_by, created_at, request_key, request_fingerprint
                ) VALUES ('PENDING', ?, ?, ?, 'draft', 1, ?, ?, ?, ?, ?, ?)
                """,
                (store_id, warehouse_id, document_date, merged, remark, current_identity(), now, request_key, fingerprint),
            )
            stocktake_id = cursor.lastrowid
            document_no = configured_document_number(
                conn,
                "inventory_stocktake",
                document_date,
                sequence_value=stocktake_id,
                exclude_id=stocktake_id,
                reserve=True,
            )
            conn.execute(
                "UPDATE inventory_stocktakes SET document_no = ? WHERE id = ?",
                (document_no, stocktake_id),
            )
            if selected:
                _insert_selected_count_rows(conn, stocktake_id, counted, highwater, now)
            else:
                balances = _stocktake_balances(conn, store_id, warehouse_id, merged=merged, types=tuple(_PRODUCT_TABLES))
                conn.executemany(
                    """
                    INSERT INTO inventory_stocktake_items (
                        stocktake_id, product_type, product_id, variant_id, bin_code,
                        batch_no, snapshot_quantity, snapshot_movement_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    ((stocktake_id, *_stock_key(balance), float(_book_quantity(balance)), highwater) for balance in balances),
                )
            row = _stocktake_row(conn, stocktake_id)
            return jsonify({"success": True, "stocktake": _serialize(conn, row), "created": True}), 201
    except StocktakeError as exc:
        return exc.response()
    except DocumentNumberError as exc:
        return jsonify(exc.payload), exc.status
    except Exception as exc:
        return jsonify({"success": False, "message": "创建盘点单失败", "detail": str(exc)}), 500


@inventory_stocktakes_bp.route("/inventory-stocktakes/<int:stocktake_id>", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
def get_stocktake(stocktake_id):
    try:
        with get_db() as conn:
            _ensure_schema(conn)
            row = _stocktake_row(conn, stocktake_id, allow_deleted=True)
            response = jsonify({"success": True, "stocktake": _serialize(conn, row)})
            response.headers["Cache-Control"] = "no-store"
            return response
    except StocktakeError as exc:
        return exc.response()


@inventory_stocktakes_bp.route("/inventory-stocktakes/bulk-delete", methods=["POST"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
@require_admin_permission('admin.inventory.stocktake.delete')
def delete_stocktakes():
    try:
        data = _request_data()
        raw_ids = data.get("ids")
        if not isinstance(raw_ids, list) or not 1 <= len(raw_ids) <= 500:
            raise StocktakeError("请提交 1 至 500 个盘点单编号")
        ids = [_positive_id(value, "盘点单") for value in raw_ids]
        if len(set(ids)) != len(ids):
            raise StocktakeError("盘点单编号不能重复")
        versions = data.get("versions")
        if versions is not None and (
            not isinstance(versions, dict) or set(versions) != {str(document_id) for document_id in ids}
        ):
            raise StocktakeError("盘点单版本缺失，请刷新后重试", 409)

        with get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            placeholders = ",".join("?" for _ in ids)
            documents = conn.execute(
                f"SELECT * FROM inventory_stocktakes WHERE id IN ({placeholders})",
                ids,
            ).fetchall()
            if len(documents) != len(ids):
                raise StocktakeError("部分盘点单不存在，请刷新列表后重试", 404)
            for document in documents:
                _check_scope(get_current_user(), document["store_id"], document["warehouse_id"])
                if document["status"] == "audited" and not admin_permission_granted('admin.inventory.stocktake.reverse_audit'):
                    raise StocktakeError("无权删除已审核的盘点单", 403)
                if versions is not None and not document["deleted_at"]:
                    _check_document_version({"version": versions[str(document["id"])]}, document, required=True)

            # Archive the source document and leave its adjustments in stock.
            conn.execute(
                f"""
                UPDATE inventory_stocktakes SET deleted_at = ?, deleted_by = ?, version = version + 1
                WHERE id IN ({placeholders}) AND deleted_at IS NULL
                """,
                (_now(), current_identity(), *ids),
            )
            return jsonify({"success": True, "message": f"已删除 {len(ids)} 张盘点单，库存和历史流水保留", "deletedIds": ids})
    except StocktakeError as exc:
        return exc.response()
    except Exception as exc:
        return jsonify({"success": False, "message": "批量删除盘点单失败", "detail": str(exc)}), 500


def _check_legacy_merged_lot(conn, key, store_id, warehouse_id):
    product_type, product_id, _, bin_code, batch_no = key
    split_qty = conn.execute(
        """
        SELECT 1 FROM stock_balances
        WHERE store_id = ? AND warehouse_id = ? AND product_type = ? AND product_id = ?
          AND bin_code = ? AND batch_no = ? AND variant_id <> 0 AND quantity <> 0
        LIMIT 1
        """,
        (store_id, warehouse_id, product_type, product_id, bin_code, batch_no),
    ).fetchone()
    if split_qty:
        raise StocktakeError(
            "历史盘点单使用原库存明细口径，此商品请按当前合并口径另建盘点单。",
            409, code="STOCKTAKE_LEGACY_SCOPE",
        )


@inventory_stocktakes_bp.route("/inventory-stocktakes/<int:stocktake_id>/items", methods=["PUT"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
@require_admin_permission('admin.inventory.stocktake.edit')
def save_stocktake_counts(stocktake_id):
    try:
        data = _request_data()
        items = data.get("items", [])
        new_items = data.get("newItems", [])
        if _inline_post_requested(data):
            _reject_inline_post()
        if not isinstance(items, list) or not isinstance(new_items, list):
            raise StocktakeError("盘点明细格式不正确")
        if not items and not new_items and "remark" not in data:
            raise StocktakeError("请提供要录入的盘点明细")
        with get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            row = _stocktake_row(conn, stocktake_id)
            if row["status"] != "draft":
                raise StocktakeError("已审核盘点单不能修改", 409)
            _check_document_version(data, row)
            merged = attribute_stock_merged(conn)
            _check_stock_mode(data, merged, _document_stock_mode(conn, row))
            document_mode = _recorded_stock_mode(row)
            store_id, warehouse_id = row["store_id"], row["warehouse_id"]
            highwater = conn.execute("SELECT COALESCE(MAX(id), 0) FROM stock_movements").fetchone()[0]
            now = _now()
            seen = set()
            for entry in items:
                if not isinstance(entry, dict):
                    raise StocktakeError("盘点明细格式不正确")
                item_id = _positive_id(entry.get("itemId", entry.get("id")), "盘点明细")
                if item_id in seen:
                    raise StocktakeError("盘点明细编号重复")
                seen.add(item_id)
                item = conn.execute(
                    "SELECT * FROM inventory_stocktake_items WHERE id = ? AND stocktake_id = ?",
                    (item_id, stocktake_id),
                ).fetchone()
                if item is None:
                    raise StocktakeError("盘点明细不存在或不属于该盘点单", 404)
                recount = entry.get("recount", False)
                if not isinstance(recount, bool):
                    raise StocktakeError("重盘选项格式不正确")
                if recount and ("countedQuantity" not in entry or entry.get("bookQuantity") is None):
                    raise StocktakeError("重新盘点时请提供最新账面数量和实盘数量")
                remark = (
                    str(entry.get("remark") or "").strip()[:500] if "remark" in entry else item["remark"]
                )
                if "countedQuantity" in entry:
                    quantity = _number(entry["countedQuantity"], "实盘数量")
                    old_quantity = item["counted_quantity"]
                    if recount or old_quantity is None or quantity != _number(old_quantity, "实盘数量"):
                        key = _stock_key(item)
                        book = _quantity_for_key(conn, store_id, warehouse_id, key, merged=bool(document_mode))
                        _check_book_quantity(entry, key, book, item_id)
                        conn.execute(
                            """
                            UPDATE inventory_stocktake_items
                            SET counted_quantity = ?, counted_movement_id = ?, counted_at = ?,
                                expected_at_count = ?, remark = ?
                            WHERE id = ? AND stocktake_id = ?
                            """,
                            (float(quantity), highwater, now, float(book), remark, item_id, stocktake_id),
                        )
                        continue
                if remark != item["remark"]:
                    conn.execute(
                        "UPDATE inventory_stocktake_items SET remark = ? WHERE id = ? AND stocktake_id = ?",
                        (remark, item_id, stocktake_id),
                    )

            counted = _selected_count_rows(conn, new_items, store_id, warehouse_id, merged=merged) if new_items else {}
            for key in counted:
                if merged and document_mode is None:
                    _check_legacy_merged_lot(conn, key, store_id, warehouse_id)
                existing = conn.execute(
                    """
                    SELECT 1 FROM inventory_stocktake_items
                    WHERE stocktake_id = ? AND product_type = ? AND product_id = ?
                      AND (? OR variant_id = ?) AND bin_code = ? AND batch_no = ?
                    LIMIT 1
                    """,
                    (stocktake_id, *key[:2], merged, *key[2:]),
                ).fetchone()
                if existing:
                    raise StocktakeError("该商品批次和库位已在盘点明细中，请直接填写原有明细", 409)
            if counted:
                _insert_selected_count_rows(conn, stocktake_id, counted, highwater, now)
            remark = str(data.get("remark") or "").strip()[:500] if "remark" in data else row["remark"]
            conn.execute(
                "UPDATE inventory_stocktakes SET remark = ?, version = version + 1 WHERE id = ?",
                (remark, stocktake_id),
            )
            updated = _stocktake_row(conn, stocktake_id)
            return jsonify({"success": True, "stocktake": _serialize(conn, updated)})
    except StocktakeError as exc:
        return exc.response()
    except Exception as exc:
        return jsonify({"success": False, "message": "保存盘点数量失败", "detail": str(exc)}), 500


def _write_adjustment(conn, document, item, difference, now, source):
    product_type, product_id, variant_id, bin_code, batch_no = _stock_key(item)
    warehouse_id, store_id = document["warehouse_id"], document["store_id"]
    # A merged count posts at variant 0, without rewriting any existing variant balances.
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
        (product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no, float(difference), now),
    )
    conn.execute(
        """
        INSERT INTO stock_movements (
            movement_type, receipt_type, source_type, source_document_id,
            source_document_no, source_item_id, product_type, product_id,
            variant_id, warehouse_id, store_id, bin_code, batch_no, quantity, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "in" if difference > 0 else "out", product_type, source, document["id"], document["document_no"],
            item["id"], product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no,
            float(abs(difference)), now,
        ),
    )
    if product_type == "finished-product":
        conn.execute(
            """
            INSERT INTO inventory (product_id, stock, min_stock, max_stock, updated_at)
            VALUES (?, ?, 0, 0, ?)
            ON CONFLICT(product_id) DO UPDATE SET
                stock = COALESCE(inventory.stock, 0) + excluded.stock,
                updated_at = excluded.updated_at
            """,
            (product_id, float(difference), now),
        )


def _apply_stocktake(conn, document, item_rows):
    adjustments = []
    for item in item_rows:
        expected = (
            Decimal(str(item["expected_at_count"])) if item["expected_at_count"] is not None else
            Decimal(str(item["snapshot_quantity"])) + _movement_delta(conn, item, item["counted_movement_id"], document)
        )
        difference = (Decimal(str(item["counted_quantity"])) - expected).quantize(_EPSILON)
        adjustments.append((item, expected, difference))
    _validate_stocktake_adjustments(conn, document, ((item, difference) for item, _, difference in adjustments))
    now = datetime.now().isoformat(sep=" ", timespec="microseconds")
    for item, expected, difference in adjustments:
        conn.execute(
            "UPDATE inventory_stocktake_items SET expected_at_count = ?, applied_difference = ? WHERE id = ?",
            (float(expected), float(difference), item["id"]),
        )
        if difference:
            _write_adjustment(conn, document, item, difference, now, _STOCKTAKE_SOURCE)


def _validate_stocktake_adjustments(conn, document, adjustments, *, reversing=False):
    store_id, warehouse_id = document["store_id"], document["warehouse_id"]
    merged = attribute_stock_merged(conn)
    negative_allowed = {
        "finished-product": allow_negative_stock(conn),
        "raw-material": allow_negative_raw_material(conn),
    }
    by_lot, by_product = defaultdict(Decimal), defaultdict(Decimal)
    for item, difference in adjustments:
        product_type, product_id, variant_id, bin_code, batch_no = _stock_key(item)
        effective_variant = 0 if merged else variant_id
        by_lot[product_type, product_id, effective_variant, bin_code, batch_no] += difference
        by_product[product_type, product_id, effective_variant] += difference

    for key, difference in by_lot.items():
        if difference < 0 and not negative_allowed.get(key[0], False):
            if (_quantity_for_key(conn, store_id, warehouse_id, key, merged=merged) + difference).quantize(_EPSILON) < 0:
                action = "冲回该笔盘盈" if reversing else "过账该笔盘亏"
                raise StocktakeError(f"库存不足，无法{action}，请先核对该批次库存", 409)
    for (product_type, product_id, variant_id), difference in by_product.items():
        if difference < 0 and product_type == "finished-product":
            try:
                ensure_stock_removable(conn, {
                    "product_type": product_type, "product_id": product_id, "variant_id": variant_id,
                    "warehouse_id": warehouse_id, "store_id": store_id,
                }, -difference)
            except SalesStockError as error:
                message = str(error) if reversing else str(error).replace("撤销后", "盘点审核后")
                raise StocktakeError(message, error.status) from error


def _reverse_stocktake(conn, document):
    items = conn.execute(
        "SELECT * FROM inventory_stocktake_items WHERE stocktake_id = ? ORDER BY id",
        (document["id"],),
    ).fetchall()
    if not items or any(item["applied_difference"] is None for item in items):
        raise StocktakeError("找不到完整的盘点过账明细，无法反审核", 409)

    adjustments = [(item, -_number(item["applied_difference"], "已过账差异", signed=True)) for item in items]
    _validate_stocktake_adjustments(conn, document, adjustments, reversing=True)
    now = datetime.now().isoformat(sep=" ", timespec="microseconds")
    for item, difference in adjustments:
        if difference:
            _write_adjustment(conn, document, item, difference, now, _STOCKTAKE_REVERSAL)
    conn.execute(
        "UPDATE inventory_stocktake_items SET applied_difference = NULL WHERE stocktake_id = ?",
        (document["id"],),
    )
    conn.execute(
        """
        UPDATE inventory_stocktakes SET status = 'draft', version = version + 1,
            audited_by = NULL, audited_at = NULL, unaudited_by = ?, unaudited_at = ?
        WHERE id = ? AND status = 'audited'
        """,
        (current_identity(), now, document["id"]),
    )
    return _stocktake_row(conn, document["id"])


def _audit_document(conn, document):
    items = conn.execute(
        "SELECT * FROM inventory_stocktake_items WHERE stocktake_id = ? ORDER BY id",
        (document["id"],),
    ).fetchall()
    if not items or any(item["counted_quantity"] is None or item["counted_movement_id"] is None for item in items):
        raise StocktakeError("请先录入全部明细的实盘数量", 409)

    # Keep ordinary movements after entry, but never apply two overlapping adjustments
    # based on counts taken before the first adjustment posted.
    conflict = conn.execute(
        """
        SELECT i.id, i.product_type, i.product_id, i.variant_id, i.bin_code, i.batch_no, m.source_document_no
        FROM inventory_stocktake_items AS i
        JOIN stock_movements AS m ON m.product_type = i.product_type AND m.product_id = i.product_id
            AND m.bin_code = i.bin_code AND m.batch_no = i.batch_no
            AND m.id > i.counted_movement_id
        LEFT JOIN inventory_stocktakes AS earlier ON earlier.id = m.source_document_id
        WHERE i.stocktake_id = ? AND m.source_type IN (?, ?) AND m.source_document_id <> ?
            AND m.store_id = ? AND m.warehouse_id = ?
            AND (? OR earlier.attribute_stock_merged = 1 OR m.variant_id = i.variant_id)
        ORDER BY m.id DESC LIMIT 1
        """,
        (document["id"], _STOCKTAKE_SOURCE, _STOCKTAKE_REVERSAL, document["id"],
         document["store_id"], document["warehouse_id"], bool(_recorded_stock_mode(document))),
    ).fetchone()
    if conflict:
        key = _stock_key(conflict)
        book = _quantity_for_key(
            conn, document["store_id"], document["warehouse_id"], key,
            merged=bool(_recorded_stock_mode(document)),
        )
        raise StocktakeError(
            "该商品在录入后已由另一张盘点单调整，请刷新账面数量并重新盘点此行",
            409, code="STOCKTAKE_ALREADY_ADJUSTED", itemId=conflict["id"],
            currentBookQuantity=float(book), conflictingDocumentNo=conflict["source_document_no"],
            **_public_key(key),
        )

    _apply_stocktake(conn, document, items)
    conn.execute(
        """
        UPDATE inventory_stocktakes SET status = 'audited', version = version + 1,
            audited_by = ?, audited_at = ? WHERE id = ? AND status = 'draft'
        """,
        (current_identity(), _now(), document["id"]),
    )
    return _stocktake_row(conn, document["id"])


@inventory_stocktakes_bp.route("/inventory-stocktakes/<int:stocktake_id>/audit", methods=["POST"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
@require_admin_permission(_STOCKTAKE_AUDIT_PERMISSION)
def audit_stocktake(stocktake_id):
    try:
        data = _request_data()
        with get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            document = _stocktake_row(conn, stocktake_id)
            _check_document_version(data, document, required=True, allow_retry=document["status"] == "audited")
            if document["status"] == "audited":
                return jsonify({"success": True, "message": "盘点单已审核", "stocktake": _serialize(conn, document)})
            merged = attribute_stock_merged(conn)
            _check_stock_mode(data, merged, _document_stock_mode(conn, document))
            updated = _audit_document(conn, document)
            return jsonify({"success": True, "message": "盘点审核成功，差异已调整", "stocktake": _serialize(conn, updated)})
    except StocktakeError as exc:
        return exc.response()
    except Exception as exc:
        return jsonify({"success": False, "message": "盘点审核失败", "detail": str(exc)}), 500


@inventory_stocktakes_bp.route("/inventory-stocktakes/<int:stocktake_id>/un-audit", methods=["POST"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"])
@require_admin_permission('admin.inventory.stocktake.reverse_audit')
def un_audit_stocktake(stocktake_id):
    try:
        data = _request_data()
        with get_db() as conn:
            _ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            document = _stocktake_row(conn, stocktake_id)
            already_reversed = document["status"] == "draft" and bool(document["unaudited_at"])
            _check_document_version(data, document, required=True, allow_retry=already_reversed)
            if document["status"] == "draft":
                if already_reversed:
                    return jsonify({"success": True, "message": "盘点单已反审核", "stocktake": _serialize(conn, document)})
                raise StocktakeError("盘点单尚未审核", 409)
            updated = _reverse_stocktake(conn, document)
            return jsonify({
                "success": True, "message": "盘点单已反审核，盘点差异已冲回",
                "stocktake": _serialize(conn, updated),
            })
    except StocktakeError as exc:
        return exc.response()
    except Exception as exc:
        return jsonify({"success": False, "message": "盘点反审核失败", "detail": str(exc)}), 500
