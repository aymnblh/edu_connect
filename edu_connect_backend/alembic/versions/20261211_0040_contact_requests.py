"""Add public contact_requests table for landing page inquiries.

Revision ID: 20261211_0040
Revises: 20261208_0039
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261211_0040"
down_revision: Union[str, None] = "20261208_0039"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS contact_requests (
            id VARCHAR(36) PRIMARY KEY,
            full_name VARCHAR(120) NOT NULL,
            email VARCHAR(255) NOT NULL,
            phone VARCHAR(40),
            school_name VARCHAR(180),
            subject VARCHAR(80) NOT NULL DEFAULT 'demo',
            message TEXT NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'new',
            ip_address VARCHAR(45),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_contact_requests_status ON contact_requests (status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_contact_requests_created_at ON contact_requests (created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_contact_requests_created_at")
    op.execute("DROP INDEX IF EXISTS ix_contact_requests_status")
    op.execute("DROP TABLE IF EXISTS contact_requests")
