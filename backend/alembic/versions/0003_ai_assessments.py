"""Add ai_assessments table for grounded LLM interpretation

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_assessments",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "submission_id",
            sa.Uuid,
            sa.ForeignKey("submissions.id", ondelete="CASCADE"),
            nullable=True,
            unique=True,
            index=True,
        ),
        sa.Column(
            "analysis_id",
            sa.Uuid,
            sa.ForeignKey("analyses.id", ondelete="CASCADE"),
            nullable=True,
            unique=True,
            index=True,
        ),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending", index=True),
        sa.Column("input_hash", sa.String(64), nullable=True, index=True),
        sa.Column("provider", sa.String(40), nullable=True),
        sa.Column("model", sa.String(80), nullable=True),
        sa.Column("payload_json", sa.JSON, nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("ai_assessments")
