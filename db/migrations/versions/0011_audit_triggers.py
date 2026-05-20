"""Epic 9.2 — Audit log everywhere.

Two kinds of instrumentation:

1. DB-level triggers (automatic, zero application-code changes required):
   - AFTER INSERT on studies, deployments, analyses, panelist_import_jobs
     → logs entity creation with a sanitised JSONB snapshot of the new row.
   - AFTER UPDATE OF status on study_versions, deployments, sessions,
     analyses, exports, panel_memberships, schedule_slots, panelist_import_jobs
     → logs the old-to-new status transition.

   The trigger function reads app.user_id from the GUC set by tenant_session()
   or panelist_session().  System-session writes produce NULL actor_id, which
   is valid (actor_id is nullable).

2. audit_log RLS policy — relaxed INSERT so triggers can write from any role:
   The 0010 migration created a single FOR ALL policy whose WITH CHECK required
   app_role() = 'system'.  We replace it with two policies:
   - FOR SELECT: org-member visibility (same logic as before)
   - FOR INSERT: WITH CHECK (TRUE) — any context can write audit events; no
     application endpoint exposes a POST /audit-log, so this is safe.
   UPDATE and DELETE have no policy → both are denied by default (RLS DENY).

Revision ID: 0011_audit_triggers
Revises: 0010_rls_policies
"""
import sqlalchemy as sa
from alembic import op

revision = "0011_audit_triggers"
down_revision = "0010_rls_policies"
branch_labels = None
depends_on = None

# Columns to strip from JSONB snapshots — never log secrets.
_SENSITIVE_COLS = "ARRAY['hashed_password','access_token','consent','portal_token','demographics','contact']"


def _exec(sql: str) -> None:
    op.execute(sa.text(sql))


def _status_trigger(table: str, action_prefix: str | None = None) -> None:
    """Attach AFTER UPDATE OF status trigger to *table*."""
    prefix = action_prefix or table.rstrip("s").replace("_", ".")
    fn = f"_trig_status_{table}"
    _exec(f"""
        CREATE OR REPLACE FUNCTION {fn}()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE v_actor uuid;
        BEGIN
            BEGIN
                v_actor := NULLIF(current_setting('app.user_id', true), '')::uuid;
            EXCEPTION WHEN OTHERS THEN v_actor := NULL; END;
            IF OLD.status IS DISTINCT FROM NEW.status THEN
                INSERT INTO audit_log(actor_id, action, entity_type, entity_id, before, after)
                VALUES (
                    v_actor,
                    '{prefix}.status_changed',
                    '{table}',
                    NEW.id,
                    jsonb_build_object('status', OLD.status),
                    jsonb_build_object('status', NEW.status)
                );
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    _exec(f"DROP TRIGGER IF EXISTS trg_audit_{table}_status ON {table}")
    _exec(f"""
        CREATE TRIGGER trg_audit_{table}_status
        AFTER UPDATE OF status ON {table}
        FOR EACH ROW EXECUTE FUNCTION {fn}()
    """)


def _insert_trigger(table: str, action: str) -> None:
    """Attach AFTER INSERT trigger to *table*, logging a sanitised row snapshot."""
    fn = f"_trig_insert_{table}"
    _exec(f"""
        CREATE OR REPLACE FUNCTION {fn}()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE v_actor uuid;
        BEGIN
            BEGIN
                v_actor := NULLIF(current_setting('app.user_id', true), '')::uuid;
            EXCEPTION WHEN OTHERS THEN v_actor := NULL; END;
            INSERT INTO audit_log(actor_id, action, entity_type, entity_id, before, after)
            VALUES (
                v_actor,
                '{action}',
                '{table}',
                NEW.id,
                NULL,
                to_jsonb(NEW) - {_SENSITIVE_COLS}
            );
            RETURN NEW;
        END;
        $$
    """)
    _exec(f"DROP TRIGGER IF EXISTS trg_audit_{table}_insert ON {table}")
    _exec(f"""
        CREATE TRIGGER trg_audit_{table}_insert
        AFTER INSERT ON {table}
        FOR EACH ROW EXECUTE FUNCTION {fn}()
    """)


def upgrade() -> None:
    # ── 1. Fix audit_log RLS policy ─────────────────────────────────────────
    # Drop the combined FOR ALL policy from 0010; replace with two purpose-built
    # policies so that INSERT is always permitted (needed by triggers) while
    # SELECT remains org-scoped.
    _exec("DROP POLICY IF EXISTS org_rls ON audit_log")

    _exec("""
        CREATE POLICY audit_select ON audit_log FOR SELECT
        USING (
            app_role() = 'system'
            OR actor_id = app_user_id()
            OR EXISTS (
                SELECT 1 FROM organization_members om
                WHERE om.user_id = actor_id
                  AND om.organization_id = app_org_id()
            )
        )
    """)

    # Triggers (and the Python helper) need to INSERT regardless of current role.
    _exec("""
        CREATE POLICY audit_insert ON audit_log FOR INSERT
        WITH CHECK (TRUE)
    """)

    # ── 2. Status-change triggers ────────────────────────────────────────────
    _status_trigger("study_versions",       "study_version")
    _status_trigger("deployments",          "deployment")
    _status_trigger("sessions",             "session")
    _status_trigger("analyses",             "analysis")
    _status_trigger("exports",              "export")
    _status_trigger("panel_memberships",    "panel_membership")
    _status_trigger("schedule_slots",       "schedule_slot")
    _status_trigger("panelist_import_jobs", "panelist_import")

    # ── 3. INSERT (creation) triggers ────────────────────────────────────────
    _insert_trigger("studies",              "study.created")
    _insert_trigger("deployments",          "deployment.created")
    _insert_trigger("analyses",             "analysis.submitted")
    _insert_trigger("panelist_import_jobs", "panelist_import.started")


def downgrade() -> None:
    # Remove INSERT triggers
    for table in ("studies", "deployments", "analyses", "panelist_import_jobs"):
        _exec(f"DROP TRIGGER IF EXISTS trg_audit_{table}_insert ON {table}")
        _exec(f"DROP FUNCTION IF EXISTS _trig_insert_{table}()")

    # Remove status triggers
    for table in (
        "study_versions", "deployments", "sessions", "analyses",
        "exports", "panel_memberships", "schedule_slots", "panelist_import_jobs",
    ):
        _exec(f"DROP TRIGGER IF EXISTS trg_audit_{table}_status ON {table}")
        _exec(f"DROP FUNCTION IF EXISTS _trig_status_{table}()")

    # Restore original audit_log policy from 0010
    _exec("DROP POLICY IF EXISTS audit_select ON audit_log")
    _exec("DROP POLICY IF EXISTS audit_insert ON audit_log")
    _exec("""
        CREATE POLICY org_rls ON audit_log
        USING (
            app_role() = 'system'
            OR actor_id = app_user_id()
            OR EXISTS (
                SELECT 1 FROM organization_members om
                WHERE om.user_id = actor_id
                  AND om.organization_id = app_org_id()
            )
        )
        WITH CHECK (app_role() = 'system')
    """)
