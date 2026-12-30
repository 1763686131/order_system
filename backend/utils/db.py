"""
数据库连接模块（生产环境使用）
"""
import os
import json
import sqlite3
from contextlib import contextmanager
from threading import Lock
from utils.runtime_paths import data_directory

DB_PATH = os.path.join(data_directory(), 'order_system.db')

_schema_lock = Lock()
_schema_ready = False
_units_schema_lock = Lock()
_units_schema_ready = False
_raw_material_schema_lock = Lock()
_raw_material_schema_ready = False
_stock_inbound_schema_lock = Lock()
_stock_inbound_schema_ready = False
_purchase_order_schema_lock = Lock()
_purchase_order_schema_ready = False
_material_outbound_schema_lock = Lock()
_material_outbound_schema_ready = False
_return_schema_lock = Lock()
_return_schema_ready = False
_system_settings_schema_lock = Lock()
_system_settings_schema_ready = False
_logistics_copy_schema_lock = Lock()
_logistics_copy_schema_ready = False
_logistics_export_schema_lock = Lock()
_logistics_export_schema_ready = False
_export_templates_schema_lock = Lock()
_export_templates_schema_ready = False
_user_export_settings_schema_lock = Lock()
_user_export_settings_schema_ready = False
_logistics_shipments_schema_lock = Lock()
_logistics_shipments_schema_ready = False
_document_numbers_schema_lock = Lock()
_document_numbers_schema_ready = False
_bank_accounts_schema_lock = Lock()
_bank_accounts_schema_ready = False
_print_templates_schema_lock = Lock()
_print_templates_schema_ready = False
_auth_schema_lock = Lock()
_auth_schema_ready = False
_messaging_schema_lock = Lock()
_messaging_schema_ready = False
_operation_logs_schema_lock = Lock()
_operation_logs_schema_ready = False
_supplier_finance_schema_lock = Lock()
_supplier_finance_schema_ready = False
_hr_qualifications_schema_lock = Lock()
_hr_qualifications_schema_ready = False

DEFAULT_PACKAGING_NAMES = ('无', '桶装', '纸箱', '托盘', '袋装')
DEFAULT_DEPARTMENT_NAMES = ('仓储部', '财务部', '销售部', '人事行政', '运营部')


