"""schedule_panelist_unique — prevent panelist double-booking.

Revision ID: 0013_schedule_panelist_unique
Revises: 0012_anonymize_marker
Create Date: 2026-05-20 18:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0013_schedule_panelist_unique"
down_revision = "0012_anonymize_marker"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Prevent same panelist from being booked into two slots at the same time.
    # NULLs are excluded from UNIQUE in PG so open slots are unaffected.
    op.execute(sa.text(
        "ALTER TABLE schedule_slots "
        "ADD CONSTRAINT uq_panelist_slot_time UNIQUE (panelist_id, slot_time)"
    ))


def downgrade() -> None:
    op.execute(sa.text(
        "ALTER TABLE schedule_slots "
        "DROP CONSTRAINT IF EXISTS uq_panelist_slot_time"
    ))
