"""Add slot_no and correct_blind_code to session_plans.

slot_no: which slot in the design matrix assignment_table this plan occupies.
correct_blind_code: the blind code of the odd sample, stored at plan-creation time
  so analytics jobs can count correct answers without re-parsing the JSONB matrix.

Revision ID: 0003_session_plan_slot
Revises: 0002_sprint1
Create Date: 2026-05-18 00:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0003_session_plan_slot"
down_revision = "0002_sprint1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("ALTER TABLE session_plans ADD COLUMN slot_no INTEGER"))
    op.execute(sa.text("ALTER TABLE session_plans ADD COLUMN correct_blind_code TEXT"))
    op.execute(sa.text("""
        CREATE UNIQUE INDEX idx_sp_deployment_slot
            ON session_plans(deployment_id, slot_no)
            WHERE slot_no IS NOT NULL
    """))


def downgrade() -> None:
    op.execute(sa.text("DROP INDEX IF EXISTS idx_sp_deployment_slot"))
    op.execute(sa.text("ALTER TABLE session_plans DROP COLUMN IF EXISTS correct_blind_code"))
    op.execute(sa.text("ALTER TABLE session_plans DROP COLUMN IF EXISTS slot_no"))
