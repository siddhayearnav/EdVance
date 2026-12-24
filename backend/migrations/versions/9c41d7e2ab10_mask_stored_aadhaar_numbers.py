"""mask Aadhaar numbers stored before they were masked on reading

Revision ID: 9c41d7e2ab10
Revises: 5b87fb826bef
Create Date: 2026-12-24 15:00:00

"""
import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from ai_engine.normalize import mask_aadhaar

revision: str = "9c41d7e2ab10"
down_revision: Union[str, Sequence[str], None] = "5b87fb826bef"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

AADHAAR_VERSIONS = "SELECT v.id FROM document_versions v JOIN documents d ON d.id = v.document_id WHERE 'aadhaar' IN (d.verified_type, d.detected_type, d.declared_type)"


def _mask_columns(conn, table: str, columns: list[str], where: str) -> None:
    for row in conn.execute(sa.text(f"SELECT id, {', '.join(columns)} FROM {table} WHERE {where}")).mappings().all():
        new = {c: mask_aadhaar(row[c]) for c in columns if row[c]}
        changed = {c: v for c, v in new.items() if v != row[c]}
        if changed:
            conn.execute(sa.text(f"UPDATE {table} SET {', '.join(f'{c} = :{c}' for c in changed)} WHERE id = :id"), {**changed, "id": row["id"]})


def upgrade() -> None:
    conn = op.get_bind()
    _mask_columns(conn, "document_versions", ["ocr_text"], f"id IN ({AADHAAR_VERSIONS})")
    _mask_columns(conn, "extracted_document_data", ["value", "evidence", "original_value"], f"document_version_id IN ({AADHAAR_VERSIONS})")
    _mask_columns(conn, "document_verification_results", ["previous_value", "corrected_value"], f"field_name = 'document_number' AND document_version_id IN ({AADHAAR_VERSIONS})")
    for row in conn.execute(sa.text(f"SELECT id, ocr_pages, classification FROM document_versions WHERE ocr_pages IS NOT NULL AND id IN ({AADHAAR_VERSIONS})")).mappings().all():
        pages = [{**p, "text": mask_aadhaar(p.get("text") or "")} for p in row["ocr_pages"] or []]
        kind = row["classification"]
        if kind:
            kind = {**kind, "evidence": [mask_aadhaar(e) for e in kind.get("evidence") or []]}
        conn.execute(sa.text("UPDATE document_versions SET ocr_pages = CAST(:p AS jsonb), classification = CAST(:c AS jsonb) WHERE id = :id"),
                     {"p": json.dumps(pages), "c": json.dumps(kind), "id": row["id"]})
    fields = f"SELECT id::text FROM extracted_document_data WHERE document_version_id IN ({AADHAAR_VERSIONS})"
    for row in conn.execute(sa.text(f"SELECT id, details FROM audit_logs WHERE entity_type = 'extracted_field' AND entity_id IN ({fields})")).mappings().all():
        details = {k: mask_aadhaar(v) if k in ("value", "previous", "corrected") and isinstance(v, str) else v for k, v in row["details"].items()}
        conn.execute(sa.text("UPDATE audit_logs SET details = CAST(:d AS jsonb) WHERE id = :id"), {"d": json.dumps(details), "id": row["id"]})


def downgrade() -> None:
    """The removed digits cannot be restored."""
