"""schedule_slots — in-booth scheduler table.

Revision ID: 0005_schedule_slots
Revises: 0004_panelist_import
Create Date: 2026-05-19 14:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0005_schedule_slots"
down_revision = "0004_panelist_import"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # If the baseline created the old tstzrange-based table, drop it so we can
    # recreate with the simpler slot_time design the application code expects.
    op.execute(sa.text("""
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_name = 'schedule_slots' AND column_name = 'slot'
          ) THEN
            DROP TABLE schedule_slots CASCADE;
          END IF;
        END$$
    """))
    op.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS schedule_slots (
          id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          deployment_id UUID NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
          panelist_id   UUID REFERENCES panelists(id),
          booth_label   TEXT NOT NULL,
          slot_time     TIMESTAMPTZ NOT NULL,
          status        TEXT NOT NULL DEFAULT 'open',
          created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          UNIQUE (deployment_id, booth_label, slot_time)
        )
    """))
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS idx_schedule_slots_deployment "
        "ON schedule_slots(deployment_id, slot_time)"
    ))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS schedule_slots"))
