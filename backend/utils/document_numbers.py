"""Configurable document numbering shared by business document routes."""

import json
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta, timezone

from utils.system_settings import get_setting, set_setting


DOCUMENT_NUMBER_SETTINGS_KEY = "document_numbers.rules"
DATE_PARTS = ("year", "month", "day")
NUMBER_MODES = ("random", "total", "daily")

_DOCUMENT_TYPES = {
    "sales_order": {
        "label": "销售订单", "table": "orders", "column": "order_number",
        "prefix": "ZG", "dateParts": DATE_PARTS, "digits": 3, "mode": "daily",
    },
    "logistics_shipment": {
        "label": "物流发货单", "table": "logistics_shipments", "column": "shipment_no",
        "prefix": "WL", "dateParts": DATE_PARTS, "digits": 3, "mode": "daily",
    },
    "purchase_order": {
        "label": "采购订单", "table": "purchase_orders", "column": "order_no",
        "prefix": "CG", "dateParts": DATE_PARTS, "digits": 4, "mode": "total",
    },
    "purchase_application": {
        "label": "采购申请", "table": "purchase_orders", "column": "order_no",
        "prefix": "CG", "dateParts": DATE_PARTS, "digits": 4, "mode": "total",
    },
    "stock_inbound": {
        "label": "采购入库 / 独立入库", "table": "stock_inbounds", "column": "document_no",
        "prefix": "RK", "dateParts": DATE_PARTS, "digits": 3, "mode": "total",
    },
    "material_outbound": {
        "label": "原材料出库", "table": "material_outbounds", "column": "document_no",
        "prefix": "YLCK", "dateParts": DATE_PARTS, "digits": 4, "mode": "total",
    },
    "inventory_stocktake": {
        "label": "库存盘点单", "table": "inventory_stocktakes", "column": "document_no",
        "prefix": "PD", "dateParts": DATE_PARTS, "digits": 6, "mode": "total",
        "suffixSeparator": "-",
    },
    "warehouse_transfer": {
        "label": "仓库调拨单", "table": "warehouse_transfers", "column": "document_no",
        "prefix": "DBT", "dateParts": DATE_PARTS, "digits": 6, "mode": "total",
    },
    "sales_return": {
        "label": "销售退货单", "table": "return_orders", "column": "return_number",
        "prefix": "TH", "dateParts": DATE_PARTS, "digits": 4, "mode": "daily",
    },
    "purchase_return": {
        "label": "采购退货单", "table": "purchase_returns", "column": "document_no",
        "prefix": "TH", "dateParts": DATE_PARTS, "digits": 3, "mode": "daily",
    },
    "payment_receipt": {
        "label": "收款单", "table": "payment_receipts", "column": "document_no",
        "prefix": "SK", "dateParts": DATE_PARTS, "digits": 3, "mode": "daily",
    },
    "supplier_payment": {
        "label": "供应商付款单", "table": "supplier_payments", "column": "document_no",
        "prefix": "FK", "dateParts": DATE_PARTS, "digits": 3, "mode": "daily",
    },
    "supplier_refund": {
        "label": "供应商退款单", "table": "supplier_refunds", "column": "document_no",
        "prefix": "TK", "dateParts": DATE_PARTS, "digits": 3, "mode": "daily",
    },
    "supplier_reconciliation": {
        "label": "供应商对账单", "table": "supplier_reconciliations", "column": "document_no",
        "prefix": "DZ", "dateParts": DATE_PARTS, "digits": 3, "mode": "daily",
    },
}

_LEGACY_KINDS = {
    "ZG": ("sales_order", "orders", "order_number", "订单"),
    "WL": ("logistics_shipment", "logistics_shipments", "shipment_no", "物流单"),
}
_BUSINESS_TIMEZONE = timezone(timedelta(hours=8))


class DocumentNumberError(ValueError):
    def __init__(self, message, status=400, code="invalid_document_number", suggested_number=None):
        super().__init__(message)
        self.status = status
        self.payload = {
            "success": False,
            "code": code,
            "message": message,
            "suggestedNumber": suggested_number,
        }


