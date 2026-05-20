"""timeseries_points + notifications tables.

Revision ID: 0009_timeseries_notifications
Revises: 0008_panel_metrics
Create Date: 2026-05-20 14:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0009_timeseries_notifications"
down_revision = "0008_panel_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # tds_event enum (may already exist from baseline — use IF NOT EXISTS guard)
    op.execute(sa.text("DO $$ BEGIN CREATE TYPE tds_event AS ENUM ('start','dominant','stop'); EXCEPTION WHEN duplicate_object THEN NULL; END $$"))
    op.execute(sa.text("DO $$ BEGIN CREATE TYPE notification_channel AS ENUM ('email','sms','push','in_app'); EXCEPTION WHEN duplicate_object THEN NULL; END $$"))

    op.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS timeseries_points (
            id                BIGSERIAL PRIMARY KEY,
            response_value_id UUID NOT NULL REFERENCES response_values(id) ON DELETE CASCADE,
            t_ms              INTEGER NOT NULL,
            attribute_id      UUID REFERENCES attributes(id),
            event             tds_event,
            intensity         NUMERIC
        )
    """))
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS idx_ts_rv ON timeseries_points(response_value_id, t_ms)"
    ))

    op.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS notifications (
            id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            panelist_id   UUID REFERENCES panelists(id) ON DELETE CASCADE,
            user_id       UUID REFERENCES users(id) ON DELETE CASCADE,
            channel       notification_channel NOT NULL DEFAULT 'in_app',
            subject       TEXT,
            body          TEXT NOT NULL,
            related_type  TEXT,
            related_id    UUID,
            scheduled_for TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            sent_at       TIMESTAMPTZ,
            read_at       TIMESTAMPTZ,
            delivery_meta JSONB NOT NULL DEFAULT '{}'::jsonb,
            CHECK (panelist_id IS NOT NULL OR user_id IS NOT NULL)
        )
    """))
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS idx_notif_pending "
        "ON notifications(scheduled_for) WHERE sent_at IS NULL"
    ))
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id) WHERE user_id IS NOT NULL"
    ))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS notifications"))
    op.execute(sa.text("DROP TABLE IF EXISTS timeseries_points"))
