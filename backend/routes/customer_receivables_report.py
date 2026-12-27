"""Read-only customer receivable aging and period snapshot report."""

from datetime import date, datetime
from decimal import Decimal

from flask import Blueprint, jsonify, request

from utils.access_scope import accessible_scope_ids, can_access_scope
from utils.auth import admin_permission_granted, get_current_user, require_admin_permission
from utils.customer_receivables import HIDDEN_CUSTOMER_TRANSACTIONS_SQL, get_open_receivable_documents_as_of
from utils.db import get_db
from utils.permission_catalog import ADMIN_ROUTE_BRANCH_PERMISSIONS
from utils.store_visibility import store_visibility_sql


customer_receivables_report_bp = Blueprint(
    "customer_receivables_report",
    __name__,
    url_prefix="/api/customer-receivables",
)


def _parse_date(value, field):
    try:
        return date.fromisoformat(str(value or ""))
    except ValueError:
        raise ValueError(f"{field}必须是有效日期")


def _money(value):
    return round(float(value or 0), 2)


def _aging(documents, cutoff):
    result = {"days0To30": 0.0, "days31To60": 0.0, "days61To90": 0.0, "days90Plus": 0.0}
    items = []
    for document in documents:
        item = dict(document)
        try:
            document_date = date.fromisoformat(str(item.get("documentDate") or "")[:10])
        except ValueError:
            item["ageDays"] = None
            item["agingBucket"] = "unknown"
            items.append(item)
            continue
        age = max((cutoff - document_date).days, 0)
        if age <= 30:
            bucket = "days0To30"
        elif age <= 60:
            bucket = "days31To60"
        elif age <= 90:
            bucket = "days61To90"
        else:
            bucket = "days90Plus"
        item["ageDays"] = age
        item["agingBucket"] = bucket
        result[bucket] = _money(result[bucket] + item["outstandingAmount"])
        items.append(item)
    return result, items


def _period_activity(conn, customer_id, period_start, as_of, opening_date, initial_receivable, *, active_only=False):
    """Aggregate signed ledger changes by their effective business date."""
    hidden_clause = (
        f" AND t.id NOT IN (SELECT id FROM ({HIDDEN_CUSTOMER_TRANSACTIONS_SQL}) WHERE customer_id = ?)"
        if active_only else ""
    )
    params = (customer_id, customer_id) if active_only else (customer_id,)
    rows = conn.execute(
        f"""SELECT t.id, t.transaction_type, t.receivable_change, t.created_at,
                  o.date AS order_date, p.document_date AS payment_date,
                  r.return_date, r.writeoff_amount, r.status AS return_status
           FROM customer_account_transactions t
           LEFT JOIN orders o ON o.id = t.order_id
           LEFT JOIN payment_receipts p ON p.id = t.payment_id
           LEFT JOIN return_orders r
             ON r.account_transaction_id = t.id OR r.return_number = NULLIF(t.order_number, '')
           WHERE t.customer_id = ? AND t.status = 'active'
             AND t.transaction_type IN ('order_audit', 'customer_payment', 'customer_return')
             {hidden_clause}
           ORDER BY t.created_at, t.id""",
        params,
    ).fetchall()
    increase = Decimal("0.00")
    reduction = Decimal("0.00")
    for row in rows:
        if row["transaction_type"] == "order_audit":
            effective_date = row["order_date"] or row["created_at"] or ""
            change = Decimal(str(row["receivable_change"] or 0))
        elif row["transaction_type"] == "customer_payment":
            effective_date = row["payment_date"] or row["created_at"] or ""
            change = Decimal(str(row["receivable_change"] or 0))
        else:
            if row["return_status"] and row["return_status"] not in ("audited", "completed"):
                continue
            effective_date = row["return_date"] or row["created_at"] or ""
            change = -Decimal(str(row["writeoff_amount"] or 0)) if row["writeoff_amount"] is not None else Decimal(str(row["receivable_change"] or 0))

        effective_day = str(effective_date)[:10]
        if period_start.isoformat() <= effective_day <= as_of.isoformat():
            if change > 0:
                increase += change
            elif change < 0:
                reduction += -change

    initial_amount = Decimal(str(initial_receivable or 0))
    if initial_amount > 0 and period_start.isoformat() <= str(opening_date or "")[:10] <= as_of.isoformat():
        increase += initial_amount
    return _money(increase), _money(reduction)


