"""Harmonize system_admin RLS clauses on newer tenant tables and add missing indexes

Revision ID: 20261126_0031
Revises: 20261123_0030
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261126_0031"
down_revision: Union[str, None] = "20261123_0030"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TENANT_TABLES_MISSING_SYSTEM_ADMIN = (
    "schedule_exams",
    "announcements",
    "announcement_classes",
    "announcement_reads",
    "report_cards",
    "meeting_slots",
    "student_health_records",
    "push_devices",
    "canteen_menus",
    "canteen_enrollments",
    "transport_routes",
    "transport_stops",
    "transport_assignments",
    "transport_trips",
    "transport_trip_events",
    "transport_exceptions",
)

_INDEX_STATEMENTS = (
    ("ix_users_school_id", "CREATE INDEX IF NOT EXISTS ix_users_school_id ON users (school_id)"),
    ("ix_users_email_lower", "CREATE INDEX IF NOT EXISTS ix_users_email_lower ON users (lower(email))"),
    ("ix_students_school_id", "CREATE INDEX IF NOT EXISTS ix_students_school_id ON students (school_id)"),
    ("ix_courses_school_id", "CREATE INDEX IF NOT EXISTS ix_courses_school_id ON courses (school_id)"),
    ("ix_classes_school_id", "CREATE INDEX IF NOT EXISTS ix_classes_school_id ON classes (school_id)"),
    ("ix_grades_school_class_date", "CREATE INDEX IF NOT EXISTS ix_grades_school_class_date ON grades (school_id, class_id, date)"),
    ("ix_grades_student_id", "CREATE INDEX IF NOT EXISTS ix_grades_student_id ON grades (student_id)"),
    ("ix_grades_course_id", "CREATE INDEX IF NOT EXISTS ix_grades_course_id ON grades (course_id)"),
    ("ix_homework_class_id", "CREATE INDEX IF NOT EXISTS ix_homework_class_id ON homework (class_id)"),
    ("ix_attendance_school_class_date", "CREATE INDEX IF NOT EXISTS ix_attendance_school_class_date ON attendance (school_id, class_id, date)"),
    ("ix_attendance_student_id", "CREATE INDEX IF NOT EXISTS ix_attendance_student_id ON attendance (student_id)"),
    ("ix_remarks_school_class", "CREATE INDEX IF NOT EXISTS ix_remarks_school_class ON remarks (school_id, class_id)"),
    ("ix_remarks_student_id", "CREATE INDEX IF NOT EXISTS ix_remarks_student_id ON remarks (student_id)"),
    ("ix_refresh_tokens_school_user", "CREATE INDEX IF NOT EXISTS ix_refresh_tokens_school_user ON refresh_tokens (school_id, user_id)"),
    ("ix_pending_links_student_id", "CREATE INDEX IF NOT EXISTS ix_pending_links_student_id ON pending_links (student_id)"),
    ("ix_verification_requests_school_student", "CREATE INDEX IF NOT EXISTS ix_verification_requests_school_student ON verification_requests (school_id, student_id)"),
    ("ix_notifications_school_user_created", "CREATE INDEX IF NOT EXISTS ix_notifications_school_user_created ON notifications (school_id, user_id, created_at DESC)"),
    ("ix_messages_class_id", "CREATE INDEX IF NOT EXISTS ix_messages_class_id ON messages (class_id)"),
    ("ix_conversation_participants_school_user", "CREATE INDEX IF NOT EXISTS ix_conversation_participants_school_user ON conversation_participants (school_id, user_id)"),
    ("ix_schedule_slots_teacher_id", "CREATE INDEX IF NOT EXISTS ix_schedule_slots_teacher_id ON schedule_slots (teacher_id)"),
)


def upgrade() -> None:
    for table in _TENANT_TABLES_MISSING_SYSTEM_ADMIN:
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

    for _name, ddl in _INDEX_STATEMENTS:
        op.execute(ddl)


def downgrade() -> None:
    for name, _ddl in reversed(_INDEX_STATEMENTS):
        op.execute(f"DROP INDEX IF EXISTS {name}")

    for table in _TENANT_TABLES_MISSING_SYSTEM_ADMIN:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
            FOR ALL
            USING (school_id = current_setting('app.current_school_id', true))
            WITH CHECK (school_id = current_setting('app.current_school_id', true))
            """
        )
