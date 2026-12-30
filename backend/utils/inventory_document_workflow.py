"""Append-only decision history for the material-to-production workflow."""

from datetime import datetime
import json

from utils.auth import current_identity, get_current_user


def record_event(conn, document_type, document_id, action, *, reason='', version=None, snapshot=None):
    user = get_current_user() or {}
    conn.execute('''
        INSERT INTO inventory_document_workflow
            (document_type, document_id, action, actor_id, actor, reason, version, snapshot_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (document_type, document_id, action, user.get('id'), current_identity(), reason or '', version,
          json.dumps(snapshot, ensure_ascii=False) if snapshot is not None else None,
          datetime.now().strftime('%Y-%m-%d %H:%M:%S')))


def workflow_events(conn, document_type, document_id):
    return [dict(row) for row in conn.execute('''
        SELECT id, action, actor, reason, version, created_at AS createdAt
        FROM inventory_document_workflow
        WHERE document_type = ? AND document_id = ? ORDER BY id
    ''', (document_type, document_id))]
