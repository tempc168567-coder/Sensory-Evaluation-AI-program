"""panel_metrics — per-panelist QDA performance metrics.

Revision ID: 0008_panel_metrics
Revises: 0007_panelist_portal_token
Create Date: 2026-05-20 10:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0008_panel_metrics"
down_revision = "0007_panelist_portal_token"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS panel_metrics (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            deployment_id   UUID NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
            panelist_id     UUID NOT NULL,
            question_code   TEXT NOT NULL,
            panelist_label  TEXT,
            n_samples       INTEGER,
            n_reps          INTEGER,
            panelist_f      NUMERIC(10, 4),
            panelist_p      NUMERIC(10, 6),
            can_discriminate BOOLEAN,
            agreement_r     NUMERIC(10, 4),
            retest_r        NUMERIC(10, 4),
            computed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """))
    op.execute(sa.text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uix_panel_metrics "
        "ON panel_metrics(deployment_id, panelist_id, question_code)"
    ))
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS ix_panel_metrics_dep ON panel_metrics(deployment_id)"
    ))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS panel_metrics"))
