"""Screener/quota engine, TCATA and DFC methods.

- question_type: add 'dfc' (difference-from-control / degree-of-difference)
  and 'tcata' (temporal check-all-that-apply).
- tds_event: add 'check' / 'uncheck' events used by TCATA timelines.
- session_status: add 'screened_out' / 'quota_full' terminal statuses set by
  the deployment screener engine.
- quota_claims: one row per (deployment, quota, session) — a session claims a
  quota cell the first time its answers match the quota condition; counting
  claims enforces the limit.

Revision ID: 0021_screener_tcata_dfc
Revises: 0020_design_type_discrimination
Create Date: 2026-07-06
"""

import sqlalchemy as sa
from alembic import op

revision = "0021_screener_tcata_dfc"
down_revision = "0020_design_type_discrimination"
branch_labels = None
depends_on = None


def _exec(sql: str) -> None:
    op.execute(sa.text(sql))


def upgrade() -> None:
    for v in ("dfc", "tcata"):
        _exec(f"ALTER TYPE question_type ADD VALUE IF NOT EXISTS '{v}'")
    for v in ("check", "uncheck"):
        _exec(f"ALTER TYPE tds_event ADD VALUE IF NOT EXISTS '{v}'")
    for v in ("screened_out", "quota_full"):
        _exec(f"ALTER TYPE session_status ADD VALUE IF NOT EXISTS '{v}'")

    _exec("""
        CREATE TABLE quota_claims (
          deployment_id  UUID NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
          quota_name     TEXT NOT NULL,
          session_id     UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
          created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          PRIMARY KEY (deployment_id, quota_name, session_id)
        )
    """)
    _exec("ALTER TABLE quota_claims ENABLE ROW LEVEL SECURITY")
    _exec("ALTER TABLE quota_claims FORCE ROW LEVEL SECURITY")
    _exec("""
        CREATE POLICY org_rls ON quota_claims
        USING  (app_role() = 'system' OR dep_org(deployment_id) = app_org_id())
        WITH CHECK (app_role() = 'system' OR dep_org(deployment_id) = app_org_id())
    """)


def downgrade() -> None:
    _exec("DROP TABLE IF EXISTS quota_claims")
    # PostgreSQL does not support removing enum values; enum changes are a no-op.
