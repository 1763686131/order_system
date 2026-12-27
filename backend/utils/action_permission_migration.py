"""One-time conversion of legacy page access to explicit action grants."""

from utils.permission_catalog import LEGACY_ACTION_PERMISSION_MAPPINGS


MIGRATION_KEY = "admin_component_action_permissions_v1"


def migrate_action_permissions(conn):
    """Run in the schema transaction after legacy permissions have been seeded."""
    marker = conn.execute(
        "INSERT OR IGNORE INTO system_meta (setting_key, setting_value) VALUES (?, '1')",
        (MIGRATION_KEY,),
    )
    if marker.rowcount == 0:
        return

    # Snapshot all original links before adding grants so mappings cannot cascade.
    role_codes = {}
    for role_id, code in conn.execute("""
        SELECT role_permissions.role_id, permissions.code
        FROM role_permissions JOIN permissions ON permissions.id = role_permissions.permission_id
    """):
        role_codes.setdefault(role_id, set()).add(code)
    permission_ids = dict(conn.execute("SELECT code, id FROM permissions"))
    affected_roles = set()
    for role_id, codes in role_codes.items():
        targets = {target for source, target in LEGACY_ACTION_PERMISSION_MAPPINGS if source in codes}
        for code in targets - codes:
            conn.execute("INSERT OR IGNORE INTO role_permissions (role_id, permission_id) VALUES (?, ?)",
                         (role_id, permission_ids[code]))
            affected_roles.add(role_id)

    if affected_roles:
        placeholders = ",".join("?" for _ in affected_roles)
        conn.execute(f"""
            UPDATE users SET permission_version = permission_version + 1, updated_at = CURRENT_TIMESTAMP
            WHERE id IN (
                SELECT employees.user_id FROM employees
                JOIN employee_roles ON employee_roles.employee_id = employees.id
                WHERE employee_roles.role_id IN ({placeholders})
            )
        """, tuple(affected_roles))
