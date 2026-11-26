"""Add semester_id and color to schedule_slots, and replacement fields to session_cancellations

Revision ID: 20261127_0032
Revises: 20261126_0031
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "20261127_0032"
down_revision: Union[str, None] = "20261126_0031"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schedule_slots",
        sa.Column(
            "semester_id",
            sa.String(length=36),
            sa.ForeignKey("semesters.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "schedule_slots",
        sa.Column("color", sa.String(length=20), nullable=True),
    )
    op.create_index(
        "ix_schedule_slots_semester_id",
        "schedule_slots",
        ["semester_id"],
    )

    op.add_column(
        "session_cancellations",
        sa.Column("replacement_date", sa.String(length=10), nullable=True),
    )
    op.add_column(
        "session_cancellations",
        sa.Column("replacement_start_time", sa.String(length=5), nullable=True),
    )
    op.add_column(
        "session_cancellations",
        sa.Column("replacement_end_time", sa.String(length=5), nullable=True),
    )
    op.add_column(
        "session_cancellations",
        sa.Column("replacement_room", sa.String(length=100), nullable=True),
    )
    op.create_index(
        "ix_session_cancellations_replacement_date",
        "session_cancellations",
        ["replacement_date"],
    )


def downgrade() -> None:
    op.drop_index("ix_session_cancellations_replacement_date", table_name="session_cancellations")
    op.drop_column("session_cancellations", "replacement_room")
    op.drop_column("session_cancellations", "replacement_end_time")
    op.drop_column("session_cancellations", "replacement_start_time")
    op.drop_column("session_cancellations", "replacement_date")

    op.drop_index("ix_schedule_slots_semester_id", table_name="schedule_slots")
    op.drop_column("schedule_slots", "color")
    op.drop_column("schedule_slots", "semester_id")