def business_now():
    return datetime.now(_BUSINESS_TIMEZONE)


def numbering_date(value, default=None):
    if value is None or value == "":
        return default or business_now().date().isoformat()
    try:
        parsed = date.fromisoformat(value)
        if value == parsed.isoformat():
            return value
    except (TypeError, ValueError):
        pass
    raise DocumentNumberError("请选择有效的单据日期。", code="invalid_document_date")


def entered_number(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise DocumentNumberError("请输入有效的单据编号。")
    return value.strip()


def document_number_types():
    return [
        {"type": key, **_public_rule(key, value)}
        for key, value in _DOCUMENT_TYPES.items()
    ]


def _public_rule(key, rule):
    definition = _DOCUMENT_TYPES[key]
    return {
        "label": definition["label"],
        "prefix": rule["prefix"],
        "dateParts": list(rule["dateParts"]),
        "digits": rule["digits"],
        "mode": rule["mode"],
        **({"suffixSeparator": definition["suffixSeparator"]} if "suffixSeparator" in definition else {}),
    }


def _normalize_rule(rule, default):
    if not isinstance(rule, dict):
        rule = {}
    prefix = rule.get("prefix", default["prefix"])
    if not isinstance(prefix, str):
        raise ValueError("编号前缀必须是字母")
    prefix = prefix.strip().upper()
    if not re.fullmatch(r"[A-Z]{1,12}", prefix):
        raise ValueError("编号前缀只能填写 1 至 12 位英文字母")

    digits = rule.get("digits", default["digits"])
    if isinstance(digits, bool) or not isinstance(digits, int) or not 1 <= digits <= 12:
        raise ValueError("编号位数必须是 1 至 12 的整数")

    mode = rule.get("mode", default["mode"])
    if mode not in NUMBER_MODES:
        raise ValueError("请选择有效的编号排列方式")

    date_parts = rule.get("dateParts", list(default["dateParts"]))
    if not isinstance(date_parts, list) or any(part not in DATE_PARTS for part in date_parts):
        raise ValueError("编号日期格式无效")
    date_parts = [part for part in DATE_PARTS if part in date_parts]
    if mode == "daily" and date_parts != list(DATE_PARTS):
        raise ValueError("当天序号排列必须包含完整年月日，避免跨日期重复编号")
    return {"prefix": prefix, "dateParts": date_parts, "digits": digits, "mode": mode}


def get_document_number_rules(conn=None):
    raw = get_setting(DOCUMENT_NUMBER_SETTINGS_KEY, "{}", conn=conn)
    try:
        stored = json.loads(raw)
    except (TypeError, ValueError):
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    return {
        key: _normalize_rule(stored.get(key), definition)
        for key, definition in _DOCUMENT_TYPES.items()
    }


def save_document_number_rules(conn, rules):
    if not isinstance(rules, list) or not rules:
        raise ValueError("单号规则格式不正确")
    updates = {}
    for item in rules:
        key = item.get("type") if isinstance(item, dict) else None
        if not isinstance(key, str) or key not in _DOCUMENT_TYPES:
            raise ValueError("单号规则包含未知单据类型")
        if key in updates:
            raise ValueError("同一种单据不能重复配置编号规则")
        updates[key] = _normalize_rule(item, _DOCUMENT_TYPES[key])
    # The settings route holds a write transaction while merging submitted rules.
    saved = get_document_number_rules(conn)
    saved.update(updates)
    set_setting(DOCUMENT_NUMBER_SETTINGS_KEY, json.dumps(saved, ensure_ascii=False), conn=conn)
    return saved


def _date_code(day, date_parts):
    try:
        parsed = date.fromisoformat(str(day)[:10])
    except (TypeError, ValueError):
        raise DocumentNumberError("请选择有效的单据日期。", code="invalid_document_date")
    values = {"year": f"{parsed.year:04d}", "month": f"{parsed.month:02d}", "day": f"{parsed.day:02d}"}
    return "".join(values[part] for part in date_parts)


def _number_stem(type_key, rule, day):
    separator = _DOCUMENT_TYPES[type_key].get("suffixSeparator", "")
    return rule["prefix"] + _date_code(day, rule["dateParts"]) + separator


def _number_rows(conn, type_key, stem, *, exclude_id=None):
    definition = _DOCUMENT_TYPES[type_key]
    sql = f"SELECT {definition['column']} FROM {definition['table']} WHERE upper(trim({definition['column']})) GLOB ?"
    params = [stem + "*"]
    if exclude_id is not None:
        sql += " AND id <> ?"
        params.append(exclude_id)
    return {str(row[0]).strip().upper() for row in conn.execute(sql, params)}


def _counter(conn, type_key, scope):
    try:
        row = conn.execute(
            "SELECT sequence FROM document_number_counters WHERE type_key = ? AND scope = ?",
            (type_key, scope),
        ).fetchone()
    except sqlite3.OperationalError as error:
        if "no such table: document_number_counters" not in str(error).lower():
            raise
        return 0
    return int(row[0]) if row else 0


def _save_counter(conn, type_key, scope, sequence):
    try:
        conn.execute(
            """INSERT INTO document_number_counters (type_key, scope, sequence) VALUES (?, ?, ?)
               ON CONFLICT(type_key, scope) DO UPDATE SET sequence = MAX(sequence, excluded.sequence)""",
            (type_key, scope, sequence),
        )
    except sqlite3.OperationalError as error:
        if "no such table: document_number_counters" not in str(error).lower():
            raise


def _total_floor(conn, type_key, rule, sequence_value=None, exclude_id=None):
    """Seed counters from historical numbers without treating date digits as a sequence."""
    definition = _DOCUMENT_TYPES[type_key]
    saved = _counter(conn, type_key, "total")
    if saved:
        return max(saved, int(sequence_value or 1) - 1)
    where = "WHERE id <> ?" if exclude_id is not None else ""
    params = (exclude_id,) if exclude_id is not None else ()
    aggregate = "MAX(id)" if definition["mode"] == "total" else "COUNT(*)"
    previous = conn.execute(
        f"SELECT COALESCE({aggregate}, 0) FROM {definition['table']} {where}", params,
    ).fetchone()[0]
    legacy = _DOCUMENT_TYPES[type_key]
    date_length = sum(4 if part == "year" else 2 for part in legacy["dateParts"])
    separator = re.escape(legacy.get("suffixSeparator", ""))
    matcher = re.compile(
        rf"^{re.escape(legacy['prefix'])}[0-9]{{{date_length}}}{separator}([0-9]{{{legacy['digits']},}})$"
    )
    suffixes = [int(match[1]) for value in _number_rows(conn, type_key, legacy["prefix"], exclude_id=exclude_id)
                if (match := matcher.fullmatch(value))]
    return max(int(previous), int(sequence_value or 1) - 1, max(suffixes or [0]))


def _remember_number(conn, type_key, rule, day, number, *, sequence_value=None, exclude_id=None):
    total = _total_floor(conn, type_key, rule, sequence_value, exclude_id) + 1
    stem = _number_stem(type_key, rule, day)
    suffix = number[len(stem):] if number.startswith(stem) else ""
    if rule["mode"] in {"daily", "total"} and suffix.isascii() and suffix.isdigit():
        sequence = int(suffix)
        if rule["mode"] == "daily":
            _save_counter(conn, type_key, "daily:" + str(day)[:10], sequence)
        else:
            total = max(total, sequence)
    _save_counter(conn, type_key, "total", total)


def configured_document_number(conn, type_key, day, *, sequence_value=None, exclude_id=None, reserve=False):
    """Preview a number, or reserve its counters within the caller's write transaction."""
    if type_key not in _DOCUMENT_TYPES:
        raise ValueError("未知单据类型")
    rule = get_document_number_rules(conn)[type_key]
    stem = _number_stem(type_key, rule, day)
    used = _number_rows(conn, type_key, stem, exclude_id=exclude_id)
    if type_key in {"sales_order", "logistics_shipment"}:
        used.update(str(row[0]).strip().upper() for row in conn.execute(
            "SELECT number FROM issued_document_numbers WHERE number GLOB ?", (stem + "*",)
        ))

    if rule["mode"] == "random":
        upper = 10 ** rule["digits"]
        for _ in range(32):
            number = f"{stem}{secrets.randbelow(upper):0{rule['digits']}d}"
            if number.upper() not in used:
                break
        else:
            # A full random space must be distinguished from repeated random collisions.
            occupied = sorted(int(value[len(stem):]) for value in used
                              if re.fullmatch(rf"{re.escape(stem)}[0-9]{{{rule['digits']}}}", value))
            sequence = 0
            for value in occupied:
                if value > sequence:
                    break
                sequence = value + 1
            if sequence >= upper:
                raise DocumentNumberError("随机编号已用完，请增加编号位数。", 409, "document_numbers_exhausted")
            number = f"{stem}{sequence:0{rule['digits']}d}"
    elif rule["mode"] == "daily":
        matcher = re.compile(rf"^{re.escape(stem)}([0-9]+)$")
        previous = [int(match.group(1)) for value in used if (match := matcher.fullmatch(value))]
        sequence = max(max(previous or [0]), _counter(conn, type_key, "daily:" + str(day)[:10])) + 1
        number = f"{stem}{sequence:0{rule['digits']}d}"
    else:
        sequence = _total_floor(conn, type_key, rule, sequence_value, exclude_id) + 1
        number = f"{stem}{sequence:0{rule['digits']}d}"
        while number in used:
            sequence += 1
            number = f"{stem}{sequence:0{rule['digits']}d}"
    if reserve:
        _remember_number(conn, type_key, rule, day, number, sequence_value=sequence_value, exclude_id=exclude_id)
    return number


def next_document_number(conn, kind, day):
    try:
        type_key = _LEGACY_KINDS[kind][0]
    except KeyError:
        raise ValueError("未知单据类型")
    return configured_document_number(conn, type_key, day)


def claim_document_number(conn, kind, day, value, *, allow_custom=False):
    """Check and reserve sales or logistics numbers inside the write transaction."""
    try:
        type_key, table, column, label = _LEGACY_KINDS[kind]
    except KeyError:
        raise ValueError("未知单据类型")
    number = entered_number(value)
    if not number and allow_custom:
        return ""
    rule = get_document_number_rules(conn)[type_key]
    if number:
        normalized = number.upper()
        already_used = conn.execute(
            f"""SELECT 1 FROM issued_document_numbers WHERE number = ?
                UNION ALL SELECT 1 FROM {table} WHERE upper(trim({column})) = ? LIMIT 1""",
            (normalized, normalized),
        ).fetchone()
        if already_used:
            raise DocumentNumberError(
                f"{label}编号重复了，请重新输入。",
                409, "duplicate_document_number", next_document_number(conn, kind, day),
            )
        if not allow_custom:
            stem = rule["prefix"] + _date_code(day, rule["dateParts"])
            width = str(rule["digits"]) + ("," if rule["mode"] != "random" else "")
            matches = re.fullmatch(rf"{re.escape(stem)}([0-9]{{{width}}})", normalized)
            if not matches or (rule["mode"] != "random" and int(matches[1]) == 0):
                raise DocumentNumberError(
                    f"编号与当前{label}规则不符，请重新获取单号。",
                    suggested_number=next_document_number(conn, kind, day),
                )
        number = normalized
    else:
        number = next_document_number(conn, kind, day)

    _remember_number(conn, type_key, rule, day, number)
    conn.execute("INSERT INTO issued_document_numbers (number) VALUES (?)", (number.upper(),))
    return number
