"""Store visibility for business reads in the admin workspace."""

from flask import has_request_context, request


ORDER_STORE_ID_SQL = "COALESCE(NULLIF(store_id, ''), CASE type WHEN 0 THEN 2 WHEN 1 THEN 1 WHEN 2 THEN 2 END)"


def active_stores_only():
    return has_request_context() and request.args.get('activeStoresOnly') == '1'


def active_store_sql(store_column):
    # NULL denotes records shared across stores. Column expressions come from callers.
    return f" AND ({store_column} IS NULL OR {store_column} IN (SELECT id FROM stores WHERE status = 'active'))"


def store_visibility_sql(store_column):
    return active_store_sql(store_column) if active_stores_only() else ''


def store_is_visible(conn, store_id):
    if not active_stores_only() or request.method not in ('GET', 'HEAD') or store_id in (None, ''):
        return True
    return conn.execute(
        "SELECT 1 FROM stores WHERE id = ? AND status = 'active'", (store_id,),
    ).fetchone() is not None
