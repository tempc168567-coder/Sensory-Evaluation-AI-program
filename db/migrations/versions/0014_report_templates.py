"""Add report_templates table."""
import sqlalchemy as sa
from alembic import op

revision = "0014_report_templates"
down_revision = "0013_schedule_panelist_unique"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS report_templates (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            name            TEXT NOT NULL,
            css_override    TEXT,
            header_html     TEXT,
            is_default      BOOLEAN NOT NULL DEFAULT false,
            created_by      UUID NOT NULL REFERENCES users(id),
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """))
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS ix_report_templates_org ON report_templates(organization_id)"
    ))


def downgrade() -> None:
    op.execute(sa.text("DROP INDEX IF EXISTS ix_report_templates_org"))
    op.execute(sa.text("DROP TABLE IF EXISTS report_templates"))
