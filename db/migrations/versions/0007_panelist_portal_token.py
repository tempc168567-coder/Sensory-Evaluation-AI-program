"""portal_token — per-panelist self-service access token.

Revision ID: 0007_panelist_portal_token
Revises: 0006_invitations
Create Date: 2026-05-19 16:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0007_panelist_portal_token"
down_revision = "0006_invitations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text(
        "ALTER TABLE panelists ADD COLUMN IF NOT EXISTS portal_token UUID NOT NULL DEFAULT gen_random_uuid()"
    ))
    op.execute(sa.text(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_panelists_portal_token ON panelists(portal_token)"
    ))


def downgrade() -> None:
    op.execute(sa.text("DROP INDEX IF EXISTS idx_panelists_portal_token"))
    op.execute(sa.text("ALTER TABLE panelists DROP COLUMN IF EXISTS portal_token"))
