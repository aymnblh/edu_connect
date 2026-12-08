"""Teacher vacation profiles, pointed teaching sessions, and monthly vacation closures

Revision ID: 20261206_0037
Revises: 20261206_0036
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261206_0037"
down_revision: Union[str, None] = "20261206_0036"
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
        CREATE TABLE IF NOT EXISTS teacher_vacation_profiles (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            teacher_id VARCHAR(128) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            contract_type VARCHAR(20) NOT NULL DEFAULT 'vacataire',
            hourly_rate_dzd NUMERIC(12, 2) NOT NULL DEFAULT 0,
            cm_rate_dzd NUMERIC(12, 2),
            td_rate_dzd NUMERIC(12, 2),
            tp_rate_dzd NUMERIC(12, 2),
            tax_rate_percent NUMERIC(5, 2) NOT NULL DEFAULT 0,
            bank_rib VARCHAR(64),
            notes TEXT,
            updated_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            CONSTRAINT uq_teacher_vacation_profile_school_teacher UNIQUE (school_id, teacher_id)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_teacher_vacation_profiles_school_id ON teacher_vacation_profiles (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_teacher_vacation_profiles_teacher_id ON teacher_vacation_profiles (teacher_id)")
    _enable_rls("teacher_vacation_profiles")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS teacher_session_logs (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            teacher_id VARCHAR(128) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            class_id VARCHAR(36) REFERENCES classes(id) ON DELETE SET NULL,
            course_id VARCHAR(36) REFERENCES courses(id) ON DELETE SET NULL,
            schedule_slot_id VARCHAR(36) REFERENCES schedule_slots(id) ON DELETE SET NULL,
            course_name VARCHAR(255) NOT NULL,
            session_date DATE NOT NULL,
            start_time VARCHAR(5) NOT NULL,
            end_time VARCHAR(5) NOT NULL,
            duration_minutes INTEGER NOT NULL,
            session_type VARCHAR(20) NOT NULL DEFAULT 'CM',
            status VARCHAR(20) NOT NULL DEFAULT 'pointed',
            source VARCHAR(24) NOT NULL DEFAULT 'manual',
            attendance_linked BOOLEAN NOT NULL DEFAULT FALSE,
            hourly_rate_dzd NUMERIC(12, 2) NOT NULL DEFAULT 0,
            amount_dzd NUMERIC(12, 2) NOT NULL DEFAULT 0,
            notes TEXT,
            rejection_reason VARCHAR(300),
            recorded_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            validated_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            validated_at TIMESTAMP WITH TIME ZONE,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_teacher_session_logs_school_id ON teacher_session_logs (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_teacher_session_logs_teacher_id ON teacher_session_logs (teacher_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_teacher_session_logs_session_date ON teacher_session_logs (session_date)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_teacher_session_logs_status ON teacher_session_logs (status)")
    _enable_rls("teacher_session_logs")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS vacation_monthly_closures (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            teacher_id VARCHAR(128) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            month VARCHAR(7) NOT NULL,
            total_sessions INTEGER NOT NULL DEFAULT 0,
            total_minutes INTEGER NOT NULL DEFAULT 0,
            gross_amount_dzd NUMERIC(12, 2) NOT NULL DEFAULT 0,
            tax_rate_percent NUMERIC(5, 2) NOT NULL DEFAULT 0,
            tax_amount_dzd NUMERIC(12, 2) NOT NULL DEFAULT 0,
            net_amount_dzd NUMERIC(12, 2) NOT NULL DEFAULT 0,
            status VARCHAR(20) NOT NULL DEFAULT 'approved',
            payment_reference VARCHAR(100),
            notes TEXT,
            approved_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            approved_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            paid_at TIMESTAMP WITH TIME ZONE,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            CONSTRAINT uq_vacation_monthly_closure UNIQUE (school_id, teacher_id, month)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_vacation_monthly_closures_school_id ON vacation_monthly_closures (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_vacation_monthly_closures_month ON vacation_monthly_closures (month)")
    _enable_rls("vacation_monthly_closures")


def downgrade() -> None:
    for table in ("vacation_monthly_closures", "teacher_session_logs", "teacher_vacation_profiles"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
        op.execute(f"DROP TABLE IF EXISTS {table}")
