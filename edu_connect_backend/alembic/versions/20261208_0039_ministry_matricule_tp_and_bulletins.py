"""Add Ministry matricule, class ministry_code, course has_tp, and grade guidance.

Revision ID: 20261208_0039
Revises: 20261208_0038
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261208_0039"
down_revision: Union[str, None] = "20261208_0038"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE students ADD COLUMN IF NOT EXISTS matricule VARCHAR(32)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_students_matricule ON students (matricule)")
    op.execute("ALTER TABLE classes ADD COLUMN IF NOT EXISTS ministry_code VARCHAR(32)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_classes_ministry_code ON classes (ministry_code)")
    op.execute("ALTER TABLE courses ADD COLUMN IF NOT EXISTS has_tp BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE grades ADD COLUMN IF NOT EXISTS guidance TEXT")


def downgrade() -> None:
    op.execute("ALTER TABLE grades DROP COLUMN IF EXISTS guidance")
    op.execute("ALTER TABLE courses DROP COLUMN IF EXISTS has_tp")
    op.execute("DROP INDEX IF EXISTS ix_classes_ministry_code")
    op.execute("ALTER TABLE classes DROP COLUMN IF EXISTS ministry_code")
    op.execute("DROP INDEX IF EXISTS ix_students_matricule")
    op.execute("ALTER TABLE students DROP COLUMN IF EXISTS matricule")
