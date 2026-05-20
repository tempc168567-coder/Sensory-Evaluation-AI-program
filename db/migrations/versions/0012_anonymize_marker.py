"""Epic 9.3 — GDPR anonymization marker column.

Adds anonymized_at to panelists so the anonymize endpoint can be made
idempotent and the UI can show which panelists have been scrubbed.

Revision ID: 0012_anonymize_marker
Revises: 0011_audit_triggers
"""
import sqlalchemy as sa
from alembic import op

revision = "0012_anonymize_marker"
down_revision = "0011_audit_triggers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text(
        "ALTER TABLE panelists ADD COLUMN IF NOT EXISTS anonymized_at TIMESTAMPTZ"
    ))
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS idx_panelists_anonymized "
        "ON panelists(anonymized_at) WHERE anonymized_at IS NOT NULL"
    ))


def downgrade() -> None:
    op.execute(sa.text("DROP INDEX IF EXISTS idx_panelists_anonymized"))
    op.execute(sa.text("ALTER TABLE panelists DROP COLUMN IF EXISTS anonymized_at"))
