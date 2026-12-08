"""Official student documents (attestation d'inscription, de scolarite, recu de paiement) with QR verification

Revision ID: 20261206_0036
Revises: 20261204_0035
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261206_0036"
down_revision: Union[str, None] = "20261204_0035"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS official_documents (
            id VARCHAR(36) PRIMARY KEY,
            school_id VARCHAR(36) NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
            student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            payment_id VARCHAR(36) REFERENCES tuition_payments(id) ON DELETE SET NULL,
            document_type VARCHAR(32) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'requested',
            reference_number VARCHAR(40),
            verify_code VARCHAR(32),
            academic_year VARCHAR(16),
            purpose VARCHAR(200),
            request_note VARCHAR(500),
            rejection_reason VARCHAR(300),
            revoked_reason VARCHAR(300),
            snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
            requested_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            requested_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            issued_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            issued_at TIMESTAMP WITH TIME ZONE,
            revoked_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
            revoked_at TIMESTAMP WITH TIME ZONE,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_official_documents_school_id ON official_documents (school_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_official_documents_student_id ON official_documents (student_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_official_documents_status ON official_documents (status)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_official_documents_reference_number ON official_documents (reference_number)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_official_documents_verify_code ON official_documents (verify_code)")

    op.execute("ALTER TABLE official_documents ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE official_documents FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_official_documents ON official_documents")
    op.execute(
        """
        CREATE POLICY tenant_isolation_official_documents ON official_documents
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
    # Public QR check knows only the verify_code, never the school: allow reading that exact row.
    op.execute("DROP POLICY IF EXISTS official_documents_verify_lookup ON official_documents")
    op.execute(
        """
        CREATE POLICY official_documents_verify_lookup ON official_documents
        FOR SELECT
        USING (
            verify_code IS NOT NULL
            AND verify_code = current_setting('app.official_document_verify_code', true)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS official_documents_verify_lookup ON official_documents")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_official_documents ON official_documents")
    op.execute("DROP TABLE IF EXISTS official_documents")
