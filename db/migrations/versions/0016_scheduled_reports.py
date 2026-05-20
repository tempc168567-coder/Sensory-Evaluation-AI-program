"""0016 — scheduled_reports table."""
from alembic import op

revision = "0016_scheduled_reports"
down_revision = "0015_panelist_tags"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS scheduled_reports (
            id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            organization_id   UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            study_version_id  UUID NOT NULL REFERENCES study_versions(id) ON DELETE CASCADE,
            name              TEXT NOT NULL,
            format            TEXT NOT NULL DEFAULT 'pdf',
            frequency         TEXT NOT NULL DEFAULT 'weekly',
            recipients        TEXT[] NOT NULL DEFAULT '{}',
            next_run_at       TIMESTAMPTZ NOT NULL,
            last_run_at       TIMESTAMPTZ,
            is_active         BOOLEAN NOT NULL DEFAULT true,
            created_by        UUID REFERENCES users(id),
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_scheduled_reports_org ON scheduled_reports(organization_id)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_scheduled_reports_due ON scheduled_reports(next_run_at) "
        "WHERE is_active = true"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS scheduled_reports")
