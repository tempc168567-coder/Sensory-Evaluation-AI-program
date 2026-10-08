"""In-booth scheduler — CRUD + auto-assign for schedule_slots."""
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from api.core.db import system_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound, Validation

router = APIRouter(prefix="/deployments", tags=["Schedule"])

_SLOT_STATUSES = {"open", "assigned", "completed", "no_show"}


# ── Schemas ───────────────────────────────────────────────────────────────────

class SlotPublic(BaseModel):
    id: str
    deployment_id: str
    panelist_id: str | None
    panelist_name: str | None
    panelist_external_id: str | None
    booth_label: str
    slot_time: datetime
    status: str
    created_at: datetime


class SlotsBulkCreate(BaseModel):
    booths: list[str]
    slot_times: list[datetime]


class SlotUpdate(BaseModel):
    panelist_id: str | None = None
    status: str | None = None


class AutoAssignRequest(BaseModel):
    panelist_ids: list[str] | None = None  # None → use all org panelists


class AutoAssignResult(BaseModel):
    assigned: int
    skipped: int
    slots: list[SlotPublic]


class SlotGenerateRequest(BaseModel):
    start_date: str  # "YYYY-MM-DD"
    end_date: str    # "YYYY-MM-DD"
    days_of_week: list[int] = [0, 1, 2, 3, 4]  # 0=Mon … 6=Sun; default Mon-Fri
    times: list[str]  # ["09:00", "10:30"]
    booths: list[str]
    timezone: str = "UTC"


class SlotGenerateResult(BaseModel):
    generated: int
    skipped: int
    slots: list[SlotPublic]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _row_to_slot(r) -> SlotPublic:
    return SlotPublic(
        id=str(r["id"]),
        deployment_id=str(r["deployment_id"]),
        panelist_id=str(r["panelist_id"]) if r["panelist_id"] else None,
        panelist_name=r["panelist_name"],
        panelist_external_id=r["panelist_external_id"],
        booth_label=r["booth_label"],
        slot_time=r["slot_time"],
        status=r["status"],
        created_at=r["created_at"],
    )


_SLOT_SELECT = (
    "SELECT ss.id, ss.deployment_id, ss.panelist_id, ss.booth_label, "
    "ss.slot_time, ss.status, ss.created_at, "
    "pa.display_name AS panelist_name, pa.external_id AS panelist_external_id "
    "FROM schedule_slots ss "
    "LEFT JOIN panelists pa ON pa.id = ss.panelist_id "
)


