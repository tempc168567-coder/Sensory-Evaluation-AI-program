"""Thin helper for writing explicit audit_log entries from Python.

Use this for events that are not covered by the DB triggers in migration
0011 (i.e. events with no underlying status change or INSERT on a watched
table), such as user login or external API calls.

DB triggers handle:
  - INSERT on studies, deployments, analyses, panelist_import_jobs
  - UPDATE OF status on study_versions, deployments, sessions, analyses,
    exports, panel_memberships, schedule_slots, panelist_import_jobs

Call audit_event() for anything else (e.g. user.login).
"""
import json
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession


async def audit_event(
    session: AsyncSession,
    *,
    action: str,
    entity_type: str,
    entity_id: UUID,
    actor_id: UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    ip_hash: str | None = None,
) -> None:
    """Insert one row into audit_log within the caller's transaction.

    The audit_insert RLS policy uses WITH CHECK (TRUE), so this works from
    any session context (system, tenant, panelist).
    """
    await session.execute(
        sa.text(
            "INSERT INTO audit_log"
            "(actor_id, action, entity_type, entity_id, before, after, ip_hash) "
            "VALUES (:actor_id, :action, :entity_type, :entity_id, "
            "CAST(:before AS jsonb), CAST(:after AS jsonb), :ip_hash)"
        ),
        {
            "actor_id": actor_id,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "before": json.dumps(before) if before is not None else None,
            "after": json.dumps(after) if after is not None else None,
            "ip_hash": ip_hash,
        },
    )
