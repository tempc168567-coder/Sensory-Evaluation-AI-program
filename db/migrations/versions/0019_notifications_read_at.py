"""Add read_at column to notifications table.

The notifications table was created before read_at was included in the
CREATE TABLE statement in 0009 (CREATE TABLE IF NOT EXISTS skipped it on
existing databases). This migration adds the missing column idempotently.

Revision ID: 0019_notifications_read_at
Revises: 0018_rls_late_tables
Create Date: 2026-05-21
"""

import sqlalchemy as sa
from alembic import op

revision = "0019_notifications_read_at"
down_revision = "0018_rls_late_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text(
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS read_at TIMESTAMPTZ"
    ))


def downgrade() -> None:
    op.execute(sa.text(
        "ALTER TABLE notifications DROP COLUMN IF EXISTS read_at"
    ))
