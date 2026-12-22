"""Add storage_key column to analyses and backfill from file_url

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-21
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _extract_legacy_key(file_url: str | None) -> str | None:
    if not file_url:
        return None
    raw = file_url.strip()
    if not raw:
        return None
    if raw.startswith("/uploads/"):
        return raw[len("/uploads/"):].lstrip("/") or None
    if "://" in raw:
        # e.g. r2://bucket/key or https://acct.r2.cloudflarestorage.com/bucket/key
        parts = raw.split("/", 4)
        if raw.startswith("r2://") and len(parts) >= 4:
            return parts[3] or None
        if len(parts) >= 5:
            return parts[4] or None
    return raw.rsplit("/", 1)[-1] or None


def upgrade() -> None:
    op.add_column(
        "analyses",
        sa.Column("storage_key", sa.String(500), nullable=True),
    )
    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, file_url FROM analyses WHERE storage_key IS NULL AND file_url IS NOT NULL")
    ).fetchall()
    for row_id, file_url in rows:
        key = _extract_legacy_key(file_url)
        if key:
            conn.execute(
                sa.text("UPDATE analyses SET storage_key = :k WHERE id = :id"),
                {"k": key, "id": row_id},
            )


def downgrade() -> None:
    op.drop_column("analyses", "storage_key")
