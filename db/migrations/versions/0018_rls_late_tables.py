"""Epic 9.1 addendum — RLS for tables added after migration 0010.

report_templates (0014), scheduled_reports (0016), and user_invitations (0017)
all carry organization_id and must be scoped to the authenticated org.
The app_role() / app_org_id() helper functions were created in migration 0010.

Revision ID: 0018_rls_late_tables
Revises: 0017_user_invitations
"""
import sqlalchemy as sa
from alembic import op

revision = "0018_rls_late_tables"
down_revision = "0017_user_invitations"
branch_labels = None
depends_on = None

_TABLES = ("report_templates", "scheduled_reports", "user_invitations")


def _exec(sql: str) -> None:
    op.execute(sa.text(sql))


def upgrade() -> None:
    for table in _TABLES:
        _exec(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        _exec(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        _exec(f"""
            CREATE POLICY org_rls ON {table}
            USING  (app_role() = 'system' OR organization_id = app_org_id())
            WITH CHECK (app_role() = 'system' OR organization_id = app_org_id())
        """)


def downgrade() -> None:
    for table in _TABLES:
        _exec(f"DROP POLICY IF EXISTS org_rls ON {table}")
        _exec(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        _exec(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
