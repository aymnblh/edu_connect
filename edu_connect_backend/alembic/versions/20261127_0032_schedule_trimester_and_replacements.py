"""Add semester_id and color to schedule_slots, and replacement fields to session_cancellations

Revision ID: 20261127_0032
Revises: 20261126_0031
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261127_0032"
down_revision: Union[str, None] = "20261126_0031"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE schedule_slots "
        "ADD COLUMN IF NOT EXISTS semester_id VARCHAR(36) REFERENCES semesters(id) ON DELETE SET NULL"
    )
    op.execute("ALTER TABLE schedule_slots ADD COLUMN IF NOT EXISTS color VARCHAR(20)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_schedule_slots_semester_id ON schedule_slots (semester_id)"
    )

    op.execute(
        "ALTER TABLE session_cancellations ADD COLUMN IF NOT EXISTS replacement_date VARCHAR(10)"
    )
    op.execute(
        "ALTER TABLE session_cancellations ADD COLUMN IF NOT EXISTS replacement_start_time VARCHAR(5)"
    )
    op.execute(
        "ALTER TABLE session_cancellations ADD COLUMN IF NOT EXISTS replacement_end_time VARCHAR(5)"
    )
    op.execute(
        "ALTER TABLE session_cancellations ADD COLUMN IF NOT EXISTS replacement_room VARCHAR(100)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_session_cancellations_replacement_date "
        "ON session_cancellations (replacement_date)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_session_cancellations_replacement_date")
    op.execute("ALTER TABLE session_cancellations DROP COLUMN IF EXISTS replacement_room")
    op.execute("ALTER TABLE session_cancellations DROP COLUMN IF EXISTS replacement_end_time")
    op.execute("ALTER TABLE session_cancellations DROP COLUMN IF EXISTS replacement_start_time")
    op.execute("ALTER TABLE session_cancellations DROP COLUMN IF EXISTS replacement_date")

    op.execute("DROP INDEX IF EXISTS ix_schedule_slots_semester_id")
    op.execute("ALTER TABLE schedule_slots DROP COLUMN IF EXISTS color")
    op.execute("ALTER TABLE schedule_slots DROP COLUMN IF EXISTS semester_id")
