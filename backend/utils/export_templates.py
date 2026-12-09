"""Load published templates independently from their editable drafts."""

import json


def published_template(conn, scope, template_id):
    row = conn.execute(
        "SELECT published_json FROM export_templates WHERE scope = ? AND id = ?",
        (scope, template_id),
    ).fetchone()
    return json.loads(row["published_json"]) if row and row["published_json"] else None


def published_template_choices(conn, scope):
    rows = conn.execute(
        """
        SELECT id, version, published_json FROM export_templates
        WHERE scope = ? AND published_json IS NOT NULL ORDER BY id DESC
        """,
        (scope,),
    )
    choices = []
    for row in rows:
        layout = json.loads(row["published_json"])
        choices.append({
            "id": row["id"],
            "name": layout["name"],
            "version": row["version"],
            "columnOrder": layout["columnOrder"],
            "hiddenKeys": layout["hiddenKeys"],
        })
    return choices