def _ensure_auth_schema(conn):
    """Create the new account/role schema and remove the legacy user model."""
    global _auth_schema_ready
    if _auth_schema_ready:
        return

    with _auth_schema_lock:
        if _auth_schema_ready:
            return

        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS system_meta (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        users_exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'"
        ).fetchone()
        legacy_users_removed = False
        if users_exists:
            user_columns = {
                row["name"] for row in cursor.execute("PRAGMA table_info(users)")
            }
            required_columns = {
                "id",
                "username",
                "password_hash",
                "display_name",
                "status",
                "permission_version",
            }
            if not required_columns.issubset(user_columns):
                cursor.execute("DROP TABLE users")
                legacy_users_removed = True

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                display_name TEXT NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                avatar_url TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                must_change_password INTEGER NOT NULL DEFAULT 0,
                last_login_at TEXT,
                permission_version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (status IN ('active', 'disabled'))
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE COLLATE NOCASE,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                is_system INTEGER NOT NULL DEFAULT 0,
                full_access INTEGER NOT NULL DEFAULT 0,
                can_access_admin INTEGER NOT NULL DEFAULT 0,
                long_session INTEGER NOT NULL DEFAULT 1,
                data_scope TEXT NOT NULL DEFAULT 'all',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (status IN ('active', 'disabled'))
            )
            """
        )
        role_columns = {
            row["name"] for row in cursor.execute("PRAGMA table_info(roles)")
        }
        if "can_access_admin" not in role_columns:
            cursor.execute(
                """
                ALTER TABLE roles
                ADD COLUMN can_access_admin INTEGER NOT NULL DEFAULT 0
                """
            )
            cursor.execute(
                """
                UPDATE roles
                SET can_access_admin = CASE WHEN full_access = 1 THEN 1 ELSE 0 END
                """
            )
        if "long_session" not in role_columns:
            cursor.execute(
                """
                ALTER TABLE roles
                ADD COLUMN long_session INTEGER NOT NULL DEFAULT 1
                """
            )
            cursor.execute(
                """
                UPDATE roles
                SET long_session = CASE WHEN full_access = 1 THEN 0 ELSE 1 END
                """
            )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE COLLATE NOCASE,
                name TEXT NOT NULL,
                module_code TEXT NOT NULL,
                module_name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS role_permissions (
                role_id INTEGER NOT NULL,
                permission_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (role_id, permission_id),
                FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE,
                FOREIGN KEY (permission_id) REFERENCES permissions(id) ON DELETE CASCADE
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS user_roles (
                user_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, role_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS departments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                parent_id INTEGER,
                status TEXT NOT NULL DEFAULT 'active',
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (parent_id) REFERENCES departments(id) ON DELETE SET NULL,
                CHECK (status IN ('active', 'disabled'))
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE,
                employee_no TEXT NOT NULL UNIQUE COLLATE NOCASE,
                display_name TEXT NOT NULL,
                avatar_url TEXT NOT NULL DEFAULT '',
                department_id INTEGER,
                department TEXT NOT NULL DEFAULT '',
                position TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                id_card TEXT NOT NULL DEFAULT '',
                current_address TEXT NOT NULL DEFAULT '',
                emergency_contact TEXT NOT NULL DEFAULT '',
                emergency_phone TEXT NOT NULL DEFAULT '',
                employment_status TEXT NOT NULL DEFAULT 'active',
                employment_type TEXT NOT NULL DEFAULT '正式',
                hire_date TEXT,
                account_status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
                CHECK (employment_status IN ('active', 'probation', 'leave', 'resigned')),
                CHECK (account_status IN ('active', 'pending', 'disabled'))
            )
            """
        )
        employee_columns = {
            row["name"] for row in cursor.execute("PRAGMA table_info(employees)")
        }
        if "department_id" not in employee_columns:
            cursor.execute(
                "ALTER TABLE employees ADD COLUMN department_id INTEGER"
            )
        # 人事档案扩展字段：旧数据库通过启动时迁移自动补齐。
        employee_profile_columns = {
            "gender": "TEXT NOT NULL DEFAULT ''",
            "nation": "TEXT NOT NULL DEFAULT ''",
            "birth_date": "TEXT",
            "political_status": "TEXT NOT NULL DEFAULT ''",
            "marital_status": "TEXT NOT NULL DEFAULT ''",
            "health_status": "TEXT NOT NULL DEFAULT ''",
            "native_place": "TEXT NOT NULL DEFAULT ''",
            "residential_address": "TEXT NOT NULL DEFAULT ''",
            "education_level": "TEXT NOT NULL DEFAULT ''",
            "major": "TEXT NOT NULL DEFAULT ''",
            "graduation_school": "TEXT NOT NULL DEFAULT ''",
            "graduation_date": "TEXT",
            "work_years": "TEXT NOT NULL DEFAULT ''",
            "email": "TEXT NOT NULL DEFAULT ''",
        }
        for column, definition in employee_profile_columns.items():
            if column not in employee_columns:
                cursor.execute(
                    f"ALTER TABLE employees ADD COLUMN {column} {definition}"
                )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS employee_departments (
                employee_id INTEGER NOT NULL,
                department_id INTEGER NOT NULL,
                is_primary INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (employee_id, department_id),
                FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE,
                FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE,
                CHECK (is_primary IN (0, 1))
            )
            """
        )

        for sort_order, department_name in enumerate(DEFAULT_DEPARTMENT_NAMES):
            cursor.execute(
                """
                INSERT OR IGNORE INTO departments (name, status, sort_order)
                VALUES (?, 'active', ?)
                """,
                (department_name, sort_order),
            )

        legacy_department_rows = cursor.execute(
            """
            SELECT DISTINCT trim(department) AS name
            FROM employees
            WHERE department IS NOT NULL AND trim(department) <> ''
            """
        ).fetchall()
        next_department_order = cursor.execute(
            "SELECT COALESCE(MAX(sort_order), -1) + 1 AS next_order FROM departments"
        ).fetchone()["next_order"]
        for legacy_department in legacy_department_rows:
            department_name = legacy_department["name"]
            cursor.execute(
                """
                INSERT OR IGNORE INTO departments (name, status, sort_order)
                VALUES (?, 'active', ?)
                """,
                (department_name, next_department_order),
            )
            next_department_order += 1

        cursor.execute(
            """
            UPDATE employees
            SET department_id = (
                SELECT departments.id
                FROM departments
                WHERE departments.name = trim(employees.department) COLLATE NOCASE
            )
            WHERE (department_id IS NULL OR department_id = 0)
              AND department IS NOT NULL
              AND trim(department) <> ''
            """
        )
        cursor.execute(
            """
            UPDATE employees
            SET department = ''
            WHERE department_id IS NOT NULL
            """
        )
        cursor.execute(
            """
            INSERT OR IGNORE INTO employee_departments (employee_id, department_id, is_primary)
            SELECT id, department_id, 1
            FROM employees
            WHERE department_id IS NOT NULL
              AND EXISTS (
                  SELECT 1 FROM departments
                  WHERE departments.id = employees.department_id
              )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_token_hash TEXT NOT NULL UNIQUE,
                user_id INTEGER NOT NULL,
                device_id TEXT NOT NULL DEFAULT '',
                device_name TEXT NOT NULL DEFAULT '',
                session_kind TEXT NOT NULL DEFAULT 'touch',
                browser TEXT NOT NULL DEFAULT '',
                operating_system TEXT NOT NULL DEFAULT '',
                timezone TEXT NOT NULL DEFAULT '',
                user_agent TEXT NOT NULL DEFAULT '',
                ip_address TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT NOT NULL,
                revoked_at TEXT,
                revoked_by INTEGER,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (revoked_by) REFERENCES users(id) ON DELETE SET NULL,
                CHECK (session_kind IN ('admin', 'touch'))
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS employee_roles (
                employee_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (employee_id, role_id),
                FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE,
                FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS role_stores (
                role_id INTEGER NOT NULL,
                store_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (role_id, store_id),
                FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS role_warehouses (
                role_id INTEGER NOT NULL,
                warehouse_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (role_id, warehouse_id),
                FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE
            )
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_users_status ON users(status)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_user_roles_role ON user_roles(role_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_employees_user ON employees(user_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_employees_department "
            "ON employees(department_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_employee_departments_department "
            "ON employee_departments(department_id, employee_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_employee_departments_employee "
            "ON employee_departments(employee_id, is_primary DESC)"
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_auth_sessions_user
            ON auth_sessions(user_id, last_seen_at DESC)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_auth_sessions_active
            ON auth_sessions(revoked_at, expires_at)
            """
        )
        cursor.execute(
            """
            DELETE FROM auth_sessions
            WHERE device_id <> ''
              AND id NOT IN (
                  SELECT MAX(id)
                  FROM auth_sessions
                  WHERE device_id <> ''
                  GROUP BY user_id, device_id
              )
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_auth_sessions_user_device
            ON auth_sessions(user_id, device_id)
            WHERE device_id <> ''
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_employee_roles_role
            ON employee_roles(role_id)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_role_permissions_permission
            ON role_permissions(permission_id)
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_role_stores_store ON role_stores(store_id)"
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_role_warehouses_warehouse
            ON role_warehouses(warehouse_id)
            """
        )

        orphan_users = cursor.execute(
            """
            SELECT users.id, users.display_name, users.avatar_url, users.status
            FROM users
            LEFT JOIN employees ON employees.user_id = users.id
            WHERE employees.id IS NULL
            ORDER BY users.id
            """
        ).fetchall()
        employee_sequence = int(
            cursor.execute(
                "SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM employees"
            ).fetchone()["next_id"]
        )
        for user in orphan_users:
            while True:
                employee_no = f"E-{employee_sequence:04d}"
                employee_sequence += 1
                if not cursor.execute(
                    """
                    SELECT 1 FROM employees
                    WHERE employee_no = ? COLLATE NOCASE
                    """,
                    (employee_no,),
                ).fetchone():
                    break
            cursor.execute(
                """
                INSERT INTO employees (
                    user_id, employee_no, display_name, avatar_url,
                    employment_status, employment_type, account_status,
                    created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, 'active', '正式', ?,
                    CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                )
                """,
                (
                    user["id"],
                    employee_no,
                    user["display_name"],
                    user["avatar_url"] or "",
                    "active" if user["status"] == "active" else "disabled",
                ),
            )

        cursor.execute(
            """
            INSERT OR IGNORE INTO employee_roles (employee_id, role_id, created_at)
            SELECT employees.id, user_roles.role_id, user_roles.created_at
            FROM user_roles
            INNER JOIN employees ON employees.user_id = user_roles.user_id
            """
        )
        cursor.execute("DELETE FROM user_roles")

        from utils.permission_catalog import (
            ADMIN_LOGISTICS_COPY_PERMISSIONS,
            ADMIN_ROUTE_BRANCH_PERMISSIONS,
            ADMIN_ROUTE_BRANCH_PARENT_MAP,
            PERMISSION_MODULES,
        )

        sort_order = 0
        for module in PERMISSION_MODULES:
            for permission in module["permissions"]:
                sort_order += 1
                cursor.execute(
                    """
                    INSERT INTO permissions (
                        code, name, module_code, module_name,
                        description, sort_order, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(code) DO UPDATE SET
                        name = excluded.name,
                        module_code = excluded.module_code,
                        module_name = excluded.module_name,
                        description = excluded.description,
                        sort_order = excluded.sort_order,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (
                        permission["code"],
                        permission["name"],
                        module["code"],
                        module["name"],
                        permission.get("description", ""),
                        sort_order,
                    ),
                )

        product_inventory_permission_mappings = (
            (
                "admin.route.products.list",
                ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["products"],
            ),
            (
                "admin.route.products.materials",
                ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["materials"],
            ),
        )
        for old_code, inventory_code in product_inventory_permission_mappings:
            cursor.execute(
                """
                INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
                SELECT old_links.role_id, inventory_permissions.id
                FROM role_permissions AS old_links
                INNER JOIN permissions AS old_permissions
                    ON old_permissions.id = old_links.permission_id
                CROSS JOIN permissions AS inventory_permissions
                WHERE old_permissions.code IN (?, 'admin.route.products')
                  AND inventory_permissions.code = ?
                """,
                (old_code, inventory_code),
            )

        retired_product_permission_codes = (
            "admin.route.products",
            "admin.route.products.list",
            "admin.route.products.materials",
        )
        retired_product_placeholders = ",".join(
            "?" for _ in retired_product_permission_codes
        )
        cursor.execute(
            f"""
            DELETE FROM role_permissions
            WHERE permission_id IN (
                SELECT id
                FROM permissions
                WHERE code IN ({retired_product_placeholders})
            )
            """,
            retired_product_permission_codes,
        )
        cursor.execute(
            f"""
            DELETE FROM permissions
            WHERE code IN ({retired_product_placeholders})
            """,
            retired_product_permission_codes,
        )

        cursor.execute(
            """
            DELETE FROM role_permissions WHERE permission_id IN (
                SELECT id FROM permissions WHERE code LIKE 'admin.purchase.expense.%'
            )
            """
        )
        cursor.execute("DELETE FROM permissions WHERE code LIKE 'admin.purchase.expense.%'")

        valid_touch_permission_codes = [
            permission["code"]
            for module in PERMISSION_MODULES
            for permission in module["permissions"]
            if permission["code"].startswith("touch.")
        ]
        if valid_touch_permission_codes:
            placeholders = ",".join("?" for _ in valid_touch_permission_codes)
            cursor.execute(
                f"""
                DELETE FROM permissions
                WHERE code LIKE 'touch.%'
                  AND code NOT IN ({placeholders})
                """,
                valid_touch_permission_codes,
            )

        admin_route_permission_codes = [
            permission["code"]
            for module in PERMISSION_MODULES
            for permission in module["permissions"]
            if permission["code"].startswith("admin.route.")
        ]
        route_permission_migration = cursor.execute(
            """
            SELECT setting_value
            FROM system_meta
            WHERE setting_key = 'admin_route_permissions_v1'
            """
        ).fetchone()
        if not route_permission_migration and admin_route_permission_codes:
            placeholders = ",".join("?" for _ in admin_route_permission_codes)
            cursor.execute(
                f"""
                INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
                SELECT roles.id, permissions.id
                FROM roles
                CROSS JOIN permissions
                WHERE roles.can_access_admin = 1
                  AND roles.full_access = 0
                  AND permissions.code IN ({placeholders})
                """,
                admin_route_permission_codes,
            )
            cursor.execute(
                """
                INSERT INTO system_meta (setting_key, setting_value, updated_at)
                VALUES ('admin_route_permissions_v1', '1', CURRENT_TIMESTAMP)
                """
            )

        route_business_module_migration = cursor.execute(
            """
            SELECT setting_value
            FROM system_meta
            WHERE setting_key = 'admin_route_business_modules_v1'
            """
        ).fetchone()
        if not route_business_module_migration:
            for branch_code, parent_code in ADMIN_ROUTE_BRANCH_PARENT_MAP.items():
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
                    SELECT roles.id, branch_permissions.id
                    FROM roles
                    CROSS JOIN permissions AS branch_permissions
                    WHERE roles.can_access_admin = 1
                      AND roles.full_access = 0
                      AND branch_permissions.code = ?
                      AND EXISTS (
                          SELECT 1
                          FROM role_permissions AS parent_links
                          INNER JOIN permissions AS parent_permissions
                              ON parent_permissions.id = parent_links.permission_id
                          WHERE parent_links.role_id = roles.id
                            AND parent_permissions.code = ?
                      )
                    """,
                    (branch_code, parent_code),
                )
            cursor.execute(
                """
                INSERT INTO system_meta (setting_key, setting_value, updated_at)
                VALUES (
                    'admin_route_business_modules_v1',
                    '1',
                    CURRENT_TIMESTAMP
                )
                """
            )

        copy_permissions_migration = cursor.execute(
            """
            SELECT setting_value FROM system_meta
            WHERE setting_key = 'admin_logistics_copy_permissions_v1'
            """
        ).fetchone()
        if not copy_permissions_migration:
            permission_codes = list(ADMIN_LOGISTICS_COPY_PERMISSIONS.values())
            placeholders = ",".join("?" for _ in permission_codes)
            cursor.execute(
                f"""
                INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
                SELECT roles.id, permissions.id
                FROM roles CROSS JOIN permissions
                WHERE roles.can_access_admin = 1
                  AND roles.full_access = 0
                  AND permissions.code IN ({placeholders})
                """,
                permission_codes,
            )
            cursor.execute(
                """
                INSERT INTO system_meta (setting_key, setting_value, updated_at)
                VALUES ('admin_logistics_copy_permissions_v1', '1', CURRENT_TIMESTAMP)
                """
            )

        admin_sales_order_permission_codes = [
            permission["code"]
            for module in PERMISSION_MODULES
            for permission in module["permissions"]
            if permission["code"].startswith("admin.sales.order.")
        ]
        if admin_sales_order_permission_codes:
            placeholders = ",".join(
                "?" for _ in admin_sales_order_permission_codes
            )
            cursor.execute(
                f"""
                DELETE FROM permissions
                WHERE code LIKE 'admin.sales.order.%'
                  AND code NOT IN ({placeholders})
                """,
                admin_sales_order_permission_codes,
            )

        sales_order_permission_migration = cursor.execute(
            """
            SELECT setting_value
            FROM system_meta
            WHERE setting_key = 'admin_sales_order_permissions_v1'
            """
        ).fetchone()
        if (
            not sales_order_permission_migration
            and admin_sales_order_permission_codes
        ):
            placeholders = ",".join(
                "?" for _ in admin_sales_order_permission_codes
            )
            cursor.execute(
                f"""
                INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
                SELECT roles.id, sales_permissions.id
                FROM roles
                CROSS JOIN permissions AS sales_permissions
                WHERE roles.can_access_admin = 1
                  AND roles.full_access = 0
                  AND sales_permissions.code IN ({placeholders})
                  AND EXISTS (
                      SELECT 1
                      FROM role_permissions AS route_links
                      INNER JOIN permissions AS route_permissions
                          ON route_permissions.id = route_links.permission_id
                      WHERE route_links.role_id = roles.id
                        AND route_permissions.code = ?
                  )
                """,
                (
                    *admin_sales_order_permission_codes,
                    ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["orders"],
                ),
            )
            cursor.execute(
                """
                INSERT INTO system_meta (setting_key, setting_value, updated_at)
                VALUES (
                    'admin_sales_order_permissions_v1',
                    '1',
                    CURRENT_TIMESTAMP
                )
                """
            )

        if admin_route_permission_codes:
            placeholders = ",".join("?" for _ in admin_route_permission_codes)
            cursor.execute(
                f"""
                DELETE FROM permissions
                WHERE code LIKE 'admin.route.%'
                  AND code NOT IN ({placeholders})
                """,
                admin_route_permission_codes,
            )

        cursor.execute(
            """
            INSERT INTO roles (
                code, name, description, status, is_system,
                full_access, can_access_admin, long_session,
                data_scope, updated_at
            ) VALUES (
                'super_admin', '超级管理员', '系统内置最高权限组',
                'active', 1, 1, 1, 0, 'all', CURRENT_TIMESTAMP
            )
            ON CONFLICT(code) DO UPDATE SET
                name = excluded.name,
                description = excluded.description,
                status = 'active',
                is_system = 1,
                full_access = 1,
                can_access_admin = 1,
                long_session = 0,
                data_scope = 'all',
                updated_at = CURRENT_TIMESTAMP
            """
        )

        bootstrap_row = cursor.execute(
            """
            SELECT setting_value
            FROM system_meta
            WHERE setting_key = 'auth_bootstrap_completed'
            """
        ).fetchone()
        if not bootstrap_row:
            user_count = cursor.execute(
                "SELECT COUNT(*) AS total FROM users"
            ).fetchone()["total"]
            bootstrap_value = "0" if legacy_users_removed or user_count == 0 else "1"
            cursor.execute(
                """
                INSERT INTO system_meta (setting_key, setting_value, updated_at)
                VALUES ('auth_bootstrap_completed', ?, CURRENT_TIMESTAMP)
                """,
                (bootstrap_value,),
            )

        cursor.execute(
            """
            INSERT INTO system_meta (setting_key, setting_value, updated_at)
            VALUES ('auth_schema_version', '10', CURRENT_TIMESTAMP)
            ON CONFLICT(setting_key) DO UPDATE SET
                setting_value = excluded.setting_value,
                updated_at = CURRENT_TIMESTAMP
            """
        )

        from utils.avatar_storage import migrate_avatar_data_urls

        migrate_avatar_data_urls(conn)
        _remove_retired_finance_schema(conn)
        conn.commit()
        _auth_schema_ready = True


def _ensure_messaging_schema(conn):
    """Create private messaging, attachment, and notification tables."""
    global _messaging_schema_ready
    if _messaging_schema_ready:
        return

    with _messaging_schema_lock:
        if _messaging_schema_ready:
            return

        cursor = conn.cursor()
        cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS chat_conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_a_id INTEGER NOT NULL,
                employee_b_id INTEGER NOT NULL,
                last_message_id INTEGER,
                last_message_at TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (employee_a_id, employee_b_id),
                CHECK (employee_a_id < employee_b_id),
                FOREIGN KEY (employee_a_id) REFERENCES employees(id) ON DELETE CASCADE,
                FOREIGN KEY (employee_b_id) REFERENCES employees(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                sender_employee_id INTEGER NOT NULL,
                recipient_employee_id INTEGER NOT NULL,
                message_type TEXT NOT NULL DEFAULT 'text',
                content TEXT NOT NULL DEFAULT '',
                client_message_id TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'sent',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                read_at TEXT,
                CHECK (message_type IN ('text', 'server_file')),
                CHECK (status IN ('sent', 'deleted')),
                FOREIGN KEY (conversation_id) REFERENCES chat_conversations(id) ON DELETE CASCADE,
                FOREIGN KEY (sender_employee_id) REFERENCES employees(id) ON DELETE CASCADE,
                FOREIGN KEY (recipient_employee_id) REFERENCES employees(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS chat_attachments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id INTEGER NOT NULL UNIQUE,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                storage_path TEXT NOT NULL UNIQUE,
                file_size INTEGER NOT NULL,
                mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
                sha256 TEXT NOT NULL DEFAULT '',
                transfer_mode TEXT NOT NULL DEFAULT 'server',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (transfer_mode = 'server'),
                FOREIGN KEY (message_id) REFERENCES chat_messages(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS peer_file_transfers (
                id TEXT PRIMARY KEY,
                sender_employee_id INTEGER NOT NULL,
                recipient_employee_id INTEGER NOT NULL,
                file_name TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
                offer_sdp TEXT NOT NULL,
                answer_sdp TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'offered',
                revision INTEGER NOT NULL DEFAULT 1,
                failure_reason TEXT NOT NULL DEFAULT '',
                completion_message_id INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT NOT NULL,
                responded_at TEXT,
                completed_at TEXT,
                CHECK (sender_employee_id <> recipient_employee_id),
                CHECK (file_size > 0),
                CHECK (status IN (
                    'offered', 'accepted', 'transferring', 'completed',
                    'rejected', 'cancelled', 'failed', 'expired'
                )),
                FOREIGN KEY (sender_employee_id) REFERENCES employees(id) ON DELETE CASCADE,
                FOREIGN KEY (recipient_employee_id) REFERENCES employees(id) ON DELETE CASCADE,
                FOREIGN KEY (completion_message_id) REFERENCES chat_messages(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipient_employee_id INTEGER NOT NULL,
                notification_type TEXT NOT NULL DEFAULT 'system',
                title TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                document_type TEXT NOT NULL DEFAULT '',
                document_id TEXT NOT NULL DEFAULT '',
                document_no TEXT NOT NULL DEFAULT '',
                target_json TEXT NOT NULL DEFAULT '{}',
                event_key TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'unread',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                read_at TEXT,
                handled_at TEXT,
                UNIQUE (recipient_employee_id, event_key),
                CHECK (status IN ('unread', 'read', 'handled')),
                FOREIGN KEY (recipient_employee_id) REFERENCES employees(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_chat_messages_conversation
            ON chat_messages(conversation_id, id DESC);
            CREATE INDEX IF NOT EXISTS idx_chat_messages_recipient_unread
            ON chat_messages(recipient_employee_id, read_at, id DESC);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_messages_client_id
            ON chat_messages(sender_employee_id, client_message_id)
            WHERE client_message_id <> '';
            CREATE INDEX IF NOT EXISTS idx_chat_conversations_activity
            ON chat_conversations(last_message_at DESC, id DESC);
            CREATE INDEX IF NOT EXISTS idx_peer_file_transfers_sender
            ON peer_file_transfers(sender_employee_id, updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_peer_file_transfers_recipient
            ON peer_file_transfers(recipient_employee_id, status, updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_notifications_recipient
            ON notifications(recipient_employee_id, status, id DESC);
            """
        )

        from utils.permission_catalog import (
            ADMIN_AUDIT_NOTIFICATION_PERMISSIONS,
            ADMIN_MESSAGE_PERMISSIONS,
            ADMIN_ROUTE_BRANCH_PERMISSIONS,
        )

        messaging_codes = list(ADMIN_MESSAGE_PERMISSIONS.values())
        messaging_migration = cursor.execute(
            """
            SELECT setting_value FROM system_meta
            WHERE setting_key = 'admin_message_permissions_v1'
            """
        ).fetchone()
        if not messaging_migration:
            placeholders = ",".join("?" for _ in messaging_codes)
            cursor.execute(
                f"""
                INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
                SELECT roles.id, permissions.id
                FROM roles CROSS JOIN permissions
                WHERE roles.can_access_admin = 1
                  AND permissions.code IN ({placeholders})
                """,
                messaging_codes,
            )
            cursor.execute(
                """
                INSERT INTO system_meta (setting_key, setting_value, updated_at)
                VALUES ('admin_message_permissions_v1', '1', CURRENT_TIMESTAMP)
                """
            )

        route_mappings = {
            ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"]:
                ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["stock_inbound"],
            ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["material_outbounds"]:
                ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["material_outbound"],
            ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["payment_history"]:
                ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["payment_receipt"],
            ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["returns"]:
                ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["return_order"],
        }
        audit_migration = cursor.execute(
            """
            SELECT setting_value FROM system_meta
            WHERE setting_key = 'admin_audit_notification_permissions_v1'
            """
        ).fetchone()
        if not audit_migration:
            for route_code, audit_code in route_mappings.items():
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
                    SELECT roles.id, audit_permissions.id
                    FROM roles
                    INNER JOIN role_permissions AS route_links
                        ON route_links.role_id = roles.id
                    INNER JOIN permissions AS route_permissions
                        ON route_permissions.id = route_links.permission_id
                    CROSS JOIN permissions AS audit_permissions
                    WHERE roles.can_access_admin = 1
                      AND route_permissions.code = ?
                      AND audit_permissions.code = ?
                    """,
                    (route_code, audit_code),
                )
            cursor.execute(
                """
                INSERT INTO system_meta (setting_key, setting_value, updated_at)
                VALUES (
                    'admin_audit_notification_permissions_v1',
                    '1', CURRENT_TIMESTAMP
                )
                """
            )

        from utils.action_permission_migration import migrate_action_permissions

        migrate_action_permissions(conn)
        conn.commit()
        _messaging_schema_ready = True


def _ensure_units_schema(conn):
    """为单位表增加分组字段，并初始化默认包装。"""
    global _units_schema_ready
    if _units_schema_ready:
        return

    with _units_schema_lock:
        if _units_schema_ready:
            return

        cursor = conn.cursor()
        table_exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'units'"
        ).fetchone()

        if not table_exists:
            cursor.execute(
                """
                CREATE TABLE units (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    unit_type TEXT NOT NULL DEFAULT 'measurement',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        else:
            existing_columns = {
                row["name"] for row in cursor.execute("PRAGMA table_info(units)")
            }
            if "unit_type" not in existing_columns:
                cursor.execute(
                    "ALTER TABLE units ADD COLUMN unit_type TEXT DEFAULT 'measurement'"
                )

        cursor.execute(
            """
            UPDATE units
            SET unit_type = 'measurement'
            WHERE unit_type IS NULL OR trim(unit_type) = ''
            """
        )

        for packaging_name in DEFAULT_PACKAGING_NAMES:
            cursor.execute(
                """
                INSERT INTO units (name, unit_type)
                SELECT ?, 'packaging'
                WHERE NOT EXISTS (
                    SELECT 1 FROM units
                    WHERE name = ? AND unit_type = 'packaging'
                )
                """,
                (packaging_name, packaging_name),
            )

        conn.commit()
        _units_schema_ready = True


def _ensure_hr_reports_schema(conn):
    """创建人事检测报告表"""
    cursor = conn.cursor()

    # 检查表是否存在
    table_exists = cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'hr_reports'"
    ).fetchone()

    if not table_exists:
        cursor.execute("""
            CREATE TABLE hr_reports (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL UNIQUE,
                file_hash TEXT,
                file_size INTEGER,
                file_type TEXT,
                uploader TEXT,
                share_token TEXT,
                share_expire TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        """)

        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_hr_reports_path ON hr_reports(file_path)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_hr_reports_token ON hr_reports(share_token)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_hr_reports_type ON hr_reports(file_type)")

        conn.commit()


def _ensure_hr_qualifications_schema(conn):
    """Store files as ordered, editable title/content pairs."""
    global _hr_qualifications_schema_ready
    if _hr_qualifications_schema_ready:
        return

    with _hr_qualifications_schema_lock:
        if _hr_qualifications_schema_ready:
            return

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS hr_qualification_folders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                created_by TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )

        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(hr_company_qualifications)")
        }
        conn.execute("SAVEPOINT hr_qualification_fields")
        try:
            # Rebuild the certificate-only schema atomically, preserving file IDs and dates.
            legacy_rows = []
            if columns and "fields_json" not in columns:
                legacy_rows = conn.execute(
                    "SELECT * FROM hr_company_qualifications ORDER BY id"
                ).fetchall()
                conn.execute(
                    "ALTER TABLE hr_company_qualifications "
                    "RENAME TO hr_company_qualifications_legacy"
                )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS hr_company_qualifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    folder_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    fields_json TEXT NOT NULL,
                    created_by TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    FOREIGN KEY (folder_id) REFERENCES hr_qualification_folders(id)
                )
                """
            )
            legacy_fields = (
                ("certificate_no", "证书编号"),
                ("company_name", "中文名称"),
                ("certification_basis", "认证依据"),
                ("registered_address", "注册地址"),
                ("audit_address", "审核地址"),
                ("certification_scope", "认证范围"),
                ("issue_date", "发证日期"),
                ("valid_until", "有效日期"),
                ("certificate_status", "证书状态"),
            )
            for row in legacy_rows:
                folder_id = row["folder_id"] if "folder_id" in columns else None
                folder = conn.execute(
                    "SELECT id FROM hr_qualification_folders WHERE id = ?", (folder_id,)
                ).fetchone()
                if not folder:
                    folder_name = str(row["folder_name"] or "").strip() or "未分类"
                    conn.execute(
                        "INSERT INTO hr_qualification_folders (name) VALUES (?) "
                        "ON CONFLICT(name) DO NOTHING",
                        (folder_name,),
                    )
                    folder_id = conn.execute(
                        "SELECT id FROM hr_qualification_folders WHERE name = ? COLLATE NOCASE",
                        (folder_name,),
                    ).fetchone()["id"]
                fields = []
                for column, label in legacy_fields:
                    value = row[column]
                    if column in ("issue_date", "valid_until") and value:
                        parts = value.split("-")
                        if len(parts) == 3 and all(part.isdigit() for part in parts):
                            value = f"{parts[0]}年{int(parts[1])}月{int(parts[2])}日"
                    fields.append({"label": label, "value": value})
                conn.execute(
                    """
                    INSERT INTO hr_company_qualifications
                        (id, folder_id, title, fields_json, created_by, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"], folder_id, row["certificate_no"],
                        json.dumps(fields, ensure_ascii=False), row["created_by"],
                        row["created_at"], row["updated_at"],
                    ),
                )
            if columns and "fields_json" not in columns:
                conn.execute("DROP TABLE hr_company_qualifications_legacy")
            file_columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(hr_company_qualifications)")
            }
            if "share_enabled" not in file_columns:
                conn.execute(
                    "ALTER TABLE hr_company_qualifications "
                    "ADD COLUMN share_enabled INTEGER NOT NULL DEFAULT 0 "
                    "CHECK (share_enabled IN (0, 1))"
                )
            if "share_token" not in file_columns:
                conn.execute(
                    "ALTER TABLE hr_company_qualifications ADD COLUMN share_token TEXT"
                )
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_hr_qualifications_share_token "
                "ON hr_company_qualifications(share_token)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_hr_qualifications_folder_id "
                "ON hr_company_qualifications(folder_id)"
            )
            conn.execute("RELEASE SAVEPOINT hr_qualification_fields")
        except Exception:
            conn.execute("ROLLBACK TO SAVEPOINT hr_qualification_fields")
            conn.execute("RELEASE SAVEPOINT hr_qualification_fields")
            raise
        conn.commit()
        _hr_qualifications_schema_ready = True


