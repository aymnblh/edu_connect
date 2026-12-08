"""Add grade evaluation type and student birth date/place fields.

Revision ID: 20261208_0038
Revises: 20261206_0037
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261208_0038"
down_revision: Union[str, None] = "20261206_0037"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE grades ADD COLUMN IF NOT EXISTS grade_type VARCHAR(20)")
    op.execute("ALTER TABLE students ADD COLUMN IF NOT EXISTS date_of_birth DATE")
    op.execute("ALTER TABLE students ADD COLUMN IF NOT EXISTS place_of_birth VARCHAR(120)")


def downgrade() -> None:
    op.execute("ALTER TABLE students DROP COLUMN IF EXISTS place_of_birth")
    op.execute("ALTER TABLE students DROP COLUMN IF EXISTS date_of_birth")
    op.execute("ALTER TABLE grades DROP COLUMN IF EXISTS grade_type")
