"""panelist_import_jobs table

Revision ID: 0004_panelist_import
Revises: 0003_session_plan_slot
Create Date: 2026-05-19 12:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0004_panelist_import"
down_revision = "0003_session_plan_slot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS panelist_import_jobs (
          id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          organization_id UUID NOT NULL REFERENCES organizations(id),
          status          TEXT NOT NULL DEFAULT 'queued',
          file_path       TEXT,
          total_rows      INT NOT NULL DEFAULT 0,
          imported_rows   INT NOT NULL DEFAULT 0,
          failed_rows     INT NOT NULL DEFAULT 0,
          errors          JSONB NOT NULL DEFAULT '[]'::jsonb,
          created_by      UUID NOT NULL REFERENCES users(id),
          created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          completed_at    TIMESTAMPTZ
        )
    """))
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS idx_panelist_import_jobs_org ON panelist_import_jobs(organization_id, created_at DESC)"
    ))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS panelist_import_jobs"))