@customer_receivables_report_bp.route("/snapshot", methods=["GET"])
@require_admin_permission(ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["receivables"])
def customer_receivable_snapshot():
    """Return a read-only as-of aging report and opening/period/closing totals."""
    if request.args.get('export') == '1' and not admin_permission_granted('admin.finance.receivable.export'):
        return jsonify({'success': False, 'message': '没有导出应收账龄快照的权限'}), 403
    raw_as_of = (request.args.get("asOf") or date.today().isoformat()).strip()
    try:
        as_of = _parse_date(raw_as_of, "截止日期")
        raw_start = (request.args.get("periodStart") or f"{as_of.year:04d}-{as_of.month:02d}-01").strip()
        period_start = _parse_date(raw_start, "期间开始日期")
        if period_start > as_of:
            raise ValueError("期间开始日期不能晚于截止日期")
        store_id = request.args.get("storeId", type=int)
        customer_id = request.args.get("customerId", type=int)
    except ValueError as error:
        return jsonify({"success": False, "message": str(error)}), 400

    user = get_current_user()
    allowed_stores = accessible_scope_ids(user, "store")
    if store_id is not None and not can_access_scope(user, "store", store_id):
        return jsonify({"success": False, "message": "无权查看该门店的客户应收"}), 403

    with get_db() as conn:
        filters = ["1 = 1"]
        params = []
        if store_id is not None:
            filters.append("c.store_id = ?")
            params.append(store_id)
        elif allowed_stores is not None:
            if not allowed_stores:
                filters.append("1 = 0")
            else:
                placeholders = ",".join("?" for _ in allowed_stores)
                filters.append(f"c.store_id IN ({placeholders})")
                params.extend(sorted(allowed_stores))
        if customer_id is not None:
            filters.append("c.id = ?")
            params.append(customer_id)
        visibility = store_visibility_sql("c.store_id")
        rows = conn.execute(
            f"""SELECT c.id, c.customer_code, c.customer_name, c.store_id,
                       c.initial_receivable, c.initial_receivable_at, c.created_at,
                       s.name AS store_name
                FROM customers c
                LEFT JOIN stores s ON s.id = c.store_id
                WHERE {' AND '.join(filters)} {visibility}
                  AND c.status = 'active'
                ORDER BY s.name COLLATE NOCASE, c.customer_name COLLATE NOCASE, c.id""",
            params,
        ).fetchall()

        items = []
        for customer in rows:
            opening_cutoff = (period_start.fromordinal(period_start.toordinal() - 1)).isoformat()
            opening_documents = get_open_receivable_documents_as_of(
                conn, customer["id"], opening_cutoff, active_only=request.args.get("activeStoresOnly") == "1"
            ) or []
            closing_documents = get_open_receivable_documents_as_of(
                conn, customer["id"], as_of.isoformat(), active_only=request.args.get("activeStoresOnly") == "1"
            ) or []
            opening_total = _money(sum(Decimal(str(row["outstandingAmount"])) for row in opening_documents))
            closing_total = _money(sum(Decimal(str(row["outstandingAmount"])) for row in closing_documents))
            period_increase, period_reduction = _period_activity(
                conn,
                customer["id"],
                period_start,
                as_of,
                customer["initial_receivable_at"] or customer["created_at"] or "",
                customer["initial_receivable"],
            active_only=request.args.get("activeStoresOnly") == "1",
            )
            aging, documents = _aging(closing_documents, as_of)
            if opening_total == 0 and closing_total == 0 and not documents and not period_increase and not period_reduction:
                continue
            items.append({
                "customerId": customer["id"],
                "customerCode": customer["customer_code"] or "",
                "customerName": customer["customer_name"] or "",
                "storeId": customer["store_id"],
                "storeName": customer["store_name"] or "",
                "openingReceivable": opening_total,
                "periodIncrease": period_increase,
                "periodReduction": period_reduction,
                "periodNetChange": _money(closing_total - opening_total),
                "closingReceivable": closing_total,
                "aging": aging,
                "openDocuments": documents,
            })

    items.sort(key=lambda row: (-row["closingReceivable"], row["customerName"].casefold(), row["customerId"]))
    totals = {
        key: _money(sum(Decimal(str(item[key])) for item in items))
        for key in ("openingReceivable", "periodIncrease", "periodReduction", "periodNetChange", "closingReceivable")
    }
    aging_totals = {
        key: _money(sum(Decimal(str(item["aging"][key])) for item in items))
        for key in ("days0To30", "days31To60", "days61To90", "days90Plus")
    }
    return jsonify({
        "success": True,
        "basis": "每笔订单、收款、退货按来源单据业务日期计入；账龄按未核销应收来源单据日期计算。",
        "periodStart": period_start.isoformat(),
        "asOf": as_of.isoformat(),
        "storeId": store_id,
        "summary": {**totals, "aging": aging_totals},
        "items": items,
        "total": len(items),
    })
