"""Scheduled report CRUD."""
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound

router = APIRouter(prefix="/scheduled-reports", tags=["Exports"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class ScheduledReportCreate(BaseModel):
    study_version_id: UUID
    name: str
    format: str = Field(default="pdf", pattern=r"^(pdf|docx|csv)$")
    frequency: str = Field(default="weekly", pattern=r"^(daily|weekly|monthly)$")
    recipients: list[str] = []
    first_run_at: datetime


class ScheduledReportPatch(BaseModel):
    name: str | None = None
    format: str | None = None
    frequency: str | None = None
    recipients: list[str] | None = None
    next_run_at: datetime | None = None
    is_active: bool | None = None


class ScheduledReportPublic(BaseModel):
    id: UUID
    study_version_id: UUID
    name: str
    format: str
    frequency: str
    recipients: list[str]
    next_run_at: datetime
    last_run_at: datetime | None
    is_active: bool
    created_at: datetime


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("", response_model=list[ScheduledReportPublic])
async def list_scheduled_reports(
    study_version_id: UUID | None = None,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> list[ScheduledReportPublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        q = "SELECT * FROM scheduled_reports WHERE organization_id=:org"
        params: dict[str, Any] = {"org": str(auth.org_id)}
        if study_version_id:
            q += " AND study_version_id=:sv"
            params["sv"] = str(study_version_id)
        q += " ORDER BY created_at DESC"
        rows = await db.execute(text(q), params)
        return [_row_to_public(r) for r in rows.mappings().all()]


@router.post("", response_model=ScheduledReportPublic, status_code=201)
async def create_scheduled_report(
    payload: ScheduledReportCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> ScheduledReportPublic:
    sr_id = uuid4()
    now = datetime.now(timezone.utc)
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        await db.execute(
            text(
                "INSERT INTO scheduled_reports "
                "(id, organization_id, study_version_id, name, format, frequency, "
                "recipients, next_run_at, is_active, created_by, created_at) "
                "VALUES (:id, :org, :sv, :name, :fmt, :freq, :recip, :next, true, :by, :now)"
            ),
            {
                "id": str(sr_id),
                "org": str(auth.org_id),
                "sv": str(payload.study_version_id),
                "name": payload.name,
                "fmt": payload.format,
                "freq": payload.frequency,
                "recip": list(payload.recipients),
                "next": payload.first_run_at,
                "by": str(auth.user_id),
                "now": now,
            },
        )
        row = await db.execute(
            text("SELECT * FROM scheduled_reports WHERE id=:id"), {"id": str(sr_id)}
        )
        return _row_to_public(row.mappings().first())


@router.patch("/{sr_id}", response_model=ScheduledReportPublic)
async def update_scheduled_report(
    sr_id: UUID,
    payload: ScheduledReportPatch,
    auth: AuthContext = Depends(require_role("researcher")),
) -> ScheduledReportPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        row = await db.execute(
            text("SELECT * FROM scheduled_reports WHERE id=:id AND organization_id=:org"),
            {"id": str(sr_id), "org": str(auth.org_id)},
        )
        if not row.mappings().first():
            raise NotFound("ScheduledReport", str(sr_id))

        sets, params = [], {"id": str(sr_id)}
        for field, col in [("name", "name"), ("format", "format"), ("frequency", "frequency"),
                            ("recipients", "recipients"), ("next_run_at", "next_run_at"),
                            ("is_active", "is_active")]:
            val = getattr(payload, field)
            if val is not None:
                sets.append(f"{col}=:{field}")
                params[field] = list(val) if field == "recipients" else val
        if sets:
            await db.execute(
                text(f"UPDATE scheduled_reports SET {', '.join(sets)} WHERE id=:id"),
                params,
            )
        row2 = await db.execute(
            text("SELECT * FROM scheduled_reports WHERE id=:id"), {"id": str(sr_id)}
        )
        return _row_to_public(row2.mappings().first())


@router.delete("/{sr_id}", status_code=204)
async def delete_scheduled_report(
    sr_id: UUID,
    auth: AuthContext = Depends(require_role("researcher")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        result = await db.execute(
            text("DELETE FROM scheduled_reports WHERE id=:id AND organization_id=:org"),
            {"id": str(sr_id), "org": str(auth.org_id)},
        )
        if result.rowcount == 0:
            raise NotFound("ScheduledReport", str(sr_id))


# ── Helper ────────────────────────────────────────────────────────────────────

def _row_to_public(row: Any) -> ScheduledReportPublic:
    return ScheduledReportPublic(
        id=row["id"],
        study_version_id=row["study_version_id"],
        name=row["name"],
        format=row["format"],
        frequency=row["frequency"],
        recipients=list(row["recipients"] or []),
        next_run_at=row["next_run_at"],
        last_run_at=row.get("last_run_at"),
        is_active=row["is_active"],
        created_at=row["created_at"],
    )
