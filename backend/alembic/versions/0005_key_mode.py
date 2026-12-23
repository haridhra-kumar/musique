"""Add key_mode column to assignments and analyses

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-16
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assignments",
        sa.Column("key_mode", sa.String(30), nullable=False, server_default="allow_octave"),
    )
    op.add_column(
        "analyses",
        sa.Column("key_mode", sa.String(30), nullable=False, server_default="allow_octave"),
    )


def downgrade() -> None:
    op.drop_column("analyses", "key_mode")
    op.drop_column("assignments", "key_mode")
