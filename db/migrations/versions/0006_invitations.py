"""invitations — per-panelist email invitation tracking.

Revision ID: 0006_invitations
Revises: 0005_schedule_slots
Create Date: 2026-05-19 15:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0006_invitations"
down_revision = "0005_schedule_slots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS invitations (
          id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          deployment_id UUID NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
          panelist_id   UUID NOT NULL REFERENCES panelists(id),
          email         TEXT NOT NULL,
          status        TEXT NOT NULL DEFAULT 'queued',
          error_detail  TEXT,
          sent_at       TIMESTAMPTZ,
          created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          UNIQUE (deployment_id, panelist_id)
        )
    """))
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS idx_invitations_deployment ON invitations(deployment_id, status)"
    ))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS invitations"))
