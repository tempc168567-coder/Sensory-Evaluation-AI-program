"""Panelists API — bulk import and management."""
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import text

from api.core.config import get_settings
from api.core.db import system_session, tenant_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound
from api.shared.audit import audit_event

from .jobs import IMPORT_DIR
from .models import PanelistImportJob
from .schemas import (
    AnonymizeResponse,
    BulkTagRequest,
    BulkTagResult,
    ImportJobPublic,
    PanelistPublic,
    PanelistUpdate,
)

router = APIRouter(prefix="/panelists", tags=["Panelists"])

_MAX_IMPORT_BYTES = 10 * 1024 * 1024  # 10 MB


@router.post("/import", response_model=ImportJobPublic, status_code=202)
async def import_panelists(
    file: UploadFile = File(..., description="CSV with columns: external_id, display_name, email, phone, …"),
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> ImportJobPublic:
    """Accept a CSV upload and enqueue a background import job."""
    IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    job_id = uuid4()
    file_path = IMPORT_DIR / f"{job_id}.csv"

    contents = await file.read()
    if len(contents) > _MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="Upload exceeds 10 MB limit.")
    file_path.write_bytes(contents)

    job = PanelistImportJob(
        id=job_id,
        organization_id=auth.org_id,
        status="queued",
        file_path=str(file_path),
        total_rows=0,
        imported_rows=0,
        failed_rows=0,
        errors=[],
        created_by=auth.user_id,
        created_at=datetime.now(UTC),
    )

    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        db.add(job)

    import redis as sync_redis
    from rq import Queue

    from .jobs import run_import

    r = sync_redis.from_url(get_settings().redis_url)
    q = Queue("panelists", connection=r)
    q.enqueue(run_import, str(job_id), job_timeout=300)
    r.close()

    return ImportJobPublic.model_validate(job, from_attributes=True)


