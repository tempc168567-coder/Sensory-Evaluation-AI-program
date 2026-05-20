"""sprint1 — add analyses and exports tables

Revision ID: 0002_sprint1
Revises: 0001_baseline
Create Date: 2026-05-17 12:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_sprint1"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("CREATE TYPE analysis_status AS ENUM ('queued', 'running', 'completed', 'failed')"))
    op.execute(sa.text("CREATE TYPE export_status   AS ENUM ('queued', 'running', 'completed', 'failed')"))
    op.execute(sa.text("""
        CREATE TABLE analyses (
          id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          organization_id   UUID NOT NULL REFERENCES organizations(id),
          study_version_id  UUID NOT NULL REFERENCES study_versions(id),
          deployment_id     UUID REFERENCES deployments(id),
          method            TEXT NOT NULL,
          parameters        JSONB NOT NULL DEFAULT '{}'::jsonb,
          status            analysis_status NOT NULL DEFAULT 'queued',
          progress          NUMERIC NOT NULL DEFAULT 0,
          result            JSONB,
          error_detail      TEXT,
          created_by        UUID NOT NULL REFERENCES users(id),
          created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          started_at        TIMESTAMPTZ,
          completed_at      TIMESTAMPTZ
        )
    """))
    op.execute(sa.text("CREATE INDEX idx_analyses_org ON analyses(organization_id, created_at DESC)"))
    op.execute(sa.text("CREATE INDEX idx_analyses_status ON analyses(status) WHERE status IN ('queued','running')"))
    op.execute(sa.text("""
        CREATE TABLE exports (
          id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          organization_id UUID NOT NULL REFERENCES organizations(id),
          resource_type   TEXT NOT NULL,
          resource_id     UUID NOT NULL,
          export_type     TEXT NOT NULL,
          options         JSONB NOT NULL DEFAULT '{}'::jsonb,
          status          export_status NOT NULL DEFAULT 'queued',
          download_url    TEXT,
          expires_at      TIMESTAMPTZ,
          error_detail    TEXT,
          created_by      UUID NOT NULL REFERENCES users(id),
          created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          completed_at    TIMESTAMPTZ
        )
    """))
    op.execute(sa.text("CREATE INDEX idx_exports_org ON exports(organization_id, created_at DESC)"))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS exports"))
    op.execute(sa.text("DROP TABLE IF EXISTS analyses"))
    op.execute(sa.text("DROP TYPE IF EXISTS export_status"))
    op.execute(sa.text("DROP TYPE IF EXISTS analysis_status"))
