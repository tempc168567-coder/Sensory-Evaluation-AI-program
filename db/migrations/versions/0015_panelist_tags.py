"""Add tags column to panelists."""
import sqlalchemy as sa
from alembic import op

revision = "0015_panelist_tags"
down_revision = "0014_report_templates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "panelists",
        sa.Column(
            "tags",
            sa.ARRAY(sa.Text),
            server_default="{}",
            nullable=False,
        ),
    )
    op.create_index(
        "ix_panelists_tags",
        "panelists",
        ["tags"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_panelists_tags", "panelists")
    op.drop_column("panelists", "tags")
