"""0017 — user_invitations table."""
from alembic import op

revision = "0017_user_invitations"
down_revision = "0016_scheduled_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS user_invitations (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            email           TEXT NOT NULL,
            role            TEXT NOT NULL DEFAULT 'researcher',
            token           UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
            invited_by      UUID REFERENCES users(id),
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at      TIMESTAMPTZ NOT NULL DEFAULT now() + INTERVAL '7 days',
            accepted_at     TIMESTAMPTZ
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invitations_token ON user_invitations(token)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invitations_org ON user_invitations(organization_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS user_invitations")
