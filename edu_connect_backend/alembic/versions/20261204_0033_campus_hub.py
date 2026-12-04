"""Campus hub tables: partner offers, requests/orders, and lost & found

Revision ID: 20261204_0033
Revises: 20261127_0032
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261204_0033"
down_revision: Union[str, None] = "20261127_0032"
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
        CREATE TABLE IF NOT EXISTS campus_offers (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            broadcast_group_id VARCHAR(36),
            is_network_wide BOOLEAN NOT NULL DEFAULT FALSE,
            offer_type VARCHAR(24) NOT NULL DEFAULT 'partnership',
            title VARCHAR(200) NOT NULL,
            partner_name VARCHAR(160) NOT NULL,
            description TEXT NOT NULL,
            badge_label VARCHAR(60),
            promo_code VARCHAR(80),
            price_dzd INTEGER,
            location VARCHAR(200),
            contact_info VARCHAR(200),
            valid_until DATE,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_offers_school_id ON campus_offers (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_offers_broadcast_group_id ON campus_offers (broadcast_group_id)")
    _enable_rls("campus_offers")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS campus_offer_requests (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            offer_id VARCHAR(36) NOT NULL REFERENCES campus_offers(id) ON DELETE CASCADE,
            user_id VARCHAR(128) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            student_id VARCHAR(36) REFERENCES students(id) ON DELETE SET NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            note VARCHAR(500),
            status VARCHAR(20) NOT NULL DEFAULT 'pending',
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_offer_requests_school_id ON campus_offer_requests (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_offer_requests_offer_id ON campus_offer_requests (offer_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_offer_requests_user_id ON campus_offer_requests (user_id)")
    _enable_rls("campus_offer_requests")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS campus_lost_items (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            title VARCHAR(200) NOT NULL,
            description TEXT NOT NULL,
            found_location VARCHAR(160),
            found_date DATE NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'found',
            claimed_by_user_id VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            claimed_note VARCHAR(300),
            claimed_at TIMESTAMP WITH TIME ZONE,
            returned_at TIMESTAMP WITH TIME ZONE,
            created_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_campus_lost_items_school_id ON campus_lost_items (school_id)")
    _enable_rls("campus_lost_items")


def downgrade() -> None:
    for table in ("campus_lost_items", "campus_offer_requests", "campus_offers"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
        op.execute(f"DROP TABLE IF EXISTS {table}")
