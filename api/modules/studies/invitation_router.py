"""Email invitations for online/hybrid deployments."""
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from api.core.config import get_settings
from api.core.db import system_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound, Validation

router = APIRouter(prefix="/deployments", tags=["Invitations"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class InvitationPublic(BaseModel):
    id: str
    deployment_id: str
    panelist_id: str
    panelist_name: str | None = None
    email: str
    status: str
    error_detail: str | None = None
    sent_at: str | None = None
    created_at: str


class InviteRequest(BaseModel):
    panelist_ids: list[str]


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _get_deployment(dep_id: str, org_id: UUID, db) -> dict:
    row = await db.execute(
        text("""
            SELECT d.id, d.name, d.mode, d.status, d.access_token
            FROM deployments d
            JOIN study_versions sv ON sv.id = d.study_version_id
            JOIN studies s ON s.id = sv.study_id
            WHERE d.id = :dep_id AND s.organization_id = :org
        """),
        {"dep_id": dep_id, "org": str(org_id)},
    )
    dep = row.mappings().first()
    if not dep:
        raise NotFound("Deployment", dep_id)
    return dict(dep)


def _to_public(inv: dict) -> InvitationPublic:
    return InvitationPublic(
        id=str(inv["id"]),
        deployment_id=str(inv["deployment_id"]),
        panelist_id=str(inv["panelist_id"]),
        panelist_name=inv.get("panelist_name"),
        email=inv["email"],
        status=inv["status"],
        error_detail=inv.get("error_detail"),
        sent_at=inv["sent_at"].isoformat() if inv.get("sent_at") else None,
        created_at=inv["created_at"].isoformat() if inv.get("created_at") else "",
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/{dep_id}/invitations", response_model=list[InvitationPublic])
async def list_invitations(
    dep_id: str,
    auth: AuthContext = Depends(require_role("researcher", "viewer")),
) -> list[InvitationPublic]:
    async with system_session() as db:
        await _get_deployment(dep_id, auth.org_id, db)  # ownership check
        rows = await db.execute(
            text("""
                SELECT i.*, p.display_name AS panelist_name
                FROM invitations i
                LEFT JOIN panelists p ON p.id = i.panelist_id
                WHERE i.deployment_id = :dep_id
                ORDER BY i.created_at DESC
            """),
            {"dep_id": dep_id},
        )
        return [_to_public(dict(r)) for r in rows.mappings()]


@router.post("/{dep_id}/invitations", response_model=list[InvitationPublic], status_code=201)
async def invite_panelists(
    dep_id: str,
    payload: InviteRequest,
    auth: AuthContext = Depends(require_role("researcher")),
) -> list[InvitationPublic]:
    if not payload.panelist_ids:
        raise Validation(errors=[{
            "path": "panelist_ids", "code": "required",
            "message": "At least one panelist ID is required",
        }])

    settings = get_settings()
    created_ids: list[str] = []
    result_rows: list[dict] = []

    async with system_session() as db:
        dep = await _get_deployment(dep_id, auth.org_id, db)

        if dep["mode"] not in ("online", "hybrid"):
            raise Validation(errors=[{
                "path": "deployment", "code": "invalid",
                "message": "Email invitations are only supported for online and hybrid deployments",
            }])
        if dep["status"] != "open":
            raise Validation(errors=[{
                "path": "deployment", "code": "invalid",
                "message": "Deployment must be open before sending invitations",
            }])
        if not dep["access_token"]:
            raise Validation(errors=[{
                "path": "deployment", "code": "invalid",
                "message": "Deployment has no access token — open the deployment first",
            }])

        for pid in payload.panelist_ids:
            pan_row = await db.execute(
                text("""
                    SELECT id, contact->>'email' AS email, display_name, external_id
                    FROM panelists
                    WHERE id = :id AND organization_id = :org AND deleted_at IS NULL
                """),
                {"id": pid, "org": str(auth.org_id)},
            )
            pan = pan_row.mappings().first()
            if not pan or not pan["email"]:
                continue  # skip panelists without email

            now = datetime.now(timezone.utc)
            inv_id = str(uuid4())
            await db.execute(
                text("""
                    INSERT INTO invitations (id, deployment_id, panelist_id, email, status, created_at)
                    VALUES (:id, :dep_id, :pan_id, :email, 'queued', :now)
                    ON CONFLICT (deployment_id, panelist_id)
                    DO UPDATE SET status = 'queued', error_detail = NULL, sent_at = NULL
                """),
                {"id": inv_id, "dep_id": dep_id, "pan_id": pid, "email": pan["email"], "now": now},
            )
            # Fetch actual row (may be a pre-existing one with different id)
            final = await db.execute(
                text("SELECT * FROM invitations WHERE deployment_id=:d AND panelist_id=:p"),
                {"d": dep_id, "p": pid},
            )
            inv = final.mappings().first()
            if inv:
                created_ids.append(str(inv["id"]))
                result_rows.append({**dict(inv), "panelist_name": pan["display_name"] or pan["external_id"]})

    # Enqueue RQ job outside the DB session
    if created_ids:
        import redis as sync_redis
        from rq import Queue
        from .invitation_jobs import send_invitations

        r = sync_redis.from_url(settings.redis_url)
        q = Queue("invitations", connection=r)
        q.enqueue(send_invitations, created_ids, job_timeout=300)

    return [_to_public(r) for r in result_rows]
