"""Department bindings for the employee selectors on business documents."""

from utils.system_settings import get_setting, set_setting


PERSONNEL_DEPARTMENT_KEYS = {
    "sales": "documents.sales_person_department_id",
    "purchase": "documents.purchaser_department_id",
}


def get_personnel_department(conn, role):
    value = get_setting(PERSONNEL_DEPARTMENT_KEYS[role], conn=conn)
    return int(value) if value else None


def set_personnel_department(conn, role, department_id):
    set_setting(PERSONNEL_DEPARTMENT_KEYS[role], department_id, conn=conn)
