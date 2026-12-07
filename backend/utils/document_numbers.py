"""Daily numbering shared by sales orders and standalone shipments."""

import re
from datetime import date, datetime, timedelta, timezone


_NUMBER_COLUMNS = {
    "ZG": ("orders", "order_number", "订单"),
    "WL": ("logistics_shipments", "shipment_no", "物流单"),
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


def next_document_number(conn, kind, day):
    table, column, _ = _NUMBER_COLUMNS[kind]
    prefix = f"{kind}{day.replace('-', '')}"
    start, end = f"{prefix}001", f"{prefix}999"
    issued = {
        row[0]
        for row in conn.execute(
            f"""
            SELECT number FROM issued_document_numbers WHERE number BETWEEN ? AND ?
            UNION
            SELECT upper(trim({column})) FROM {table}
            WHERE upper(trim({column})) BETWEEN ? AND ?
            """,
            (start, end, start, end),
        )
    }
    for sequence in range(1, 1000):
        number = f"{prefix}{sequence:03d}"
        if number not in issued:
            return number
    return None


def claim_document_number(conn, kind, day, value, *, allow_custom=False):
    """Check and record a number inside the caller's immediate write transaction."""
    table, column, label = _NUMBER_COLUMNS[kind]
    number = entered_number(value)
    if number:
        normalized = number.upper()
        already_used = conn.execute(
            f"""
            SELECT 1 FROM issued_document_numbers WHERE number = ?
            UNION ALL
            SELECT 1 FROM {table} WHERE upper(trim({column})) = ?
            LIMIT 1
            """,
            (normalized, normalized),
        ).fetchone()
        if already_used:
            raise DocumentNumberError(
                f"{label}编号重复了，请重新输入。",
                409, "duplicate_document_number", next_document_number(conn, kind, day),
            )
        if not allow_custom:
            prefix = f"{kind}{day.replace('-', '')}"
            if not re.fullmatch(f"{prefix}[0-9]{{3}}", normalized) or normalized.endswith("000"):
                raise DocumentNumberError(
                    f"编号应由 {kind}、单据日期和 001 至 999 的三位序号组成，请重新输入。",
                    suggested_number=next_document_number(conn, kind, day),
                )
            number = normalized
    elif allow_custom:
        return ""
    else:
        number = next_document_number(conn, kind, day)
        if number is None:
            raise DocumentNumberError(f"{day} 的{label}编号已用完。", 409, "document_numbers_exhausted")

    if re.fullmatch(f"{kind}[0-9]{{11}}", number.upper()):
        conn.execute("INSERT INTO issued_document_numbers (number) VALUES (?)", (number.upper(),))
    return number
