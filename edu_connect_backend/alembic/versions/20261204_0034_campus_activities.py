"""Campus Wave 2 tables: activities (clubs, trips, competitions, conferences, solidarity) and registrations

Revision ID: 20261204_0034
Revises: 20261204_0033
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261204_0034"
down_revision: Union[str, None] = "20261204_0033"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation_{table} ON {table}
        FOR ALL
        USING (
            current_setting('app.is_system_admin', true) = 'true'
            OR school_id = current_setting('app.current_school_id', true)
        )
        WITH CHECK (
            current_setting('app.is_system_admin', true) = 'true'
            OR school_id = current_setting('app.current_school_id', true)
        )
        """
    )


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS campus_activities (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            broadcast_group_id VARCHAR(36),
            is_network_wide BOOLEAN NOT NULL DEFAULT FALSE,
            activity_type VARCHAR(24) NOT NULL DEFAULT 'club',
            title VARCHAR(200) NOT NULL,
            description TEXT NOT NULL,
            organizer VARCHAR(160),
            location VARCHAR(200),
            starts_on DATE,
            ends_on DATE,
            schedule_text VARCHAR(160),
            price_dzd INTEGER,
            max_spots INTEGER,
            requires_consent BOOLEAN NOT NULL DEFAULT FALSE,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_activities_school_id ON campus_activities (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_activities_broadcast_group_id ON campus_activities (broadcast_group_id)")
    _enable_rls("campus_activities")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS campus_activity_registrations (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            activity_id VARCHAR(36) NOT NULL REFERENCES campus_activities(id) ON DELETE CASCADE,
            user_id VARCHAR(128) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            student_id VARCHAR(36) REFERENCES students(id) ON DELETE SET NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'registered',
            consent_granted BOOLEAN NOT NULL DEFAULT FALSE,
            consented_at TIMESTAMP WITH TIME ZONE,
            consent_note VARCHAR(400),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_activity_registrations_school_id ON campus_activity_registrations (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_activity_registrations_activity_id ON campus_activity_registrations (activity_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_activity_registrations_user_id ON campus_activity_registrations (user_id)")
    _enable_rls("campus_activity_registrations")


def downgrade() -> None:
    for table in ("campus_activity_registrations", "campus_activities"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
        op.execute(f"DROP TABLE IF EXISTS {table}")