def _ensure_system_settings_schema(conn):
    """Create the small key/value store used by server-side system settings."""
    global _system_settings_schema_ready
    if _system_settings_schema_ready:
        return

    with _system_settings_schema_lock:
        if _system_settings_schema_ready:
            return

        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS system_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL DEFAULT '',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_system_settings_updated "
            "ON system_settings(updated_at)"
        )
        conn.commit()
        _system_settings_schema_ready = True


def _ensure_logistics_copy_schema(conn):
    """Store the shared logistics copy layout as one JSON document."""
    global _logistics_copy_schema_ready
    if _logistics_copy_schema_ready:
        return

    with _logistics_copy_schema_lock:
        if _logistics_copy_schema_ready:
            return
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS logistics_copy_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                fields_json TEXT NOT NULL,
                templates_json TEXT,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(logistics_copy_settings)").fetchall()
        }
        if "templates_json" not in columns:
            conn.execute(
                "ALTER TABLE logistics_copy_settings "
                "ADD COLUMN templates_json TEXT"
            )
        conn.commit()
        _logistics_copy_schema_ready = True


def _ensure_logistics_export_schema(conn):
    """Store each account's logistics export layout independently."""
    global _logistics_export_schema_ready
    if _logistics_export_schema_ready:
        return

    with _logistics_export_schema_lock:
        if _logistics_export_schema_ready:
            return
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS logistics_export_settings (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                settings_json TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
        _logistics_export_schema_ready = True


def _ensure_export_templates_schema(conn):
    global _export_templates_schema_ready
    if _export_templates_schema_ready:
        return

    with _export_templates_schema_lock:
        if _export_templates_schema_ready:
            return
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS export_templates (
                id INTEGER PRIMARY KEY,
                scope TEXT NOT NULL,
                draft_json TEXT NOT NULL,
                published_json TEXT,
                revision INTEGER NOT NULL DEFAULT 1,
                version INTEGER NOT NULL DEFAULT 0,
                updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
        _export_templates_schema_ready = True


def _ensure_user_export_settings_schema(conn):
    """Store reusable export layouts per account and export scope."""
    global _user_export_settings_schema_ready
    if _user_export_settings_schema_ready:
        return

    with _user_export_settings_schema_lock:
        if _user_export_settings_schema_ready:
            return
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_export_settings (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                scope TEXT NOT NULL,
                settings_json TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, scope)
            )
            """
        )
        conn.commit()
        _user_export_settings_schema_ready = True


def _ensure_bank_accounts_schema(conn):
    """Create the bank account table used by settlement-account selectors."""
    global _bank_accounts_schema_ready
    if _bank_accounts_schema_ready:
        return

    with _bank_accounts_schema_lock:
        if _bank_accounts_schema_ready:
            return

        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS bank_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL,
                account_name TEXT NOT NULL,
                account_number TEXT NOT NULL,
                bank_name TEXT NOT NULL,
                bank_code TEXT NOT NULL DEFAULT '',
                balance REAL NOT NULL DEFAULT 0,
                is_default INTEGER NOT NULL DEFAULT 0,
                card_color TEXT NOT NULL DEFAULT '#1a1a1a',
                card_bg_image TEXT NOT NULL DEFAULT '',
                bank_icon TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT
            )
            """
        )
        columns = {
            row["name"]
            for row in cursor.execute("PRAGMA table_info(bank_accounts)").fetchall()
        }
        if "is_default" not in columns:
            cursor.execute(
                "ALTER TABLE bank_accounts ADD COLUMN is_default INTEGER NOT NULL DEFAULT 0"
            )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_bank_accounts_store
            ON bank_accounts(store_id, is_default DESC, id)
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_bank_accounts_store_number
            ON bank_accounts(store_id, account_number)
            WHERE trim(account_number) <> ''
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_bank_accounts_store_default
            ON bank_accounts(store_id)
            WHERE is_default = 1
            """
        )
        cursor.execute(
            """
            UPDATE bank_accounts
            SET is_default = 1
            WHERE is_default = 0
              AND id IN (
                SELECT MIN(id)
                FROM bank_accounts
                GROUP BY store_id
              )
              AND NOT EXISTS (
                SELECT 1
                FROM bank_accounts existing_default
                WHERE existing_default.store_id = bank_accounts.store_id
                  AND existing_default.is_default = 1
              )
            """
        )
        conn.commit()
        _bank_accounts_schema_ready = True


def _ensure_raw_material_products_schema(conn):
    """创建与成品结构一致、但独立存储的原材料商品表。"""
    global _raw_material_schema_ready
    if _raw_material_schema_ready:
        return

    with _raw_material_schema_lock:
        if _raw_material_schema_ready:
            return

        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS raw_material_products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT,
                name TEXT NOT NULL,
                specification TEXT,
                category INTEGER,
                unit_id INTEGER,
                enable_multi_unit INTEGER DEFAULT 0,
                notes TEXT,
                enabled INTEGER DEFAULT 1,
                warehouse_id INTEGER,
                store_ids TEXT,
                warehouse_categories TEXT,
                unit_conversions TEXT,
                enable_attributes INTEGER DEFAULT 0,
                attribute_combinations TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP
            )
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_raw_material_products_code "
            "ON raw_material_products(code)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_raw_material_products_name "
            "ON raw_material_products(name)"
        )
        conn.commit()
        _raw_material_schema_ready = True


def _ensure_stock_inbound_schema(conn):
    """Create the independent stock-in document, supplier and balance tables."""
    global _stock_inbound_schema_ready
    if _stock_inbound_schema_ready:
        return

    with _stock_inbound_schema_lock:
        if _stock_inbound_schema_ready:
            return

        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS suppliers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supplier_code TEXT,
                supplier_name TEXT NOT NULL,
                store_id INTEGER,
                contact_person TEXT,
                phone TEXT,
                address TEXT,
                tax_number TEXT,
                bank_name TEXT,
                bank_account TEXT,
                remark TEXT,
                payable REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT
            )
            """
        )
        supplier_columns = {
            row['name'] for row in cursor.execute('PRAGMA table_info(suppliers)')
        }
        if 'payable' not in supplier_columns:
            cursor.execute(
                "ALTER TABLE suppliers ADD COLUMN payable REAL NOT NULL DEFAULT 0"
            )
        cursor.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_suppliers_code "
            "ON suppliers(supplier_code) "
            "WHERE supplier_code IS NOT NULL AND trim(supplier_code) <> ''"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_suppliers_store_status "
            "ON suppliers(store_id, status)"
        )

        inbound_definition = """
            (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_no TEXT NOT NULL,
                document_date TEXT,
                receipt_type TEXT NOT NULL,
                store_id INTEGER,
                warehouse_id INTEGER,
                supplier_id INTEGER,
                purchase_order_id INTEGER,
                document_source TEXT NOT NULL DEFAULT 'production',
                source_material_outbound_id INTEGER,
                source_material_outbound_no TEXT NOT NULL DEFAULT '',
                needs_completion INTEGER NOT NULL DEFAULT 0,
                zero_reason TEXT NOT NULL DEFAULT '',
                draft_saved_by TEXT,
                draft_saved_at TEXT,
                submitted_by INTEGER,
                submitted_at TEXT,
                workshop TEXT,
                inspector TEXT,
                quality_no TEXT,
                remark TEXT,
                attachments TEXT,
                status TEXT NOT NULL DEFAULT 'draft',
                total_quantity REAL NOT NULL DEFAULT 0,
                total_tax REAL NOT NULL DEFAULT 0,
                total_amount REAL NOT NULL DEFAULT 0,
                procurement_audited_by TEXT,
                procurement_audited_at TEXT,
                posted_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT
            )
            """
        cursor.execute(f"CREATE TABLE IF NOT EXISTS stock_inbounds {inbound_definition}")
        inbound_columns = {
            row['name'] for row in cursor.execute('PRAGMA table_info(stock_inbounds)')
        }
        if 'document_source' not in inbound_columns:
            cursor.execute(
                "ALTER TABLE stock_inbounds ADD COLUMN document_source TEXT NOT NULL DEFAULT 'production'"
            )
            if 'purchase_order_id' in inbound_columns:
                cursor.execute(
                    """
                    UPDATE stock_inbounds
                    SET document_source = CASE
                        WHEN purchase_order_id IS NOT NULL THEN 'purchase-order'
                        WHEN receipt_type = 'raw-material' THEN 'other'
                        ELSE 'production'
                    END
                    """
                )
            else:
                cursor.execute(
                    """
                    UPDATE stock_inbounds
                    SET document_source = CASE
                        WHEN receipt_type = 'raw-material' THEN 'other'
                        ELSE 'production'
                    END
                    """
                )
        if 'source_material_outbound_id' not in inbound_columns:
            cursor.execute('ALTER TABLE stock_inbounds ADD COLUMN source_material_outbound_id INTEGER')
        if 'source_material_outbound_no' not in inbound_columns:
            cursor.execute("ALTER TABLE stock_inbounds ADD COLUMN source_material_outbound_no TEXT NOT NULL DEFAULT ''")
        if 'needs_completion' not in inbound_columns:
            cursor.execute('ALTER TABLE stock_inbounds ADD COLUMN needs_completion INTEGER NOT NULL DEFAULT 0')
        if 'procurement_audited_by' not in inbound_columns:
            cursor.execute('ALTER TABLE stock_inbounds ADD COLUMN procurement_audited_by TEXT')
        if 'procurement_audited_at' not in inbound_columns:
            cursor.execute('ALTER TABLE stock_inbounds ADD COLUMN procurement_audited_at TEXT')
        number_is_unique = any(
            index['unique'] and [
                column['name']
                for column in cursor.execute(f'PRAGMA index_info("{index["name"]}")')
            ] == ['document_no']
            for index in conn.execute('PRAGMA index_list(stock_inbounds)').fetchall()
        )
        if number_is_unique:
            # Batch IDs remain unique; batches of one purchase share a document number.
            columns = ', '.join(
                f'"{column["name"]}"'
                for column in cursor.execute('PRAGMA table_info(stock_inbounds)')
            )
            sequence = cursor.execute(
                "SELECT seq FROM sqlite_sequence WHERE name = 'stock_inbounds'"
            ).fetchone()
            conn.commit()
            conn.execute('PRAGMA foreign_keys = OFF')
            try:
                conn.execute('BEGIN')
                cursor.execute(f"CREATE TABLE stock_inbounds_batches {inbound_definition}")
                cursor.execute(
                    f'INSERT INTO stock_inbounds_batches ({columns}) '
                    f'SELECT {columns} FROM stock_inbounds'
                )
                cursor.execute('DROP TABLE stock_inbounds')
                cursor.execute('ALTER TABLE stock_inbounds_batches RENAME TO stock_inbounds')
                if sequence:
                    updated_sequence = cursor.execute(
                        "UPDATE sqlite_sequence SET seq = MAX(seq, ?) WHERE name = 'stock_inbounds'",
                        (sequence['seq'],),
                    )
                    if updated_sequence.rowcount == 0:
                        cursor.execute(
                            "INSERT INTO sqlite_sequence (name, seq) VALUES ('stock_inbounds', ?)",
                            (sequence['seq'],),
                        )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.execute('PRAGMA foreign_keys = ON')
        inbound_columns = {row['name'] for row in cursor.execute('PRAGMA table_info(stock_inbounds)')}
        for name, definition in {
            'zero_reason': "TEXT NOT NULL DEFAULT ''", 'draft_saved_by': 'TEXT', 'draft_saved_at': 'TEXT',
            'submitted_by': 'INTEGER', 'submitted_at': 'TEXT',
        }.items():
            if name not in inbound_columns:
                cursor.execute(f'ALTER TABLE stock_inbounds ADD COLUMN {name} {definition}')
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_stock_inbounds_number ON stock_inbounds(document_no)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_stock_inbounds_filter "
            "ON stock_inbounds(receipt_type, status, document_date DESC)"
        )
        cursor.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_stock_inbounds_source_material_outbound "
            "ON stock_inbounds(source_material_outbound_id) "
            "WHERE source_material_outbound_id IS NOT NULL"
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS stock_inbound_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                inbound_id INTEGER NOT NULL,
                line_no INTEGER NOT NULL,
                product_type TEXT NOT NULL,
                product_id INTEGER,
                variant_id INTEGER NOT NULL DEFAULT 0,
                warehouse_id INTEGER,
                product_code TEXT,
                product_name TEXT,
                specification TEXT,
                unit TEXT,
                expected_qty REAL,
                received_qty REAL,
                bin_code TEXT,
                batch_no TEXT,
                unit_price REAL,
                tax_rate REAL NOT NULL DEFAULT 0,
                tax_amount REAL NOT NULL DEFAULT 0,
                total_amount REAL NOT NULL DEFAULT 0,
                remark TEXT,
                FOREIGN KEY(inbound_id) REFERENCES stock_inbounds(id) ON DELETE CASCADE
            )
            """
        )
        inbound_item_columns = {
            row['name'] for row in cursor.execute('PRAGMA table_info(stock_inbound_items)')
        }
        if 'warehouse_id' not in inbound_item_columns:
            cursor.execute('ALTER TABLE stock_inbound_items ADD COLUMN warehouse_id INTEGER')
        if 'variant_id' not in inbound_item_columns:
            cursor.execute('ALTER TABLE stock_inbound_items ADD COLUMN variant_id INTEGER NOT NULL DEFAULT 0')
        if 'variant_name' not in inbound_item_columns:
            cursor.execute("ALTER TABLE stock_inbound_items ADD COLUMN variant_name TEXT NOT NULL DEFAULT ''")
        if 'tax_included_price' not in inbound_item_columns:
            cursor.execute('ALTER TABLE stock_inbound_items ADD COLUMN tax_included_price REAL')
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_stock_inbound_items_inbound "
            "ON stock_inbound_items(inbound_id, line_no)"
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS stock_balances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_type TEXT NOT NULL,
                product_id INTEGER NOT NULL,
                variant_id INTEGER NOT NULL DEFAULT 0,
                warehouse_id INTEGER NOT NULL DEFAULT 0,
                store_id INTEGER NOT NULL DEFAULT 0,
                bin_code TEXT NOT NULL DEFAULT '',
                batch_no TEXT NOT NULL DEFAULT '',
                quantity REAL NOT NULL DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
            )
            """
        )
        balance_columns = {
            row['name'] for row in cursor.execute('PRAGMA table_info(stock_balances)')
        }
        if 'variant_id' not in balance_columns:
            cursor.execute('''
                CREATE TABLE stock_balances_variant_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_type TEXT NOT NULL,
                    product_id INTEGER NOT NULL,
                    variant_id INTEGER NOT NULL DEFAULT 0,
                    warehouse_id INTEGER NOT NULL DEFAULT 0,
                    store_id INTEGER NOT NULL DEFAULT 0,
                    bin_code TEXT NOT NULL DEFAULT '',
                    batch_no TEXT NOT NULL DEFAULT '',
                    quantity REAL NOT NULL DEFAULT 0,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(product_type, product_id, variant_id, warehouse_id, store_id, bin_code, batch_no)
                )
            ''')
            cursor.execute('''
                INSERT INTO stock_balances_variant_new (
                    id, product_type, product_id, variant_id, warehouse_id, store_id,
                    bin_code, batch_no, quantity, updated_at
                )
                SELECT id, product_type, product_id, 0, warehouse_id, store_id,
                    bin_code, batch_no, quantity, updated_at
                FROM stock_balances
            ''')
            cursor.execute('DROP TABLE stock_balances')
            cursor.execute('ALTER TABLE stock_balances_variant_new RENAME TO stock_balances')
        cursor.execute('DROP INDEX IF EXISTS idx_stock_balances_lookup')
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_stock_balances_lookup "
            "ON stock_balances(product_type, product_id, variant_id, warehouse_id)"
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS stock_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                movement_type TEXT NOT NULL,
                receipt_type TEXT NOT NULL,
                source_type TEXT NOT NULL DEFAULT 'legacy',
                source_document_id INTEGER NOT NULL,
                source_document_no TEXT NOT NULL,
                source_item_id INTEGER,
                product_type TEXT NOT NULL,
                product_id INTEGER NOT NULL,
                variant_id INTEGER NOT NULL DEFAULT 0,
                warehouse_id INTEGER NOT NULL DEFAULT 0,
                store_id INTEGER NOT NULL DEFAULT 0,
                bin_code TEXT NOT NULL DEFAULT '',
                batch_no TEXT NOT NULL DEFAULT '',
                quantity REAL NOT NULL,
                unit_price REAL,
                tax_rate REAL,
                total_amount REAL,
                reversal_of_movement_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        movement_columns = {
            row['name'] for row in cursor.execute('PRAGMA table_info(stock_movements)')
        }
        if 'source_type' not in movement_columns:
            cursor.execute(
                "ALTER TABLE stock_movements ADD COLUMN source_type TEXT NOT NULL DEFAULT 'legacy'"
            )
        if 'variant_id' not in movement_columns:
            cursor.execute('ALTER TABLE stock_movements ADD COLUMN variant_id INTEGER NOT NULL DEFAULT 0')
        if 'reversal_of_movement_id' not in movement_columns:
            cursor.execute('ALTER TABLE stock_movements ADD COLUMN reversal_of_movement_id INTEGER')
        cursor.execute(
            'CREATE UNIQUE INDEX IF NOT EXISTS idx_stock_movements_reversal_of '
            'ON stock_movements(reversal_of_movement_id) WHERE reversal_of_movement_id IS NOT NULL'
        )
        cursor.execute('DROP INDEX IF EXISTS idx_stock_movements_product')
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_stock_movements_product "
            "ON stock_movements(product_type, product_id, variant_id, warehouse_id, created_at DESC)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_stock_movements_source "
            "ON stock_movements(source_type, movement_type, source_document_id)"
        )
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS inventory_document_workflow (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_type TEXT NOT NULL,
                document_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                actor_id INTEGER,
                actor TEXT NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                version INTEGER,
                snapshot_json TEXT,
                created_at TEXT NOT NULL
            )
        ''')
        cursor.execute(
            'CREATE INDEX IF NOT EXISTS idx_inventory_document_workflow_document '
            'ON inventory_document_workflow(document_type, document_id, id)'
        )
        from utils.sales_stock import ensure_schema
        ensure_schema(conn)
        conn.commit()
        _stock_inbound_schema_ready = True


def _ensure_purchase_order_schema(conn):
    """Create purchase order masters/details and link them to inbound documents."""
    global _purchase_order_schema_ready
    if _purchase_order_schema_ready:
        return

    with _purchase_order_schema_lock:
        if _purchase_order_schema_ready:
            return

        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS purchase_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_no TEXT NOT NULL UNIQUE,
                order_date TEXT NOT NULL,
                expected_date TEXT,
                store_id INTEGER,
                supplier_id INTEGER,
                remark TEXT,
                purchaser TEXT,
                creator TEXT,
                payment_amount REAL,
                other_fees REAL NOT NULL DEFAULT 0,
                settlement_account TEXT,
                current_payment REAL NOT NULL DEFAULT 0,
                invoice_required INTEGER NOT NULL DEFAULT 0,
                payment_method TEXT NOT NULL DEFAULT '',
                payment_account_id INTEGER,
                source_type TEXT NOT NULL DEFAULT 'purchase-order',
                status TEXT NOT NULL DEFAULT 'draft',
                total_quantity REAL NOT NULL DEFAULT 0,
                total_amount REAL NOT NULL DEFAULT 0,
                audited_by TEXT,
                audited_at TEXT,
                created_by TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT
            )
            """
        )
        purchase_order_columns = {
            row['name']: row for row in cursor.execute('PRAGMA table_info(purchase_orders)')
        }
        if purchase_order_columns.get('supplier_id') is not None and purchase_order_columns['supplier_id']['notnull']:
            # The original draft schema required one supplier at master level.
            # Rebuild it once so supplier selection can live on each detail line.
            item_table_exists = cursor.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'purchase_order_items'"
            ).fetchone() is not None
            item_columns = (
                {row['name'] for row in cursor.execute('PRAGMA table_info(purchase_order_items)')}
                if item_table_exists else set()
            )
            item_supplier_select = 'supplier_id' if 'supplier_id' in item_columns else 'NULL'
            item_warehouse_select = 'warehouse_id' if 'warehouse_id' in item_columns else 'NULL'
            conn.execute('PRAGMA foreign_keys = OFF')
            cursor.execute('DROP INDEX IF EXISTS idx_purchase_orders_status_date')
            cursor.execute('DROP INDEX IF EXISTS idx_purchase_orders_supplier')
            cursor.execute('DROP INDEX IF EXISTS idx_purchase_order_items_order')
            if item_table_exists:
                cursor.execute('ALTER TABLE purchase_order_items RENAME TO purchase_order_items_legacy')
            cursor.execute('ALTER TABLE purchase_orders RENAME TO purchase_orders_legacy')
            cursor.execute(
                '''
                CREATE TABLE purchase_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_no TEXT NOT NULL UNIQUE,
                    order_date TEXT NOT NULL,
                    expected_date TEXT,
                    store_id INTEGER,
                    supplier_id INTEGER,
                    remark TEXT,
                    purchaser TEXT,
                    creator TEXT,
                    payment_amount REAL,
                    other_fees REAL NOT NULL DEFAULT 0,
                    settlement_account TEXT,
                    current_payment REAL NOT NULL DEFAULT 0,
                    invoice_required INTEGER NOT NULL DEFAULT 0,
                    payment_method TEXT NOT NULL DEFAULT '',
                    payment_account_id INTEGER,
                    status TEXT NOT NULL DEFAULT 'draft',
                    total_quantity REAL NOT NULL DEFAULT 0,
                    total_amount REAL NOT NULL DEFAULT 0,
                    audited_by TEXT,
                    audited_at TEXT,
                    created_by TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT
                )
                '''
            )
            cursor.execute(
                '''
                INSERT INTO purchase_orders (
                    id, order_no, order_date, expected_date, store_id, supplier_id,
                    remark, purchaser, creator, payment_amount, other_fees,
                    settlement_account, current_payment, invoice_required, payment_method,
                    payment_account_id, status, total_quantity,
                    total_amount, audited_by, audited_at, created_by, created_at, updated_at
                )
                SELECT id, order_no, order_date, expected_date, store_id, supplier_id,
                       remark, NULL, NULL, NULL, 0, NULL, 0, 0, '', NULL, status, total_quantity,
                       total_amount, audited_by, audited_at, created_by, created_at, updated_at
                FROM purchase_orders_legacy
                '''
            )
            if item_table_exists:
                cursor.execute(
                    '''
                    CREATE TABLE purchase_order_items (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        order_id INTEGER NOT NULL,
                        line_no INTEGER NOT NULL,
                        product_type TEXT NOT NULL DEFAULT 'raw-material',
                        product_id INTEGER,
                        supplier_id INTEGER,
                        warehouse_id INTEGER,
                        category_id INTEGER,
                        category_name TEXT,
                        product_code TEXT,
                        product_name TEXT,
                        specification TEXT,
                        unit TEXT,
                        ordered_qty REAL NOT NULL DEFAULT 0,
                        received_qty REAL NOT NULL DEFAULT 0,
                        unit_price REAL,
                        amount REAL,
                        remark TEXT,
                        FOREIGN KEY(order_id) REFERENCES purchase_orders(id) ON DELETE CASCADE
                    )
                    '''
                )
                cursor.execute(
                    f'''
                    INSERT INTO purchase_order_items (
                        id, order_id, line_no, product_type, product_id, supplier_id, warehouse_id,
                        product_code, product_name, specification, unit, ordered_qty,
                        received_qty, unit_price, amount, remark
                    )
                    SELECT id, order_id, line_no, product_type, product_id,
                           {item_supplier_select}, {item_warehouse_select}, product_code, product_name,
                           specification, unit, ordered_qty, received_qty,
                           unit_price, amount, remark
                    FROM purchase_order_items_legacy
                    '''
                )
                cursor.execute('DROP TABLE purchase_order_items_legacy')
            cursor.execute('DROP TABLE purchase_orders_legacy')
            conn.commit()
            conn.execute('PRAGMA foreign_keys = ON')
        purchase_order_columns = {
            row['name']: row for row in cursor.execute('PRAGMA table_info(purchase_orders)')
        }
        purchase_order_migrations = {
            'purchaser': "ALTER TABLE purchase_orders ADD COLUMN purchaser TEXT",
            'creator': "ALTER TABLE purchase_orders ADD COLUMN creator TEXT",
            'payment_amount': "ALTER TABLE purchase_orders ADD COLUMN payment_amount REAL",
            'other_fees': "ALTER TABLE purchase_orders ADD COLUMN other_fees REAL NOT NULL DEFAULT 0",
            'settlement_account': "ALTER TABLE purchase_orders ADD COLUMN settlement_account TEXT",
            'current_payment': "ALTER TABLE purchase_orders ADD COLUMN current_payment REAL NOT NULL DEFAULT 0",
            'invoice_required': "ALTER TABLE purchase_orders ADD COLUMN invoice_required INTEGER NOT NULL DEFAULT 0",
            'payment_method': "ALTER TABLE purchase_orders ADD COLUMN payment_method TEXT NOT NULL DEFAULT ''",
            'payment_account_id': "ALTER TABLE purchase_orders ADD COLUMN payment_account_id INTEGER",
            'inbound_deleted_at': "ALTER TABLE purchase_orders ADD COLUMN inbound_deleted_at TEXT",
            'source_type': "ALTER TABLE purchase_orders ADD COLUMN source_type TEXT NOT NULL DEFAULT 'purchase-order'",
        }
        for column, statement in purchase_order_migrations.items():
            if column not in purchase_order_columns:
                cursor.execute(statement)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_purchase_orders_status_date "
            "ON purchase_orders(status, order_date DESC, id DESC)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_purchase_orders_supplier "
            "ON purchase_orders(supplier_id, order_date DESC)"
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS purchase_order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                line_no INTEGER NOT NULL,
                product_type TEXT NOT NULL DEFAULT 'raw-material',
                product_id INTEGER,
                variant_id INTEGER NOT NULL DEFAULT 0,
                supplier_id INTEGER,
                warehouse_id INTEGER,
                category_id INTEGER,
                category_name TEXT,
                product_code TEXT,
                product_name TEXT,
                specification TEXT,
                unit TEXT,
                ordered_qty REAL NOT NULL DEFAULT 0,
                actual_purchase_qty REAL,
                received_qty REAL NOT NULL DEFAULT 0,
                unit_price REAL,
                tax_rate REAL NOT NULL DEFAULT 0,
                tax_amount REAL NOT NULL DEFAULT 0,
                amount REAL,
                remark TEXT,
                FOREIGN KEY(order_id) REFERENCES purchase_orders(id) ON DELETE CASCADE
            )
            """
        )
        purchase_item_columns = {
            row['name'] for row in cursor.execute('PRAGMA table_info(purchase_order_items)')
        }
        if 'supplier_id' not in purchase_item_columns:
            cursor.execute('ALTER TABLE purchase_order_items ADD COLUMN supplier_id INTEGER')
        if 'variant_id' not in purchase_item_columns:
            cursor.execute('ALTER TABLE purchase_order_items ADD COLUMN variant_id INTEGER NOT NULL DEFAULT 0')
        if 'variant_name' not in purchase_item_columns:
            cursor.execute("ALTER TABLE purchase_order_items ADD COLUMN variant_name TEXT NOT NULL DEFAULT ''")
        if 'warehouse_id' not in purchase_item_columns:
            cursor.execute('ALTER TABLE purchase_order_items ADD COLUMN warehouse_id INTEGER')
        if 'category_id' not in purchase_item_columns:
            cursor.execute('ALTER TABLE purchase_order_items ADD COLUMN category_id INTEGER')
        if 'category_name' not in purchase_item_columns:
            cursor.execute('ALTER TABLE purchase_order_items ADD COLUMN category_name TEXT')
        if 'actual_purchase_qty' not in purchase_item_columns:
            cursor.execute('ALTER TABLE purchase_order_items ADD COLUMN actual_purchase_qty REAL')
        if 'tax_rate' not in purchase_item_columns:
            cursor.execute('ALTER TABLE purchase_order_items ADD COLUMN tax_rate REAL NOT NULL DEFAULT 0')
        if 'tax_amount' not in purchase_item_columns:
            cursor.execute('ALTER TABLE purchase_order_items ADD COLUMN tax_amount REAL NOT NULL DEFAULT 0')
        if 'tax_included_price' not in purchase_item_columns:
            cursor.execute('ALTER TABLE purchase_order_items ADD COLUMN tax_included_price REAL')
        cursor.execute(
            '''
            UPDATE purchase_order_items SET supplier_id = (
                SELECT supplier_id FROM purchase_orders WHERE id = purchase_order_items.order_id
            )
            WHERE supplier_id IS NULL AND order_id IN (
                SELECT id FROM purchase_orders WHERE supplier_id IS NOT NULL
            )
            '''
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_purchase_order_items_order "
            "ON purchase_order_items(order_id, line_no, id)"
        )
        inbound_columns = {
            row['name'] for row in cursor.execute('PRAGMA table_info(stock_inbounds)')
        }
        if 'purchase_order_id' not in inbound_columns:
            cursor.execute('ALTER TABLE stock_inbounds ADD COLUMN purchase_order_id INTEGER')
        cursor.execute(
            """
            UPDATE stock_inbounds SET document_source = 'purchase-order'
            WHERE purchase_order_id IS NOT NULL AND document_source <> 'purchase-order'
            """
        )
        inbound_item_columns = {
            row['name'] for row in cursor.execute('PRAGMA table_info(stock_inbound_items)')
        }
        if 'purchase_order_item_id' not in inbound_item_columns:
            cursor.execute('ALTER TABLE stock_inbound_items ADD COLUMN purchase_order_item_id INTEGER')
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_stock_inbounds_purchase_order "
            "ON stock_inbounds(purchase_order_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_stock_inbound_items_purchase_order "
            "ON stock_inbound_items(purchase_order_item_id)"
        )
        conn.commit()
        _purchase_order_schema_ready = True


def _ensure_material_outbound_schema(conn):
    """Create touch-entry material outbound documents and their settings."""
    global _material_outbound_schema_ready
    if _material_outbound_schema_ready:
        return

    with _material_outbound_schema_lock:
        if _material_outbound_schema_ready:
            return

        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS material_outbound_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                default_store_id INTEGER,
                default_warehouse_id INTEGER,
                default_product_id INTEGER,
                allowed_product_ids TEXT NOT NULL DEFAULT '[]',
                deduction_strategy TEXT NOT NULL DEFAULT 'fifo',
                allow_insufficient_draft INTEGER NOT NULL DEFAULT 1,
                show_current_stock INTEGER NOT NULL DEFAULT 1,
                updated_by TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            INSERT OR IGNORE INTO material_outbound_settings (
                id, allowed_product_ids, deduction_strategy,
                allow_insufficient_draft, show_current_stock
            ) VALUES (1, '[]', 'fifo', 1, 1)
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS material_outbounds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_no TEXT NOT NULL UNIQUE,
                document_date TEXT NOT NULL,
                store_id INTEGER NOT NULL,
                store_name TEXT NOT NULL DEFAULT '',
                warehouse_id INTEGER NOT NULL,
                warehouse_name TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'draft',
                total_quantity REAL NOT NULL DEFAULT 0,
                produced_quantity REAL NOT NULL DEFAULT 0,
                touch_produced_quantity REAL,
                remark TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'touch',
                created_by TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                audited_by TEXT,
                audited_at TEXT,
                finished_inbound_id INTEGER,
                finished_product_id INTEGER,
                finished_product_code TEXT NOT NULL DEFAULT '',
                finished_product_name TEXT NOT NULL DEFAULT '',
                finished_product_specification TEXT NOT NULL DEFAULT '',
                finished_product_unit TEXT NOT NULL DEFAULT '',
                finished_warehouse_id INTEGER,
                finished_warehouse_name TEXT NOT NULL DEFAULT '',
                finished_remark TEXT NOT NULL DEFAULT '',
                finished_linked INTEGER NOT NULL DEFAULT 1,
                purpose TEXT,
                legacy_finished_lines TEXT NOT NULL DEFAULT '[]',
                delete_requested_by INTEGER,
                delete_requested_at TEXT,
                voided_at TEXT,
                voided_by TEXT,
                version INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT
            )
            """
        )
        outbound_columns = {
            row["name"]
            for row in cursor.execute("PRAGMA table_info(material_outbounds)")
        }
        outbound_columns_to_add = {
            "touch_produced_quantity": "REAL",
            "finished_inbound_id": "INTEGER",
            "finished_product_id": "INTEGER",
            "finished_product_code": "TEXT NOT NULL DEFAULT ''",
            "finished_product_name": "TEXT NOT NULL DEFAULT ''",
            "finished_product_specification": "TEXT NOT NULL DEFAULT ''",
            "finished_product_unit": "TEXT NOT NULL DEFAULT ''",
            "finished_warehouse_id": "INTEGER",
            "finished_warehouse_name": "TEXT NOT NULL DEFAULT ''",
            "finished_remark": "TEXT NOT NULL DEFAULT ''",
            "finished_linked": "INTEGER NOT NULL DEFAULT 1",
            "purpose": "TEXT",
            "legacy_finished_lines": "TEXT NOT NULL DEFAULT '[]'",
            "delete_requested_by": "INTEGER",
            "delete_requested_at": "TEXT",
            "voided_at": "TEXT",
            "voided_by": "TEXT",
            "version": "INTEGER NOT NULL DEFAULT 0",
        }
        for column, definition in outbound_columns_to_add.items():
            if column not in outbound_columns:
                cursor.execute(
                    f"ALTER TABLE material_outbounds ADD COLUMN {column} {definition}"
                )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_material_outbounds_filter
            ON material_outbounds(status, document_date DESC, id DESC)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_material_outbounds_finished_inbound
            ON material_outbounds(finished_inbound_id)
            """
        )
        # Backfill the explicit source link for receipts generated by the old
        # coupled flow.  Small legacy callers may provide only a partial
        # stock_inbounds fixture, so run this only after the inbound schema has
        # the new source column.
        inbound_columns = {
            row["name"] for row in cursor.execute("PRAGMA table_info(stock_inbounds)")
        }
        if "source_material_outbound_id" in inbound_columns:
            cursor.execute(
                """
                UPDATE stock_inbounds
                SET source_material_outbound_id = (
                    SELECT outbound.id
                    FROM material_outbounds AS outbound
                    WHERE outbound.finished_inbound_id = stock_inbounds.id
                      AND outbound.finished_linked = 1
                    LIMIT 1
                )
                WHERE source_material_outbound_id IS NULL
                  AND EXISTS (
                      SELECT 1
                      FROM material_outbounds AS outbound
                      WHERE outbound.finished_inbound_id = stock_inbounds.id
                        AND outbound.finished_linked = 1
                  )
                """
            )
        if {"source_material_outbound_id", "source_material_outbound_no"}.issubset(inbound_columns):
            cursor.execute(
                """
                UPDATE stock_inbounds
                SET source_material_outbound_no = (
                    SELECT outbound.document_no FROM material_outbounds AS outbound
                    WHERE outbound.id = stock_inbounds.source_material_outbound_id
                )
                WHERE source_material_outbound_no = ''
                  AND EXISTS (
                      SELECT 1 FROM material_outbounds AS outbound
                      WHERE outbound.id = stock_inbounds.source_material_outbound_id
                  )
                """
            )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS material_outbound_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                outbound_id INTEGER NOT NULL,
                line_no INTEGER NOT NULL DEFAULT 1,
                product_id INTEGER NOT NULL,
                product_code TEXT,
                product_name TEXT NOT NULL,
                specification TEXT,
                unit TEXT,
                quantity REAL NOT NULL,
                stock_before REAL,
                stock_after REAL,
                remark TEXT,
                FOREIGN KEY(outbound_id) REFERENCES material_outbounds(id) ON DELETE CASCADE
            )
            """
        )
        outbound_item_columns = {
            row["name"]
            for row in cursor.execute("PRAGMA table_info(material_outbound_items)")
        }
        outbound_item_columns_to_add = {
            "variant_id": "INTEGER NOT NULL DEFAULT 0",
            "variant_name": "TEXT NOT NULL DEFAULT ''",
            "stock_before": "REAL",
            "stock_after": "REAL",
            "finished_product_id": "INTEGER",
            "finished_variant_id": "INTEGER NOT NULL DEFAULT 0",
            "finished_variant_name": "TEXT NOT NULL DEFAULT ''",
            "finished_product_code": "TEXT",
            "finished_product_name": "TEXT",
            "finished_product_specification": "TEXT",
            "finished_product_unit": "TEXT",
            "finished_warehouse_id": "INTEGER",
            "finished_warehouse_name": "TEXT",
            "finished_quantity": "REAL NOT NULL DEFAULT 0",
            "finished_remark": "TEXT",
        }
        for column, definition in outbound_item_columns_to_add.items():
            if column not in outbound_item_columns:
                cursor.execute(
                    f"ALTER TABLE material_outbound_items ADD COLUMN {column} {definition}"
                )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_material_outbound_items_document
            ON material_outbound_items(outbound_id, line_no)
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS material_remark_tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tag TEXT NOT NULL UNIQUE,
                use_count INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT
            )
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_material_remark_tags_usage
            ON material_remark_tags(use_count DESC, updated_at DESC)
            """
        )
        conn.commit()
        _material_outbound_schema_ready = True


def _ensure_print_templates_schema(conn):
    """创建打印模板表"""
    global _print_templates_schema_ready
    if _print_templates_schema_ready:
        return

    with _print_templates_schema_lock:
        if _print_templates_schema_ready:
            return

        cursor = conn.cursor()

        # 检查表是否存在
        table_exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'print_templates'"
        ).fetchone()

        if not table_exists:
            # 创建打印模板表
            cursor.execute('''
                CREATE TABLE print_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    business_type TEXT NOT NULL,
                    paper_type TEXT,
                    page_width INTEGER NOT NULL,
                    page_height INTEGER NOT NULL,
                    is_default INTEGER DEFAULT 0,
                    enabled INTEGER DEFAULT 1,
                    content TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT
                )
            ''')

            # 创建索引
            cursor.execute('''
                CREATE INDEX idx_print_templates_business_type
                ON print_templates(business_type)
            ''')

            cursor.execute('''
                CREATE INDEX idx_print_templates_is_default
                ON print_templates(is_default)
            ''')

            # 插入默认模板
            cursor.execute('''
                INSERT INTO print_templates (
                    name, business_type, paper_type,
                    page_width, page_height, is_default, enabled
                ) VALUES
                ('销售出库单-标准模板', 'sale', '二等分', 210, 140, 1, 1),
                ('采购入库单-标准模板', 'purchase', '二等分', 210, 140, 1, 1),
                ('退货单-标准模板', 'return', '二等分', 210, 140, 1, 1)
            ''')

            conn.commit()

        _print_templates_schema_ready = True


def _ensure_operation_logs_schema(conn):
    """Create the append-oriented operation audit log schema."""
    global _operation_logs_schema_ready
    if _operation_logs_schema_ready:
        return

    with _operation_logs_schema_lock:
        if _operation_logs_schema_ready:
            return

        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS operation_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                actor_user_id INTEGER,
                actor_employee_id INTEGER,
                actor_username TEXT NOT NULL DEFAULT '',
                actor_display_name TEXT NOT NULL DEFAULT '',
                actor_role_names TEXT NOT NULL DEFAULT '[]',
                module_code TEXT NOT NULL,
                module_name TEXT NOT NULL,
                action_code TEXT NOT NULL,
                action_name TEXT NOT NULL,
                target_type TEXT NOT NULL DEFAULT '',
                target_id TEXT NOT NULL DEFAULT '',
                target_label TEXT NOT NULL DEFAULT '',
                request_method TEXT NOT NULL DEFAULT '',
                request_path TEXT NOT NULL DEFAULT '',
                request_id TEXT NOT NULL DEFAULT '',
                source_surface TEXT NOT NULL DEFAULT 'api',
                ip_address TEXT NOT NULL DEFAULT '',
                user_agent TEXT NOT NULL DEFAULT '',
                status_code INTEGER,
                succeeded INTEGER NOT NULL DEFAULT 1,
                details_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE INDEX IF NOT EXISTS idx_operation_logs_occurred_at
                ON operation_logs(occurred_at DESC, id DESC);
            CREATE INDEX IF NOT EXISTS idx_operation_logs_actor
                ON operation_logs(actor_user_id, occurred_at DESC);
            CREATE INDEX IF NOT EXISTS idx_operation_logs_module_action
                ON operation_logs(module_code, action_code, occurred_at DESC);
            CREATE INDEX IF NOT EXISTS idx_operation_logs_target
                ON operation_logs(target_type, target_id);
            """
        )
        conn.commit()
        _operation_logs_schema_ready = True


def _ensure_return_schema(conn):
    """Create the reusable sales/raw-material return document tables."""
    global _return_schema_ready
    if _return_schema_ready:
        return

    with _return_schema_lock:
        if _return_schema_ready:
            return

        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS return_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                return_number TEXT NOT NULL UNIQUE,
                original_order_number TEXT NOT NULL DEFAULT '',
                return_date TEXT NOT NULL,
                store_id INTEGER NOT NULL,
                customer_id INTEGER NOT NULL,
                product_type TEXT NOT NULL DEFAULT 'finished-product',
                tax_enabled INTEGER NOT NULL DEFAULT 0,
                total_quantity REAL NOT NULL DEFAULT 0,
                total_packages REAL NOT NULL DEFAULT 0,
                total_amount REAL NOT NULL DEFAULT 0,
                total_tax_amount REAL NOT NULL DEFAULT 0,
                total_tax_included_amount REAL NOT NULL DEFAULT 0,
                refund_amount REAL NOT NULL DEFAULT 0,
                writeoff_amount REAL NOT NULL DEFAULT 0,
                debt_before REAL NOT NULL DEFAULT 0,
                debt_after REAL NOT NULL DEFAULT 0,
                settlement_account TEXT NOT NULL DEFAULT '',
                sales_person TEXT NOT NULL DEFAULT '',
                creator TEXT NOT NULL DEFAULT '',
                packaging TEXT NOT NULL DEFAULT '',
                remark TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'completed',
                account_transaction_id INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS return_order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                return_id INTEGER NOT NULL,
                line_no INTEGER NOT NULL,
                product_type TEXT NOT NULL DEFAULT 'finished-product',
                product_id INTEGER,
                variant_id INTEGER NOT NULL DEFAULT 0,
                variant_name TEXT NOT NULL DEFAULT '',
                product_code TEXT NOT NULL DEFAULT '',
                goods_name TEXT NOT NULL DEFAULT '',
                specification TEXT NOT NULL DEFAULT '',
                unit TEXT NOT NULL DEFAULT '',
                warehouse_id INTEGER,
                packages REAL NOT NULL DEFAULT 0,
                quantity REAL NOT NULL DEFAULT 0,
                conversion_rate REAL,
                price REAL NOT NULL DEFAULT 0,
                amount REAL NOT NULL DEFAULT 0,
                tax_rate REAL NOT NULL DEFAULT 0,
                tax_included_price REAL NOT NULL DEFAULT 0,
                tax_amount REAL NOT NULL DEFAULT 0,
                tax_included_amount REAL NOT NULL DEFAULT 0,
                remark TEXT NOT NULL DEFAULT '',
                FOREIGN KEY(return_id) REFERENCES return_orders(id) ON DELETE CASCADE
            )
            """
        )
        return_item_columns = {
            row['name'] for row in cursor.execute('PRAGMA table_info(return_order_items)')
        }
        if 'variant_id' not in return_item_columns:
            cursor.execute('ALTER TABLE return_order_items ADD COLUMN variant_id INTEGER NOT NULL DEFAULT 0')
        if 'variant_name' not in return_item_columns:
            cursor.execute("ALTER TABLE return_order_items ADD COLUMN variant_name TEXT NOT NULL DEFAULT ''")
        if 'conversion_rate' not in return_item_columns:
            cursor.execute('ALTER TABLE return_order_items ADD COLUMN conversion_rate REAL')
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_return_orders_filter
            ON return_orders(store_id, return_date DESC, id DESC)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_return_orders_customer
            ON return_orders(customer_id, return_date DESC, id DESC)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_return_order_items_return
            ON return_order_items(return_id, line_no)
            """
        )
        conn.commit()
        _return_schema_ready = True


def _ensure_customer_schema(conn):
    """Migrate the legacy customers table to the fields used by the API."""
    global _schema_ready
    if _schema_ready:
        return

    with _schema_lock:
        if _schema_ready:
            return

        cursor = conn.cursor()
        table_exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'customers'"
        ).fetchone()

        if not table_exists:
            cursor.execute(
                """
                CREATE TABLE customers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_code TEXT,
                    customer_name TEXT NOT NULL,
                    store_id INTEGER,
                    contact_person TEXT,
                    phone TEXT,
                    address TEXT,
                    balance REAL DEFAULT 0,
                    balance_at TEXT,
                    initial_receivable REAL DEFAULT 0,
                    initial_receivable_at TEXT,
                    receivable REAL DEFAULT 0,
                    bank_name TEXT,
                    bank_account TEXT,
                    bank_code TEXT,
                    tax_number TEXT,
                    remark TEXT,
                    status TEXT DEFAULT 'active',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP
                )
                """
            )
        else:
            existing_columns = {
                row["name"] for row in cursor.execute("PRAGMA table_info(customers)")
            }
            columns_to_add = {
                "customer_code": "TEXT",
                "store_id": "INTEGER",
                "phone": "TEXT",
                "address": "TEXT",
                "balance": "REAL DEFAULT 0",
                "balance_at": "TEXT",
                "initial_receivable": "REAL",
                "initial_receivable_at": "TEXT",
                "bank_name": "TEXT",
                "bank_account": "TEXT",
                "bank_code": "TEXT",
                "tax_number": "TEXT",
                "remark": "TEXT",
                "status": "TEXT DEFAULT 'active'",
            }
            for column, definition in columns_to_add.items():
                if column not in existing_columns:
                    cursor.execute(
                        f"ALTER TABLE customers ADD COLUMN {column} {definition}"
                    )

            if "contact_phone" in existing_columns:
                cursor.execute(
                    """
                    UPDATE customers
                    SET phone = contact_phone
                    WHERE (phone IS NULL OR phone = '')
                      AND contact_phone IS NOT NULL
                    """
                )
            if "contact_address" in existing_columns:
                cursor.execute(
                    """
                    UPDATE customers
                    SET address = contact_address
                    WHERE (address IS NULL OR address = '')
                      AND contact_address IS NOT NULL
                    """
                )

        cursor.execute(
            """
            UPDATE customers
            SET customer_code = printf('%03d', id)
            WHERE customer_code IS NULL OR trim(customer_code) = ''
            """
        )
        cursor.execute(
            """
            UPDATE customers
            SET balance = COALESCE(balance, 0),
                initial_receivable = COALESCE(initial_receivable, receivable, 0),
                receivable = COALESCE(receivable, 0),
                status = COALESCE(NULLIF(status, ''), 'active')
            """
        )
        cursor.execute(
            """
            UPDATE customers
            SET balance_at = COALESCE(NULLIF(balance_at, ''), created_at)
            WHERE balance > 0
              AND (balance_at IS NULL OR trim(balance_at) = '')
            """
        )
        cursor.execute(
            """
            UPDATE customers
            SET initial_receivable_at = COALESCE(
                    NULLIF(initial_receivable_at, ''),
                    created_at
                )
            WHERE initial_receivable > 0
              AND (
                    initial_receivable_at IS NULL
                    OR trim(initial_receivable_at) = ''
              )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS customer_account_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                order_id INTEGER,
                order_number TEXT,
                payment_id INTEGER,
                payment_number TEXT,
                transaction_type TEXT NOT NULL,
                source_transaction_id INTEGER,
                order_receivable REAL NOT NULL DEFAULT 0,
                stored_balance_applied REAL NOT NULL DEFAULT 0,
                receivable_increase REAL NOT NULL DEFAULT 0,
                debt_recovered REAL NOT NULL DEFAULT 0,
                discount_amount REAL NOT NULL DEFAULT 0,
                balance_change REAL NOT NULL DEFAULT 0,
                receivable_change REAL NOT NULL DEFAULT 0,
                balance_after REAL NOT NULL DEFAULT 0,
                receivable_after REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'active',
                operator TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                reversed_at TEXT
            )
            """
        )
        account_columns = {
            row["name"]
            for row in cursor.execute(
                "PRAGMA table_info(customer_account_transactions)"
            )
        }
        if "payment_id" not in account_columns:
            cursor.execute(
                """
                ALTER TABLE customer_account_transactions
                ADD COLUMN payment_id INTEGER
                """
            )
        if "payment_number" not in account_columns:
            cursor.execute(
                """
                ALTER TABLE customer_account_transactions
                ADD COLUMN payment_number TEXT
                """
            )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_customer_account_customer
            ON customer_account_transactions(customer_id, created_at DESC)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_customer_account_order
            ON customer_account_transactions(order_id, transaction_type, status)
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_customer_account_active_order_audit
            ON customer_account_transactions(order_id)
            WHERE transaction_type = 'order_audit' AND status = 'active'
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_customer_account_payment
            ON customer_account_transactions(payment_id, transaction_type, status)
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_customer_account_active_payment
            ON customer_account_transactions(payment_id)
            WHERE transaction_type = 'customer_payment' AND status = 'active'
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS payment_receipts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_no TEXT NOT NULL UNIQUE,
                document_date TEXT NOT NULL,
                store_id INTEGER NOT NULL,
                customer_id INTEGER NOT NULL,
                settlement_account TEXT NOT NULL DEFAULT '',
                payment_method TEXT NOT NULL DEFAULT '',
                payment_amount REAL NOT NULL DEFAULT 0,
                discount_amount REAL NOT NULL DEFAULT 0,
                total_amount REAL NOT NULL DEFAULT 0,
                writeoff_amount REAL NOT NULL DEFAULT 0,
                advance_amount REAL NOT NULL DEFAULT 0,
                debt_before REAL NOT NULL DEFAULT 0,
                debt_after REAL NOT NULL DEFAULT 0,
                balance_before REAL NOT NULL DEFAULT 0,
                balance_after REAL NOT NULL DEFAULT 0,
                creator TEXT NOT NULL DEFAULT '',
                remark TEXT NOT NULL DEFAULT '',
                attachment_url TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'draft',
                allocation_mode TEXT NOT NULL DEFAULT 'fifo',
                account_transaction_id INTEGER,
                audited_by TEXT,
                audited_at TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT
            )
            """
        )
        payment_receipt_columns = {
            row["name"] for row in cursor.execute("PRAGMA table_info(payment_receipts)")
        }
        if "allocation_mode" not in payment_receipt_columns:
            cursor.execute(
                "ALTER TABLE payment_receipts ADD COLUMN allocation_mode TEXT NOT NULL DEFAULT 'fifo'"
            )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS customer_payment_allocations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                payment_id INTEGER NOT NULL REFERENCES payment_receipts(id) ON DELETE CASCADE,
                customer_id INTEGER NOT NULL,
                source_type TEXT NOT NULL,
                source_id INTEGER NOT NULL,
                source_document_no TEXT NOT NULL DEFAULT '',
                amount REAL NOT NULL CHECK (amount > 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(payment_id, source_type, source_id)
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS payment_receipt_attachments (
                token TEXT PRIMARY KEY,
                storage_path TEXT NOT NULL,
                filename TEXT NOT NULL,
                original_name TEXT NOT NULL DEFAULT '',
                mimetype TEXT NOT NULL DEFAULT 'application/octet-stream',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_customer_payment_allocations_source
            ON customer_payment_allocations(customer_id, source_type, source_id)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_payment_receipts_store_date
            ON payment_receipts(store_id, document_date DESC, id DESC)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_payment_receipts_customer
            ON payment_receipts(customer_id, document_date DESC, id DESC)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_payment_receipts_status
            ON payment_receipts(status, document_date DESC, id DESC)
            """
        )
        for table_name, column_name in (
            ("payment_receipts", "audited_by"),
            ("customer_account_transactions", "operator"),
        ):
            cursor.execute(
                f"""
                UPDATE {table_name}
                SET {column_name} = (
                    SELECT COALESCE(
                        NULLIF(trim(users.name), ''),
                        CAST(users.username AS TEXT)
                    )
                    FROM users
                    WHERE CAST(users.username AS TEXT) =
                          trim({table_name}.{column_name})
                    LIMIT 1
                )
                WHERE {column_name} IS NOT NULL
                  AND trim({column_name}) <> ''
                  AND EXISTS (
                      SELECT 1
                      FROM users
                      WHERE CAST(users.username AS TEXT) =
                            trim({table_name}.{column_name})
                  )
                """
            )

        orders_exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'orders'"
        ).fetchone()
        if orders_exists:
            order_columns = {
                row["name"] for row in cursor.execute("PRAGMA table_info(orders)")
            }
            if "balance_applied" not in order_columns:
                cursor.execute(
                    """
                    ALTER TABLE orders
                    ADD COLUMN balance_applied REAL NOT NULL DEFAULT 0
                    """
                )
            if "total_packages" not in order_columns:
                cursor.execute(
                    """
                    ALTER TABLE orders
                    ADD COLUMN total_packages REAL
                    """
                )
            if "audit_by" not in order_columns:
                cursor.execute(
                    """
                    ALTER TABLE orders
                    ADD COLUMN audit_by TEXT
                    """
                )
            if "audit_date" not in order_columns:
                cursor.execute(
                    """
                    ALTER TABLE orders
                    ADD COLUMN audit_date TEXT
                    """
                )
            if "completed_by" not in order_columns:
                cursor.execute(
                    """
                    ALTER TABLE orders
                    ADD COLUMN completed_by TEXT
                    """
                )
            # Legacy orders may contain 0 or deleted IDs from before foreign
            # keys were enforced. Treat those missing relationships as unset.
            for column_name, parent_table in (
                ("store_id", "stores"),
                ("customer_id", "customers"),
                ("warehouse_id", "warehouses"),
            ):
                cursor.execute(
                    f"""
                    UPDATE orders
                    SET {column_name} = NULL
                    WHERE {column_name} IS NOT NULL
                      AND NOT EXISTS (
                          SELECT 1
                          FROM {parent_table}
                          WHERE {parent_table}.id = orders.{column_name}
                      )
                    """
                )
            cursor.execute(
                """
                UPDATE orders
                SET audit_by = (
                    SELECT COALESCE(
                        NULLIF(trim(users.name), ''),
                        CAST(users.username AS TEXT)
                    )
                    FROM users
                    WHERE CAST(users.username AS TEXT) = trim(orders.audit_by)
                    LIMIT 1
                )
                WHERE audit_by IS NOT NULL
                  AND trim(audit_by) <> ''
                  AND EXISTS (
                      SELECT 1
                      FROM users
                      WHERE CAST(users.username AS TEXT) = trim(orders.audit_by)
                  )
                """
            )
            cursor.execute(
                """
                UPDATE orders
                SET balance_applied = COALESCE(balance_applied, 0)
                """
            )
            cursor.execute(
                """
                UPDATE customers
                SET store_id = (
                    SELECT o.store_id
                    FROM orders o
                    WHERE o.customer_id = customers.id
                      AND o.store_id IS NOT NULL
                    GROUP BY o.store_id
                    ORDER BY COUNT(*) DESC, o.store_id
                    LIMIT 1
                )
                WHERE store_id IS NULL
                  AND EXISTS (
                    SELECT 1
                    FROM orders o2
                    WHERE o2.customer_id = customers.id
                      AND o2.store_id IS NOT NULL
                  )
                """
            )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_customers_code ON customers(customer_code)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_customers_store_id ON customers(store_id)"
        )
        conn.commit()
        _schema_ready = True


def _remove_retired_finance_schema(conn):
    """Remove retired expense and freight reconciliation storage atomically."""
    retired_permissions = (
        "admin.route.finance.employee_expenses",
        "admin.finance.employee_expense.read",
        "admin.route.finance.logistics_truck",
        "admin.route.finance.express_courier",
    )
    placeholders = ",".join("?" for _ in retired_permissions)
    conn.execute("SAVEPOINT retired_finance_cleanup")
    try:
        conn.execute("DROP TABLE IF EXISTS freight_records")
        conn.execute("DROP TABLE IF EXISTS reserve_funds")
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        if "permissions" in tables:
            if "role_permissions" in tables:
                conn.execute(
                    f"""
                    DELETE FROM role_permissions
                    WHERE permission_id IN (
                        SELECT id FROM permissions
                        WHERE code IN ({placeholders})
                    )
                    """,
                    retired_permissions,
                )
            conn.execute(
                f"DELETE FROM permissions WHERE code IN ({placeholders})",
                retired_permissions,
            )
        conn.execute("RELEASE SAVEPOINT retired_finance_cleanup")
    except Exception:
        conn.execute("ROLLBACK TO SAVEPOINT retired_finance_cleanup")
        conn.execute("RELEASE SAVEPOINT retired_finance_cleanup")
        raise


def _ensure_logistics_shipments_schema(conn):
    global _logistics_shipments_schema_ready
    if _logistics_shipments_schema_ready:
        return
    with _logistics_shipments_schema_lock:
        if _logistics_shipments_schema_ready:
            return
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS logistics_shipments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL REFERENCES stores(id),
                sender_name TEXT NOT NULL,
                sender_address TEXT NOT NULL,
                receiver_name TEXT NOT NULL,
                receiver_phone TEXT NOT NULL DEFAULT '',
                receiver_address TEXT NOT NULL,
                goods_description TEXT NOT NULL,
                remark TEXT NOT NULL DEFAULT '',
                shipping_method INTEGER NOT NULL CHECK (shipping_method BETWEEN 0 AND 4),
                shipping_custom TEXT NOT NULL DEFAULT '',
                carrier_name TEXT NOT NULL DEFAULT '',
                tracking_number TEXT NOT NULL DEFAULT '',
                freight_costs TEXT NOT NULL DEFAULT '[]',
                receipt_img_url TEXT NOT NULL DEFAULT '',
                created_by INTEGER NOT NULL,
                request_key TEXT,
                shipped_date TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (created_by, request_key)
            )
        """)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(logistics_shipments)")}
        if "receiver_phone" not in columns:
            conn.execute("ALTER TABLE logistics_shipments ADD COLUMN receiver_phone TEXT NOT NULL DEFAULT ''")
        if "shipped_date" not in columns:
            conn.execute("ALTER TABLE logistics_shipments ADD COLUMN shipped_date TEXT")
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_logistics_shipments_store_date
            ON logistics_shipments(store_id, created_at DESC, id DESC)
        """)
        conn.commit()
        _logistics_shipments_schema_ready = True


def _ensure_document_numbers_schema(conn):
    global _document_numbers_schema_ready
    if _document_numbers_schema_ready:
        return
    with _document_numbers_schema_lock:
        if _document_numbers_schema_ready:
            return
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS issued_document_numbers (
                number TEXT PRIMARY KEY
            ) WITHOUT ROWID
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS document_number_counters (
                type_key TEXT NOT NULL,
                scope TEXT NOT NULL,
                sequence INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (type_key, scope)
            ) WITHOUT ROWID
        """)
        shipment_columns = {row[1] for row in conn.execute("PRAGMA table_info(logistics_shipments)")}
        if "shipment_no" not in shipment_columns:
            conn.execute("ALTER TABLE logistics_shipments ADD COLUMN shipment_no TEXT")
            conn.execute("""
                UPDATE logistics_shipments
                SET shipment_no = printf('WL%s%04d', replace(substr(created_at, 1, 10), '-', ''), id)
            """)
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_logistics_shipments_number
            ON logistics_shipments(upper(trim(shipment_no)))
        """)
        order_columns = {row[1] for row in conn.execute("PRAGMA table_info(orders)")}
        if "order_number" in order_columns:
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_orders_number
                ON orders(upper(trim(order_number)))
            """)
        conn.commit()
        _document_numbers_schema_ready = True


@contextmanager
def get_db():
    """数据库连接上下文管理器"""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        _ensure_auth_schema(conn)
        _ensure_messaging_schema(conn)
        _ensure_units_schema(conn)
        _ensure_customer_schema(conn)
        _ensure_hr_reports_schema(conn)
        _ensure_hr_qualifications_schema(conn)
        _ensure_system_settings_schema(conn)
        _ensure_logistics_copy_schema(conn)
        _ensure_logistics_export_schema(conn)
        _ensure_export_templates_schema(conn)
        _ensure_user_export_settings_schema(conn)
        _ensure_logistics_shipments_schema(conn)
        _ensure_document_numbers_schema(conn)
        _ensure_bank_accounts_schema(conn)
        _ensure_raw_material_products_schema(conn)
        _ensure_stock_inbound_schema(conn)
        _ensure_purchase_order_schema(conn)
        global _supplier_finance_schema_ready
        with _supplier_finance_schema_lock:
            if not _supplier_finance_schema_ready:
                from utils.supplier_ledger import ensure_schema
                ensure_schema(conn)
                _supplier_finance_schema_ready = True
        _ensure_material_outbound_schema(conn)
        _ensure_return_schema(conn)
        _ensure_print_templates_schema(conn)
        _ensure_operation_logs_schema(conn)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
