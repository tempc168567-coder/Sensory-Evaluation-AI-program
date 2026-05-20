"""Epic 9.1 — Row-Level Security policies.

All application tables get ENABLE FORCE ROW LEVEL SECURITY.  Policies read
from GUC variables that db.py sets via SET LOCAL inside each session context:

    app.role          – 'system' | 'admin' | 'researcher' | 'panel_manager'
                        | 'viewer' | 'panelist'
    app.org_id        – UUID of the authenticated organisation
    app.user_id       – UUID of the authenticated staff user
    app.panelist_id   – UUID of the authenticated panelist
    app.session_id    – UUID of the active panelist session
    app.deployment_id – UUID of the deployment the panelist is evaluating

system_session() bypasses every policy via app.role = 'system'.
tenant_session() scopes to a single organisation.
panelist_session() scopes to a single panelist + their active session.

Revision ID: 0010_rls_policies
Revises: 0009_timeseries_notifications
"""
import sqlalchemy as sa
from alembic import op

revision = "0010_rls_policies"
down_revision = "0009_timeseries_notifications"
branch_labels = None
depends_on = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _exec(sql: str) -> None:
    op.execute(sa.text(sql))


def _enable_rls(table: str) -> None:
    _exec(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    _exec(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def _policy(table: str, using: str, check: str | None = None) -> None:
    """Create a single permissive policy covering all commands."""
    _exec(f"DROP POLICY IF EXISTS org_rls ON {table}")
    check_clause = f" WITH CHECK ({check})" if check else ""
    _exec(f"""
        CREATE POLICY org_rls ON {table}
        USING ({using})
        {check_clause}
    """)


# ---------------------------------------------------------------------------
# Upgrade
# ---------------------------------------------------------------------------

def upgrade() -> None:
    # ── 1. Helper functions ──────────────────────────────────────────────────
    # Safe extractors: return NULL if the GUC is missing or blank.
    _exec("""
        CREATE OR REPLACE FUNCTION app_role() RETURNS text LANGUAGE sql STABLE PARALLEL SAFE AS $$
            SELECT COALESCE(current_setting('app.role', true), '')
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION app_org_id() RETURNS uuid LANGUAGE sql STABLE PARALLEL SAFE AS $$
            SELECT NULLIF(current_setting('app.org_id', true), '')::uuid
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION app_user_id() RETURNS uuid LANGUAGE sql STABLE PARALLEL SAFE AS $$
            SELECT NULLIF(current_setting('app.user_id', true), '')::uuid
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION app_panelist_id() RETURNS uuid LANGUAGE sql STABLE PARALLEL SAFE AS $$
            SELECT NULLIF(current_setting('app.panelist_id', true), '')::uuid
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION app_session_id() RETURNS uuid LANGUAGE sql STABLE PARALLEL SAFE AS $$
            SELECT NULLIF(current_setting('app.session_id', true), '')::uuid
        $$
    """)

    # Lookup helpers: traverse FK chains once and cache via STABLE.
    _exec("""
        CREATE OR REPLACE FUNCTION sv_org(sv_id uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT s.organization_id
            FROM study_versions sv
            JOIN studies s ON s.id = sv.study_id
            WHERE sv.id = sv_id
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION dep_org(dep_id uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT sv_org(d.study_version_id)
            FROM deployments d
            WHERE d.id = dep_id
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION sess_org(sess_id uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT dep_org(s.deployment_id)
            FROM sessions s
            WHERE s.id = sess_id
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION rv_org(rv_id uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT sess_org(r.session_id)
            FROM response_values rv
            JOIN responses r ON r.id = rv.response_id
            WHERE rv.id = rv_id
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION sp_org(sp_id uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT dep_org(sp.deployment_id)
            FROM session_plans sp
            WHERE sp.id = sp_id
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION panel_org(panel_id uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT p.organization_id FROM panels p WHERE p.id = panel_id
        $$
    """)
    _exec("""
        CREATE OR REPLACE FUNCTION pm_org(pm_id uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT panel_org(pm.panel_id)
            FROM panel_memberships pm
            WHERE pm.id = pm_id
        $$
    """)

    # Panelist ownership shortcuts.
    _exec("""
        CREATE OR REPLACE FUNCTION panelist_context() RETURNS bool LANGUAGE sql STABLE AS $$
            SELECT app_role() = 'panelist'
        $$
    """)

    # ── 2. Identity tables ───────────────────────────────────────────────────

    # organizations: staff see their own org; system sees all.
    _enable_rls("organizations")
    _policy(
        "organizations",
        using="app_role() = 'system' OR id = app_org_id()",
        check="app_role() = 'system' OR id = app_org_id()",
    )

    # organization_members: scoped to the staff user's org.
    _enable_rls("organization_members")
    _policy(
        "organization_members",
        using="app_role() = 'system' OR organization_id = app_org_id()",
        check="app_role() = 'system' OR organization_id = app_org_id()",
    )

    # users: staff see users that belong to their org; also always see self.
    _enable_rls("users")
    _policy(
        "users",
        using="""
            app_role() = 'system'
            OR id = app_user_id()
            OR EXISTS (
                SELECT 1 FROM organization_members om
                WHERE om.user_id = id
                  AND om.organization_id = app_org_id()
            )
        """,
        check="""
            app_role() = 'system'
            OR id = app_user_id()
            OR EXISTS (
                SELECT 1 FROM organization_members om
                WHERE om.user_id = id
                  AND om.organization_id = app_org_id()
            )
        """,
    )

    # ── 3. Lexicons & Attributes ─────────────────────────────────────────────

    _enable_rls("lexicons")
    _policy(
        "lexicons",
        using="app_role() = 'system' OR organization_id = app_org_id()",
        check="app_role() = 'system' OR organization_id = app_org_id()",
    )

    _enable_rls("attributes")
    _policy(
        "attributes",
        using="app_role() = 'system' OR organization_id = app_org_id()",
        check="app_role() = 'system' OR organization_id = app_org_id()",
    )

    # attribute_lexicon_memberships: via lexicon → org.
    _enable_rls("attribute_lexicon_memberships")
    _policy(
        "attribute_lexicon_memberships",
        using="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM lexicons l
                WHERE l.id = lexicon_id
                  AND l.organization_id = app_org_id()
            )
        """,
        check="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM lexicons l
                WHERE l.id = lexicon_id
                  AND l.organization_id = app_org_id()
            )
        """,
    )

    # ── 4. Products & Samples ────────────────────────────────────────────────

    _enable_rls("products")
    _policy(
        "products",
        using="app_role() = 'system' OR organization_id = app_org_id()",
        check="app_role() = 'system' OR organization_id = app_org_id()",
    )

    # samples: via product → org.
    _enable_rls("samples")
    _policy(
        "samples",
        using="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM products p
                WHERE p.id = product_id
                  AND p.organization_id = app_org_id()
            )
        """,
        check="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM products p
                WHERE p.id = product_id
                  AND p.organization_id = app_org_id()
            )
        """,
    )

    # ── 5. Studies & Versions ────────────────────────────────────────────────

    _enable_rls("studies")
    _policy(
        "studies",
        using="app_role() = 'system' OR organization_id = app_org_id()",
        check="app_role() = 'system' OR organization_id = app_org_id()",
    )

    _enable_rls("study_versions")
    _policy(
        "study_versions",
        using="app_role() = 'system' OR sv_org(id) = app_org_id()",
        check="app_role() = 'system' OR sv_org(id) = app_org_id()",
    )

    # ── 6. Questionnaire ─────────────────────────────────────────────────────

    _enable_rls("questions")
    _policy(
        "questions",
        using="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
        check="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
    )

    _enable_rls("question_options")
    _policy(
        "question_options",
        using="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM questions q
                WHERE q.id = question_id
                  AND sv_org(q.study_version_id) = app_org_id()
            )
        """,
        check="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM questions q
                WHERE q.id = question_id
                  AND sv_org(q.study_version_id) = app_org_id()
            )
        """,
    )

    _enable_rls("study_attributes")
    _policy(
        "study_attributes",
        using="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
        check="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
    )

    _enable_rls("study_samples")
    _policy(
        "study_samples",
        using="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
        check="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
    )

    _enable_rls("design_matrices")
    _policy(
        "design_matrices",
        using="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
        check="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
    )

    # ── 7. Deployments ───────────────────────────────────────────────────────

    _enable_rls("deployments")
    _policy(
        "deployments",
        using="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
        check="app_role() = 'system' OR sv_org(study_version_id) = app_org_id()",
    )

    # schedule_slots: via deployment; panelists see slots they are booked into.
    _enable_rls("schedule_slots")
    _policy(
        "schedule_slots",
        using="""
            app_role() = 'system'
            OR dep_org(deployment_id) = app_org_id()
            OR (panelist_context() AND panelist_id = app_panelist_id())
        """,
        check="""
            app_role() = 'system'
            OR dep_org(deployment_id) = app_org_id()
        """,
    )

    # invitations: via deployment.
    _enable_rls("invitations")
    _policy(
        "invitations",
        using="""
            app_role() = 'system'
            OR dep_org(deployment_id) = app_org_id()
            OR (panelist_context() AND panelist_id = app_panelist_id())
        """,
        check="""
            app_role() = 'system'
            OR dep_org(deployment_id) = app_org_id()
        """,
    )

    # ── 8. Panelists & Panels ────────────────────────────────────────────────

    # panelists: staff see org's panelists; a panelist sees their own record.
    _enable_rls("panelists")
    _policy(
        "panelists",
        using="""
            app_role() = 'system'
            OR organization_id = app_org_id()
            OR (panelist_context() AND id = app_panelist_id())
        """,
        check="""
            app_role() = 'system'
            OR organization_id = app_org_id()
        """,
    )

    _enable_rls("panels")
    _policy(
        "panels",
        using="app_role() = 'system' OR organization_id = app_org_id()",
        check="app_role() = 'system' OR organization_id = app_org_id()",
    )

    _enable_rls("panel_memberships")
    _policy(
        "panel_memberships",
        using="""
            app_role() = 'system'
            OR panel_org(panel_id) = app_org_id()
        """,
        check="""
            app_role() = 'system'
            OR panel_org(panel_id) = app_org_id()
        """,
    )

    _enable_rls("performance_metrics")
    _policy(
        "performance_metrics",
        using="""
            app_role() = 'system'
            OR pm_org(panel_membership_id) = app_org_id()
        """,
        check="""
            app_role() = 'system'
            OR pm_org(panel_membership_id) = app_org_id()
        """,
    )

    # panelist_import_jobs: direct org_id.
    _enable_rls("panelist_import_jobs")
    _policy(
        "panelist_import_jobs",
        using="app_role() = 'system' OR organization_id = app_org_id()",
        check="app_role() = 'system' OR organization_id = app_org_id()",
    )

    # ── 9. Sessions & Runtime ────────────────────────────────────────────────

    # session_plans: staff via deployment; panelist sees their own plan.
    _enable_rls("session_plans")
    _policy(
        "session_plans",
        using="""
            app_role() = 'system'
            OR dep_org(deployment_id) = app_org_id()
            OR (panelist_context() AND panelist_id = app_panelist_id())
        """,
        check="""
            app_role() = 'system'
            OR dep_org(deployment_id) = app_org_id()
            OR (panelist_context() AND panelist_id = app_panelist_id())
        """,
    )

    # servings: staff via session_plan; panelist via their plan.
    _enable_rls("servings")
    _policy(
        "servings",
        using="""
            app_role() = 'system'
            OR sp_org(session_plan_id) = app_org_id()
            OR (panelist_context() AND EXISTS (
                SELECT 1 FROM session_plans sp
                WHERE sp.id = session_plan_id
                  AND sp.panelist_id = app_panelist_id()
            ))
        """,
        check="""
            app_role() = 'system'
            OR sp_org(session_plan_id) = app_org_id()
            OR (panelist_context() AND EXISTS (
                SELECT 1 FROM session_plans sp
                WHERE sp.id = session_plan_id
                  AND sp.panelist_id = app_panelist_id()
            ))
        """,
    )

    # sessions: staff via deployment chain; panelist sees own sessions.
    _enable_rls("sessions")
    _policy(
        "sessions",
        using="""
            app_role() = 'system'
            OR dep_org(deployment_id) = app_org_id()
            OR (panelist_context() AND panelist_id = app_panelist_id())
        """,
        check="""
            app_role() = 'system'
            OR dep_org(deployment_id) = app_org_id()
            OR (panelist_context() AND panelist_id = app_panelist_id())
        """,
    )

    # responses: staff via session → deployment; panelist via their sessions.
    _enable_rls("responses")
    _policy(
        "responses",
        using="""
            app_role() = 'system'
            OR sess_org(session_id) = app_org_id()
            OR (panelist_context() AND EXISTS (
                SELECT 1 FROM sessions s
                WHERE s.id = session_id
                  AND s.panelist_id = app_panelist_id()
            ))
        """,
        check="""
            app_role() = 'system'
            OR sess_org(session_id) = app_org_id()
            OR (panelist_context() AND EXISTS (
                SELECT 1 FROM sessions s
                WHERE s.id = session_id
                  AND s.panelist_id = app_panelist_id()
            ))
        """,
    )

    # response_values: via response → session.
    _enable_rls("response_values")
    _policy(
        "response_values",
        using="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM responses r
                WHERE r.id = response_id
                  AND sess_org(r.session_id) = app_org_id()
            )
            OR (panelist_context() AND EXISTS (
                SELECT 1 FROM responses r
                JOIN sessions s ON s.id = r.session_id
                WHERE r.id = response_id
                  AND s.panelist_id = app_panelist_id()
            ))
        """,
        check="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM responses r
                WHERE r.id = response_id
                  AND sess_org(r.session_id) = app_org_id()
            )
            OR (panelist_context() AND EXISTS (
                SELECT 1 FROM responses r
                JOIN sessions s ON s.id = r.session_id
                WHERE r.id = response_id
                  AND s.panelist_id = app_panelist_id()
            ))
        """,
    )

    # timeseries_points: via response_value → response → session.
    _enable_rls("timeseries_points")
    _policy(
        "timeseries_points",
        using="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM response_values rv
                JOIN responses r ON r.id = rv.response_id
                WHERE rv.id = response_value_id
                  AND sess_org(r.session_id) = app_org_id()
            )
            OR (panelist_context() AND EXISTS (
                SELECT 1 FROM response_values rv
                JOIN responses r ON r.id = rv.response_id
                JOIN sessions s  ON s.id = r.session_id
                WHERE rv.id = response_value_id
                  AND s.panelist_id = app_panelist_id()
            ))
        """,
        check="""
            app_role() = 'system'
            OR EXISTS (
                SELECT 1 FROM response_values rv
                JOIN responses r ON r.id = rv.response_id
                WHERE rv.id = response_value_id
                  AND sess_org(r.session_id) = app_org_id()
            )
            OR (panelist_context() AND EXISTS (
                SELECT 1 FROM response_values rv
                JOIN responses r ON r.id = rv.response_id
                JOIN sessions s  ON s.id = r.session_id
                WHERE rv.id = response_value_id
                  AND s.panelist_id = app_panelist_id()
            ))
        """,
    )

    # ── 10. Analytics & Exports ──────────────────────────────────────────────

    _enable_rls("analyses")
    _policy(
        "analyses",
        using="app_role() = 'system' OR organization_id = app_org_id()",
        check="app_role() = 'system' OR organization_id = app_org_id()",
    )

    _enable_rls("exports")
    _policy(
        "exports",
        using="app_role() = 'system' OR organization_id = app_org_id()",
        check="app_role() = 'system' OR organization_id = app_org_id()",
    )

    # panel_metrics: via deployment.
    _enable_rls("panel_metrics")
    _policy(
        "panel_metrics",
        using="app_role() = 'system' OR dep_org(deployment_id) = app_org_id()",
        check="app_role() = 'system' OR dep_org(deployment_id) = app_org_id()",
    )

    # ── 11. Notifications ────────────────────────────────────────────────────

    # notifications: user sees their own; panelist sees their own.
    _enable_rls("notifications")
    _policy(
        "notifications",
        using="""
            app_role() = 'system'
            OR (user_id IS NOT NULL AND user_id = app_user_id())
            OR (panelist_context() AND panelist_id = app_panelist_id())
        """,
        check="""
            app_role() = 'system'
            OR (user_id IS NOT NULL AND user_id = app_user_id())
            OR (panelist_context() AND panelist_id = app_panelist_id())
        """,
    )

    # ── 12. Audit log ────────────────────────────────────────────────────────

    # audit_log: staff see entries by org members; system sees all.
    # Writes only by system (API code writes via system_session for audit events).
    _enable_rls("audit_log")
    _policy(
        "audit_log",
        using="""
            app_role() = 'system'
            OR actor_id = app_user_id()
            OR EXISTS (
                SELECT 1 FROM organization_members om
                WHERE om.user_id = actor_id
                  AND om.organization_id = app_org_id()
            )
        """,
        check="app_role() = 'system'",
    )


# ---------------------------------------------------------------------------
# Downgrade
# ---------------------------------------------------------------------------

TABLES_WITH_RLS = [
    "organizations",
    "organization_members",
    "users",
    "lexicons",
    "attributes",
    "attribute_lexicon_memberships",
    "products",
    "samples",
    "studies",
    "study_versions",
    "questions",
    "question_options",
    "study_attributes",
    "study_samples",
    "design_matrices",
    "deployments",
    "schedule_slots",
    "invitations",
    "panelists",
    "panels",
    "panel_memberships",
    "performance_metrics",
    "panelist_import_jobs",
    "session_plans",
    "servings",
    "sessions",
    "responses",
    "response_values",
    "timeseries_points",
    "analyses",
    "exports",
    "panel_metrics",
    "notifications",
    "audit_log",
]

HELPER_FUNCTIONS = [
    "app_role()",
    "app_org_id()",
    "app_user_id()",
    "app_panelist_id()",
    "app_session_id()",
    "sv_org(uuid)",
    "dep_org(uuid)",
    "sess_org(uuid)",
    "rv_org(uuid)",
    "sp_org(uuid)",
    "panel_org(uuid)",
    "pm_org(uuid)",
    "panelist_context()",
]


def downgrade() -> None:
    for table in TABLES_WITH_RLS:
        op.execute(sa.text(f"DROP POLICY IF EXISTS org_rls ON {table}"))
        op.execute(sa.text(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))

    for fn in HELPER_FUNCTIONS:
        op.execute(sa.text(f"DROP FUNCTION IF EXISTS {fn} CASCADE"))