@router.get("/import/{job_id}", response_model=ImportJobPublic)
async def get_import_job(
    job_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> ImportJobPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        job = await db.get(PanelistImportJob, job_id)
        if not job or job.organization_id != auth.org_id:
            raise NotFound("ImportJob", str(job_id))
        return ImportJobPublic.model_validate(job, from_attributes=True)


@router.get("/import", response_model=list[ImportJobPublic])
async def list_import_jobs(
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> list[ImportJobPublic]:
    from sqlalchemy import select
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        result = await db.execute(
            select(PanelistImportJob)
            .where(PanelistImportJob.organization_id == auth.org_id)
            .order_by(PanelistImportJob.created_at.desc())
            .limit(20)
        )
        jobs = result.scalars().all()
        return [ImportJobPublic.model_validate(j, from_attributes=True) for j in jobs]


# ── Panelists CRUD ────────────────────────────────────────────────────────────

_PANELIST_SELECT = (
    "SELECT id, external_id, display_name, "
    "contact->>'email' AS email, contact->>'phone' AS phone, "
    "is_active, tags, portal_token, created_at, anonymized_at "
    "FROM panelists"
)


def _row_to_panelist(r) -> PanelistPublic:
    return PanelistPublic(
        id=r["id"],
        external_id=r["external_id"],
        display_name=r["display_name"],
        email=r["email"],
        phone=r["phone"],
        is_active=r["is_active"],
        tags=list(r["tags"]) if r["tags"] else [],
        portal_token=r.get("portal_token"),
        created_at=r["created_at"],
        anonymized_at=r.get("anonymized_at"),
    )


@router.get("/tags", response_model=list[str])
async def list_panelist_tags(
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> list[str]:
    """Return all distinct tags used by panelists in this organisation."""
    async with system_session() as db:
        rows = await db.execute(
            text(
                "SELECT DISTINCT unnest(tags) AS tag FROM panelists "
                "WHERE organization_id = :org AND deleted_at IS NULL AND tags != '{}' "
                "ORDER BY tag"
            ),
            {"org": str(auth.org_id)},
        )
        return [r["tag"] for r in rows.mappings()]


@router.post("/bulk/tag", response_model=BulkTagResult)
async def bulk_tag_panelists(
    payload: BulkTagRequest,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> BulkTagResult:
    """Add and/or remove tags on multiple panelists in one request."""
    if not payload.panelist_ids:
        return BulkTagResult(updated=0, tags_added=[], tags_removed=[])

    ids = [str(i) for i in payload.panelist_ids]
    async with system_session() as db:
        result = await db.execute(
            text(
                "UPDATE panelists SET tags = COALESCE(("
                "  SELECT array_agg(DISTINCT t) FROM ("
                "    SELECT unnest(array_cat(tags, :add_tags)) AS t"
                "  ) sub WHERE t != ALL(:remove_tags)"
                "), ARRAY[]::text[]) "
                "WHERE id = ANY(CAST(:ids AS uuid[])) AND organization_id = :org AND deleted_at IS NULL "
                "RETURNING id"
            ),
            {
                "add_tags": payload.add_tags or [],
                "remove_tags": payload.remove_tags or [],
                "ids": ids,
                "org": str(auth.org_id),
            },
        )
        updated = result.rowcount
    return BulkTagResult(
        updated=updated,
        tags_added=payload.add_tags,
        tags_removed=payload.remove_tags,
    )


@router.get("", response_model=list[PanelistPublic])
async def list_panelists(
    q: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    active_only: bool = Query(default=False),
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> list[PanelistPublic]:
    async with system_session() as db:
        where = ["organization_id = :org", "deleted_at IS NULL"]
        params: dict = {"org": str(auth.org_id), "limit": limit, "offset": offset}
        if active_only:
            where.append("is_active = TRUE")
        if q:
            where.append("(external_id ILIKE :q OR display_name ILIKE :q OR contact->>'email' ILIKE :q)")
            params["q"] = f"%{q}%"
        if tag:
            where.append(":tag = ANY(tags)")
            params["tag"] = tag
        rows = await db.execute(
            text(
                f"{_PANELIST_SELECT} WHERE {' AND '.join(where)} "
                "ORDER BY created_at DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        )
        return [_row_to_panelist(r) for r in rows.mappings()]


@router.get("/{panelist_id}", response_model=PanelistPublic)
async def get_panelist(
    panelist_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> PanelistPublic:
    async with system_session() as db:
        row = await db.execute(
            text(f"{_PANELIST_SELECT} WHERE id = :id AND organization_id = :org AND deleted_at IS NULL"),
            {"id": str(panelist_id), "org": str(auth.org_id)},
        )
        r = row.mappings().first()
        if not r:
            raise NotFound("Panelist", str(panelist_id))
        return _row_to_panelist(r)


@router.patch("/{panelist_id}", response_model=PanelistPublic)
async def update_panelist(
    panelist_id: UUID,
    payload: PanelistUpdate,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> PanelistPublic:
    contact_patch: dict = {}
    if payload.email is not None:
        contact_patch["email"] = payload.email
    if payload.phone is not None:
        contact_patch["phone"] = payload.phone

    async with system_session() as db:
        sets = ["updated_at = NOW()"]
        params: dict = {"id": str(panelist_id), "org": str(auth.org_id)}
        if payload.display_name is not None:
            sets.append("display_name = :dn")
            params["dn"] = payload.display_name
        if payload.is_active is not None:
            sets.append("is_active = :active")
            params["active"] = payload.is_active
        if contact_patch:
            sets.append("contact = contact || CAST(:contact AS JSONB)")
            params["contact"] = json.dumps(contact_patch)
        if payload.demographics is not None:
            sets.append("demographics = demographics || CAST(:demo AS JSONB)")
            params["demo"] = json.dumps(payload.demographics)

        row = await db.execute(
            text(
                f"UPDATE panelists SET {', '.join(sets)} "
                "WHERE id = :id AND organization_id = :org AND deleted_at IS NULL "
                "RETURNING id, external_id, display_name, "
                "contact->>'email' AS email, contact->>'phone' AS phone, "
                "is_active, tags, portal_token, created_at, anonymized_at"
            ),
            params,
        )
        r = row.mappings().first()
        if not r:
            raise NotFound("Panelist", str(panelist_id))
        return _row_to_panelist(r)


@router.delete("/{panelist_id}", status_code=204)
async def delete_panelist(
    panelist_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> None:
    async with system_session() as db:
        result = await db.execute(
            text(
                "UPDATE panelists SET deleted_at = NOW() "
                "WHERE id = :id AND organization_id = :org AND deleted_at IS NULL"
            ),
            {"id": str(panelist_id), "org": str(auth.org_id)},
        )
        if result.rowcount == 0:
            raise NotFound("Panelist", str(panelist_id))


@router.post("/{panelist_id}/anonymize", response_model=AnonymizeResponse)
async def anonymize_panelist(
    panelist_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> AnonymizeResponse:
    """GDPR right-to-erasure: scrub all PII from a panelist record while
    preserving response linkage (panelist_id FK in sessions/responses stays).

    Idempotent — returns 200 if the panelist was already anonymized.
    """
    async with system_session() as db:
        # ── Fetch current state ───────────────────────────────────────────
        row = await db.execute(
            text(
                "SELECT id, organization_id, display_name, external_id, "
                "contact, anonymized_at "
                "FROM panelists "
                "WHERE id = :id AND organization_id = :org"
            ),
            {"id": str(panelist_id), "org": str(auth.org_id)},
        )
        panelist = row.mappings().first()
        if not panelist:
            raise NotFound("Panelist", str(panelist_id))

        # ── Idempotency guard ─────────────────────────────────────────────
        if panelist["anonymized_at"] is not None:
            return AnonymizeResponse(
                panelist_id=panelist_id,
                anonymized_at=panelist["anonymized_at"],
                notifications_deleted=0,
                invitations_deleted=0,
                slots_cancelled=0,
            )

        now = datetime.now(UTC)

        # ── 1. Scrub panelist PII ─────────────────────────────────────────
        # Preserve organization_id (needed for RLS) and id (FK linkage).
        # Reset portal_token so any existing self-service link is invalidated.
        await db.execute(
            text(
                "UPDATE panelists SET "
                "  display_name   = NULL, "
                "  external_id    = NULL, "
                "  user_id        = NULL, "
                "  contact        = '{}'::jsonb, "
                "  demographics   = '{}'::jsonb, "
                "  preferences    = '{}'::jsonb, "
                "  consent        = jsonb_build_object('anonymized_at', :now_iso), "
                "  is_active      = FALSE, "
                "  deleted_at     = :now, "
                "  anonymized_at  = :now, "
                "  portal_token   = gen_random_uuid(), "
                "  updated_at     = :now "
                "WHERE id = :id AND organization_id = :org"
            ),
            {
                "id": str(panelist_id),
                "org": str(auth.org_id),
                "now": now,
                "now_iso": now.isoformat(),
            },
        )

        # ── 2. Delete in-app notifications (body may contain PII) ─────────
        notif_result = await db.execute(
            text("DELETE FROM notifications WHERE panelist_id = :id"),
            {"id": str(panelist_id)},
        )
        notifications_deleted = notif_result.rowcount

        # ── 3. Delete pending email invitations (contain email address) ───
        inv_result = await db.execute(
            text(
                "DELETE FROM invitations WHERE panelist_id = :id "
                "AND status NOT IN ('sent', 'delivered')"
            ),
            {"id": str(panelist_id)},
        )
        invitations_deleted = inv_result.rowcount

        # ── 4. Cancel upcoming schedule slots (past/attended slots stay) ──
        slot_result = await db.execute(
            text(
                "UPDATE schedule_slots SET status = 'cancelled' "
                "WHERE panelist_id = :id "
                "AND status IN ('open', 'invited', 'confirmed')"
            ),
            {"id": str(panelist_id)},
        )
        slots_cancelled = slot_result.rowcount

        # ── 5. Audit ──────────────────────────────────────────────────────
        await audit_event(
            db,
            action="panelist.anonymized",
            entity_type="panelists",
            entity_id=panelist_id,
            actor_id=auth.user_id,
            before={
                "display_name": panelist["display_name"],
                "external_id": panelist["external_id"],
                "has_contact": bool(panelist["contact"]),
            },
            after={
                "anonymized_at": now.isoformat(),
                "notifications_deleted": notifications_deleted,
                "invitations_deleted": invitations_deleted,
                "slots_cancelled": slots_cancelled,
            },
        )

    return AnonymizeResponse(
        panelist_id=panelist_id,
        anonymized_at=now,
        notifications_deleted=notifications_deleted,
        invitations_deleted=invitations_deleted,
        slots_cancelled=slots_cancelled,
    )
