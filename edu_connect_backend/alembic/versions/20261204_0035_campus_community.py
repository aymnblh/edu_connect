"""Campus Wave 3 tables: moderated books/uniforms exchange and verified parent carpooling

Revision ID: 20261204_0035
Revises: 20261204_0034
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261204_0035"
down_revision: Union[str, None] = "20261204_0034"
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
        CREATE TABLE IF NOT EXISTS campus_community_listings (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            listing_type VARCHAR(24) NOT NULL DEFAULT 'books_uniforms',
            title VARCHAR(200) NOT NULL,
            description TEXT NOT NULL,
            grade_level VARCHAR(60),
            condition VARCHAR(30),
            is_free BOOLEAN NOT NULL DEFAULT TRUE,
            price_dzd INTEGER,
            neighborhood VARCHAR(160),
            schedule_days VARCHAR(160),
            seats_available INTEGER,
            direction VARCHAR(24),
            moderation_status VARCHAR(20) NOT NULL DEFAULT 'pending',
            moderation_note VARCHAR(300),
            moderated_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            moderated_at TIMESTAMP WITH TIME ZONE,
            author_id VARCHAR(128) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_community_listings_school_id ON campus_community_listings (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_community_listings_author_id ON campus_community_listings (author_id)")
    _enable_rls("campus_community_listings")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS campus_community_interests (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            listing_id VARCHAR(36) NOT NULL REFERENCES campus_community_listings(id) ON DELETE CASCADE,
            user_id VARCHAR(128) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            message VARCHAR(500) NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_community_interests_school_id ON campus_community_interests (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_community_interests_listing_id ON campus_community_interests (listing_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_community_interests_user_id ON campus_community_interests (user_id)")
    _enable_rls("campus_community_interests")


def downgrade() -> None:
    for table in ("campus_community_interests", "campus_community_listings"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
        op.execute(f"DROP TABLE IF EXISTS {table}")