async def _verify_deployment(db, deployment_id: UUID, org_id: UUID) -> None:
    chk = await db.execute(
        text(
            "SELECT d.id FROM deployments d "
            "JOIN study_versions sv ON sv.id = d.study_version_id "
            "JOIN studies s ON s.id = sv.study_id "
            "WHERE d.id = :dep AND s.organization_id = :org"
        ),
        {"dep": str(deployment_id), "org": str(org_id)},
    )
    if not chk.mappings().first():
        raise NotFound("Deployment", str(deployment_id))


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/{deployment_id}/schedule", response_model=list[SlotPublic])
async def list_slots(
    deployment_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> list[SlotPublic]:
    async with system_session() as db:
        await _verify_deployment(db, deployment_id, auth.org_id)
        rows = await db.execute(
            text(
                _SLOT_SELECT
                + "WHERE ss.deployment_id = :dep "
                "ORDER BY ss.slot_time, ss.booth_label"
            ),
            {"dep": str(deployment_id)},
        )
        return [_row_to_slot(r) for r in rows.mappings()]


@router.post("/{deployment_id}/schedule", response_model=list[SlotPublic], status_code=201)
async def bulk_create_slots(
    deployment_id: UUID,
    payload: SlotsBulkCreate,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> list[SlotPublic]:
    if not payload.booths or not payload.slot_times:
        raise Validation(errors=[{
            "path": "booths",
            "code": "required",
            "message": "booths and slot_times must not be empty",
        }])

    now = datetime.now(UTC)
    async with system_session() as db:
        await _verify_deployment(db, deployment_id, auth.org_id)
        for slot_time in payload.slot_times:
            for booth in payload.booths:
                await db.execute(
                    text(
                        "INSERT INTO schedule_slots "
                        "(id, deployment_id, booth_label, slot_time, status, created_at) "
                        "VALUES (:id, :dep, :booth, :time, 'open', :now) "
                        "ON CONFLICT (deployment_id, booth_label, slot_time) DO NOTHING"
                    ),
                    {
                        "id": str(uuid4()),
                        "dep": str(deployment_id),
                        "booth": booth.strip(),
                        "time": slot_time,
                        "now": now,
                    },
                )
        rows = await db.execute(
            text(
                _SLOT_SELECT
                + "WHERE ss.deployment_id = :dep "
                "ORDER BY ss.slot_time, ss.booth_label"
            ),
            {"dep": str(deployment_id)},
        )
        return [_row_to_slot(r) for r in rows.mappings()]


@router.patch("/{deployment_id}/schedule/{slot_id}", response_model=SlotPublic)
async def update_slot(
    deployment_id: UUID,
    slot_id: UUID,
    payload: SlotUpdate,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> SlotPublic:
    async with system_session() as db:
        await _verify_deployment(db, deployment_id, auth.org_id)

        sets: list[str] = []
        params: dict = {"id": str(slot_id), "dep": str(deployment_id)}
        new_status: str | None = None

        if "panelist_id" in payload.model_fields_set:
            sets.append("panelist_id = :pid")
            params["pid"] = payload.panelist_id or None
            new_status = "assigned" if payload.panelist_id else "open"

        if "status" in payload.model_fields_set and payload.status:
            new_status = payload.status

        if new_status is not None:
            sets.append("status = :status")
            params["status"] = new_status

        if sets:
            try:
                await db.execute(
                    text(
                        f"UPDATE schedule_slots SET {', '.join(sets)} "
                        "WHERE id = :id AND deployment_id = :dep"
                    ),
                    params,
                )
            except IntegrityError as e:
                raise Validation(errors=[{
                    "path": "panelist_id",
                    "code": "conflict",
                    "message": "This panelist is already assigned to another slot at the same time.",
                }]) from e

        row = await db.execute(
            text(_SLOT_SELECT + "WHERE ss.id = :id"),
            {"id": str(slot_id)},
        )
        r = row.mappings().first()
        if not r:
            raise NotFound("Slot", str(slot_id))
        return _row_to_slot(r)


@router.delete("/{deployment_id}/schedule/{slot_id}", status_code=204)
async def delete_slot(
    deployment_id: UUID,
    slot_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> None:
    async with system_session() as db:
        await _verify_deployment(db, deployment_id, auth.org_id)
        result = await db.execute(
            text(
                "DELETE FROM schedule_slots "
                "WHERE id = :id AND deployment_id = :dep"
            ),
            {"id": str(slot_id), "dep": str(deployment_id)},
        )
        if result.rowcount == 0:
            raise NotFound("Slot", str(slot_id))


@router.post("/{deployment_id}/schedule/auto-assign", response_model=AutoAssignResult)
async def auto_assign_panelists(
    deployment_id: UUID,
    payload: AutoAssignRequest,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> AutoAssignResult:
    """Round-robin assign panelists to open slots, skipping time conflicts."""
    async with system_session() as db:
        await _verify_deployment(db, deployment_id, auth.org_id)

        # Fetch open slots ordered by time then booth for deterministic assignment
        open_rows = await db.execute(
            text(
                "SELECT id, slot_time, booth_label FROM schedule_slots "
                "WHERE deployment_id = :dep AND status = 'open' AND panelist_id IS NULL "
                "ORDER BY slot_time, booth_label"
            ),
            {"dep": str(deployment_id)},
        )
        open_slots = list(open_rows.mappings())

        if not open_slots:
            rows = await db.execute(
                text(_SLOT_SELECT + "WHERE ss.deployment_id = :dep ORDER BY ss.slot_time, ss.booth_label"),
                {"dep": str(deployment_id)},
            )
            return AutoAssignResult(assigned=0, skipped=0, slots=[_row_to_slot(r) for r in rows.mappings()])

        # Resolve panelists
        if payload.panelist_ids:
            pan_rows = await db.execute(
                text(
                    "SELECT id FROM panelists "
                    "WHERE id = ANY(CAST(:ids AS uuid[])) AND organization_id = :org AND deleted_at IS NULL"
                ),
                {"ids": payload.panelist_ids, "org": str(auth.org_id)},
            )
        else:
            pan_rows = await db.execute(
                text("SELECT id FROM panelists WHERE organization_id = :org AND deleted_at IS NULL ORDER BY created_at"),
                {"org": str(auth.org_id)},
            )
        panelists = [str(r["id"]) for r in pan_rows.mappings()]

        if not panelists:
            raise Validation(errors=[{
                "path": "panelist_ids",
                "code": "empty",
                "message": "No panelists found in this organisation.",
            }])

        # Build busy map: panelist_id → set of slot_times already committed (scoped to org)
        existing = await db.execute(
            text(
                "SELECT ss.panelist_id, ss.slot_time FROM schedule_slots ss "
                "JOIN deployments d ON d.id = ss.deployment_id "
                "JOIN study_versions sv ON sv.id = d.study_version_id "
                "JOIN studies s ON s.id = sv.study_id "
                "WHERE ss.panelist_id IS NOT NULL AND s.organization_id = :org"
            ),
            {"org": str(auth.org_id)},
        )
        busy: dict[str, set] = {}
        for r in existing.mappings():
            pid = str(r["panelist_id"])
            busy.setdefault(pid, set()).add(r["slot_time"])

        # Round-robin assignment
        idx = 0
        n_assigned = 0
        n_skipped = 0
        for slot in open_slots:
            slot_time = slot["slot_time"]
            assigned = False
            for _ in range(len(panelists)):
                p = panelists[idx % len(panelists)]
                idx += 1
                if slot_time not in busy.get(p, set()):
                    await db.execute(
                        text(
                            "UPDATE schedule_slots SET panelist_id = :pid, status = 'assigned' "
                            "WHERE id = :id"
                        ),
                        {"pid": p, "id": str(slot["id"])},
                    )
                    busy.setdefault(p, set()).add(slot_time)
                    n_assigned += 1
                    assigned = True
                    break
            if not assigned:
                n_skipped += 1

        rows = await db.execute(
            text(_SLOT_SELECT + "WHERE ss.deployment_id = :dep ORDER BY ss.slot_time, ss.booth_label"),
            {"dep": str(deployment_id)},
        )
        return AutoAssignResult(
            assigned=n_assigned,
            skipped=n_skipped,
            slots=[_row_to_slot(r) for r in rows.mappings()],
        )


@router.post("/{deployment_id}/schedule/generate", response_model=SlotGenerateResult, status_code=201)
async def generate_slots(
    deployment_id: UUID,
    payload: SlotGenerateRequest,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> SlotGenerateResult:
    """Generate slots from a date range × time list × booth list.

    days_of_week: 0 = Monday, 6 = Sunday (ISO weekday - 1).
    """
    from datetime import date, timedelta
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    if not payload.times or not payload.booths:
        raise Validation(errors=[{"path": "times", "code": "required", "message": "times and booths must not be empty"}])

    try:
        tz = ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, KeyError) as e:
        raise Validation(errors=[{"path": "timezone", "code": "invalid", "message": f"Unknown timezone: {payload.timezone}"}]) from e

    try:
        start = date.fromisoformat(payload.start_date)
        end = date.fromisoformat(payload.end_date)
    except ValueError as e:
        raise Validation(errors=[{"path": "start_date", "code": "invalid", "message": "Dates must be YYYY-MM-DD"}]) from e

    if end < start:
        raise Validation(errors=[{"path": "end_date", "code": "invalid", "message": "end_date must be >= start_date"}])
    if (end - start).days > 366:
        raise Validation(errors=[{"path": "end_date", "code": "too_long", "message": "Date range must not exceed 366 days"}])

    # Build all (datetime, booth) combinations
    from datetime import datetime as dt
    slot_datetimes: list[dt] = []
    cursor = start
    while cursor <= end:
        if cursor.weekday() in payload.days_of_week:
            for t_str in payload.times:
                try:
                    h, m = (int(x) for x in t_str.split(":"))
                except (ValueError, AttributeError) as e:
                    raise Validation(errors=[{"path": "times", "code": "invalid", "message": f"Invalid time format: {t_str}"}]) from e
                local_dt = dt(cursor.year, cursor.month, cursor.day, h, m, tzinfo=tz)
                slot_datetimes.append(local_dt)
        cursor += timedelta(days=1)

    now = datetime.now(UTC)
    n_generated = 0
    n_skipped = 0

    async with system_session() as db:
        await _verify_deployment(db, deployment_id, auth.org_id)
        for slot_dt in slot_datetimes:
            for booth in payload.booths:
                result = await db.execute(
                    text(
                        "INSERT INTO schedule_slots "
                        "(id, deployment_id, booth_label, slot_time, status, created_at) "
                        "VALUES (:id, :dep, :booth, :time, 'open', :now) "
                        "ON CONFLICT (deployment_id, booth_label, slot_time) DO NOTHING"
                    ),
                    {
                        "id": str(uuid4()),
                        "dep": str(deployment_id),
                        "booth": booth.strip(),
                        "time": slot_dt,
                        "now": now,
                    },
                )
                if result.rowcount:
                    n_generated += 1
                else:
                    n_skipped += 1

        rows = await db.execute(
            text(_SLOT_SELECT + "WHERE ss.deployment_id = :dep ORDER BY ss.slot_time, ss.booth_label"),
            {"dep": str(deployment_id)},
        )
        return SlotGenerateResult(
            generated=n_generated,
            skipped=n_skipped,
            slots=[_row_to_slot(r) for r in rows.mappings()],
        )


@router.delete("/{deployment_id}/schedule", status_code=204)
async def clear_assignments(
    deployment_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> None:
    """Reset all assigned slots back to open (keeps slot structure, clears panelists)."""
    async with system_session() as db:
        await _verify_deployment(db, deployment_id, auth.org_id)
        await db.execute(
            text(
                "UPDATE schedule_slots SET panelist_id = NULL, status = 'open' "
                "WHERE deployment_id = :dep AND status = 'assigned'"
            ),
            {"dep": str(deployment_id)},
        )
