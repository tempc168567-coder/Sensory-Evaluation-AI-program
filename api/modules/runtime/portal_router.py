"""Panelist self-service portal — read profile, view history, update contact info."""
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

from api.core.db import system_session

router = APIRouter(prefix="/portal", tags=["Portal"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class PortalSession(BaseModel):
    id: str
    deployment_name: str
    study_title: str
    started_at: str
    completed_at: str | None = None
    status: str


class PortalSlot(BaseModel):
    id: str
    deployment_name: str
    booth_label: str
    slot_time: str
    status: str


class PortalData(BaseModel):
    panelist_id: str
    display_name: str | None = None
    email: str | None = None
    phone: str | None = None
    recent_sessions: list[PortalSession] = []
    upcoming_slots: list[PortalSlot] = []


class PortalUpdate(BaseModel):
    display_name: str | None = None
    email: str | None = None
    phone: str | None = None


# ── Token helper ──────────────────────────────────────────────────────────────

async def _resolve_token(portal_token: str, db) -> dict:
    row = await db.execute(
        text("""
            SELECT id, display_name,
                   contact->>'email' AS email,
                   contact->>'phone' AS phone
            FROM panelists
            WHERE portal_token = :token AND deleted_at IS NULL
        """),
        {"token": portal_token},
    )
    pan = row.mappings().first()
    if not pan:
        raise HTTPException(status_code=401, detail="Invalid portal token")
    return dict(pan)


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("", response_model=PortalData)
async def get_portal(
    x_portal_token: str = Header(..., alias="X-Portal-Token"),
) -> PortalData:
    async with system_session() as db:
        pan = await _resolve_token(x_portal_token, db)
        pan_id = str(pan["id"])

        sessions_rows = await db.execute(
            text("""
                SELECT s.id, d.name AS deployment_name,
                       sv_s.title AS study_title,
                       s.started_at, s.completed_at, s.status
                FROM sessions s
                JOIN deployments d ON d.id = s.deployment_id
                JOIN study_versions sv ON sv.id = d.study_version_id
                JOIN studies sv_s ON sv_s.id = sv.study_id
                WHERE s.panelist_id = :pan_id
                ORDER BY s.started_at DESC
                LIMIT 20
            """),
            {"pan_id": pan_id},
        )
        sessions = [
            PortalSession(
                id=str(r["id"]),
                deployment_name=r["deployment_name"],
                study_title=r["study_title"],
                started_at=r["started_at"].isoformat() if r["started_at"] else "",
                completed_at=r["completed_at"].isoformat() if r["completed_at"] else None,
                status=r["status"],
            )
            for r in sessions_rows.mappings()
        ]

        slots_rows = await db.execute(
            text("""
                SELECT ss.id, d.name AS deployment_name,
                       ss.booth_label, ss.slot_time, ss.status
                FROM schedule_slots ss
                JOIN deployments d ON d.id = ss.deployment_id
                WHERE ss.panelist_id = :pan_id
                  AND ss.slot_time >= NOW()
                  AND ss.status = 'assigned'
                ORDER BY ss.slot_time ASC
                LIMIT 10
            """),
            {"pan_id": pan_id},
        )
        slots = [
            PortalSlot(
                id=str(r["id"]),
                deployment_name=r["deployment_name"],
                booth_label=r["booth_label"],
                slot_time=r["slot_time"].isoformat() if r["slot_time"] else "",
                status=r["status"],
            )
            for r in slots_rows.mappings()
        ]

        return PortalData(
            panelist_id=pan_id,
            display_name=pan["display_name"],
            email=pan["email"],
            phone=pan["phone"],
            recent_sessions=sessions,
            upcoming_slots=slots,
        )


@router.patch("", response_model=PortalData)
async def update_portal(
    payload: PortalUpdate,
    x_portal_token: str = Header(..., alias="X-Portal-Token"),
) -> PortalData:
    import json
    async with system_session() as db:
        pan = await _resolve_token(x_portal_token, db)
        pan_id = str(pan["id"])

        sets = ["updated_at = NOW()"]
        params: dict = {"id": pan_id}

        if payload.display_name is not None:
            sets.append("display_name = :dn")
            params["dn"] = payload.display_name

        contact_patch: dict = {}
        if payload.email is not None:
            contact_patch["email"] = payload.email
        if payload.phone is not None:
            contact_patch["phone"] = payload.phone
        if contact_patch:
            sets.append("contact = contact || CAST(:contact AS JSONB)")
            params["contact"] = json.dumps(contact_patch)

        await db.execute(
            text(f"UPDATE panelists SET {', '.join(sets)} WHERE id = :id"),
            params,
        )

    # Re-fetch via GET to return consistent PortalData (including sessions/slots)
    return await get_portal(x_portal_token=x_portal_token)
