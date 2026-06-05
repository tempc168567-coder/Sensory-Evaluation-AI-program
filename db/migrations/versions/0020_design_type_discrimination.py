"""Add discrimination test design types to design_type enum.

triangle, duo_trio, tetrad, paired_comparison, two_afc, three_afc were
missing from the enum — they were previously applied as a manual ALTER TYPE
to the running DB but never committed to a migration, so they were lost on
every fresh database initialisation.

Revision ID: 0020_design_type_discrimination
Revises: 0019_notifications_read_at
Create Date: 2026-06-05
"""

import sqlalchemy as sa
from alembic import op

revision = "0020_design_type_discrimination"
down_revision = "0019_notifications_read_at"
branch_labels = None
depends_on = None

_NEW_VALUES = ["triangle", "duo_trio", "tetrad", "paired_comparison", "two_afc", "three_afc"]


def upgrade() -> None:
    for v in _NEW_VALUES:
        op.execute(sa.text(f"ALTER TYPE design_type ADD VALUE IF NOT EXISTS '{v}'"))


def downgrade() -> None:
    # PostgreSQL does not support removing enum values; downgrade is a no-op.
    pass
