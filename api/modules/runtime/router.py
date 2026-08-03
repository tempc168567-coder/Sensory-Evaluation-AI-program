"""Runtime API — panelist-facing endpoints."""
import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Request
from redis.asyncio import Redis

from api.core.config import get_settings
from api.core.db import panelist_session
from api.core.errors import Forbidden, NotFound

from .schemas import (
    AnonymousPanelistCreate,
    AnonymousPanelistResponse,
    DeploymentInfoResponse,
    ResponseResult,
    ResponseSubmit,
    SessionStartRequest,
    SessionStartResponse,
    SessionStatus,
    TimeseriesUploadRequest,
    TimeseriesUploadResult,
)
from .service import RuntimeService

_DEFAULT_CONSENT_TEXT = (
    "You are invited to participate in a sensory research study. "
    "Your responses will help us understand product preferences and improve our products. "
    "Participation is voluntary and your responses will be kept confidential. "
    "You may stop at any time without penalty."
)

router = APIRouter(prefix="/run", tags=["Run"])


def _get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, decode_responses=False)


@router.get("/deployment-info", response_model=DeploymentInfoResponse)
async def get_deployment_info(
    x_deployment_token: str | None = Header(default=None, alias="X-Deployment-Token"),
) -> DeploymentInfoResponse:
    """Return deployment metadata for the runner SPA (no auth required)."""
    if not x_deployment_token:
        raise Forbidden("Missing X-Deployment-Token header")

    from api.core.db import system_session
    from sqlalchemy import text

    async with system_session() as db:
        row = await db.execute(
            text(
                "SELECT d.name, d.mode, d.status, d.config, o.name AS org_name "
                "FROM deployments d "
                "JOIN study_versions sv ON sv.id = d.study_version_id "
                "JOIN studies st ON st.id = sv.study_id "
                "JOIN organizations o ON o.id = st.organization_id "
                "WHERE d.access_token = :t"
            ),
            {"t": x_deployment_token},
        )
        dep = row.mappings().first()

    if not dep:
        raise Forbidden("Invalid deployment token")
    if dep["status"] not in ("open", "scheduled"):
        raise HTTPException(status_code=410, detail="Deployment is not accepting participants")

    cfg = dep["config"] or {}
    return DeploymentInfoResponse(
        name=dep["name"],
        mode=dep["mode"],
        organization_name=dep["org_name"],
        consent_text=cfg.get("consent_text", _DEFAULT_CONSENT_TEXT),
        consent_version=cfg.get("consent_version", "v1.0"),
    )


@router.post("/panelists", response_model=AnonymousPanelistResponse, status_code=201)
async def create_anonymous_panelist(
    payload: AnonymousPanelistCreate,
    request: Request,
    x_deployment_token: str | None = Header(default=None, alias="X-Deployment-Token"),
) -> AnonymousPanelistResponse:
    """Create an anonymous panelist record on consent for online consumer studies."""
    if not x_deployment_token:
        raise Forbidden("Missing X-Deployment-Token header")

    from api.core.db import system_session
    from sqlalchemy import text

    async with system_session() as db:
        dep_row = await db.execute(
            text(
                "SELECT d.status, st.organization_id "
                "FROM deployments d "
                "JOIN study_versions sv ON sv.id = d.study_version_id "
                "JOIN studies st ON st.id = sv.study_id "
                "WHERE d.access_token = :t"
            ),
            {"t": x_deployment_token},
        )
        dep = dep_row.mappings().first()

        if not dep:
            raise Forbidden("Invalid deployment token")
        if dep["status"] != "open":
            raise HTTPException(status_code=410, detail="Deployment is not open")

        forwarded_for = request.headers.get("X-Forwarded-For")
        raw_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (
            request.client.host if request.client else None
        )
        ip_hash = hashlib.sha256(raw_ip.encode()).hexdigest()[:16] if raw_ip else None

        now = datetime.now(timezone.utc)
        panelist_id = uuid4()
        consent_blob = json.dumps({
            "version": payload.consent_version,
            "agreed_at": now.isoformat(),
            "ip_hash": ip_hash,
        })

        await db.execute(
            text(
                "INSERT INTO panelists "
                "(id, organization_id, user_id, consent, is_active, created_at, updated_at) "
                "VALUES (:id, :org_id, NULL, CAST(:consent AS JSONB), TRUE, :now, :now)"
            ),
            {
                "id": str(panelist_id),
                "org_id": str(dep["organization_id"]),
                "consent": consent_blob,
                "now": now,
            },
        )

    return AnonymousPanelistResponse(panelist_id=panelist_id)


@router.post("/sessions", response_model=SessionStartResponse, status_code=201)
async def start_session(
    payload: SessionStartRequest,
    request: Request,
    x_deployment_token: str | None = Header(default=None, alias="X-Deployment-Token"),
) -> SessionStartResponse:
    if not x_deployment_token:
        raise Forbidden("Missing X-Deployment-Token header")

    redis = _get_redis()
    ua = request.headers.get("User-Agent")
    forwarded_for = request.headers.get("X-Forwarded-For")
    ip = forwarded_for.split(",")[0].strip() if forwarded_for else (request.client.host if request.client else None)

    # We need org_id from the deployment — use system session to look it up first
    from api.core.db import system_session
    from sqlalchemy import text

    async with system_session() as session:
        # Find org_id via deployment token
        row = await session.execute(
            text(
                "SELECT d.id, sv.study_id, org.organization_id "
                "FROM deployments d "
                "JOIN study_versions sv ON sv.id = d.study_version_id "
                "JOIN studies org ON org.id = sv.study_id "
                "WHERE d.access_token = :t"
            ),
            {"t": x_deployment_token},
        )
        dep_info = row.mappings().first()

    if not dep_info:
        raise Forbidden("Invalid deployment token")

    org_id = dep_info["organization_id"]

    if payload.panelist_id is not None:
        # Anonymous panelists already know their generated UUID.
        panelist_id = payload.panelist_id
    else:
        # Named panelists identify themselves by their known external_id (e.g.
        # employee number), not the internal UUID — resolve it before opening
        # the panelist-scoped RLS session, which needs a real panelist_id up front.
        async with system_session() as session:
            pan_row = await session.execute(
                text(
                    "SELECT id FROM panelists "
                    "WHERE external_id = :ext AND organization_id = :org AND deleted_at IS NULL"
                ),
                {"ext": payload.external_id.strip(), "org": str(org_id)},
            )
            panelist = pan_row.mappings().first()

        if not panelist:
            raise NotFound("Panelist", payload.external_id)

        panelist_id = panelist["id"]

    async with panelist_session(
        session_id=panelist_id,  # placeholder — real session_id assigned in service
        panelist_id=panelist_id,
        deployment_id=dep_info["id"],
        org_id=org_id,
    ) as db:
        svc = RuntimeService(db, redis)
        result = await svc.start_session(x_deployment_token, panelist_id, payload, ua, ip)

    await redis.aclose()
    return SessionStartResponse(**result)


@router.post("/sessions/{session_id}/responses", response_model=ResponseResult, status_code=201)
async def submit_response(
    session_id: UUID,
    payload: ResponseSubmit,
    x_session_token: str | None = Header(default=None, alias="X-Session-Token"),
) -> ResponseResult:
    if not x_session_token:
        raise Forbidden("Missing X-Session-Token header")

    redis = _get_redis()
    from api.core.db import system_session

    async with system_session() as db:
        svc = RuntimeService(db, redis)
        ctx = await svc.validate_token(x_session_token)
        ctx["_token"] = x_session_token
        result = await svc.submit_response(session_id, payload, ctx)

    await redis.aclose()
    return ResponseResult(
        response_id=result["response_id"],
        accepted=True,
        session_status=result["session_status"],
    )


@router.post("/sessions/{session_id}/complete", status_code=200)
async def complete_session(
    session_id: UUID,
    x_session_token: str | None = Header(default=None, alias="X-Session-Token"),
) -> dict:
    if not x_session_token:
        raise Forbidden("Missing X-Session-Token header")

    redis = _get_redis()
    from api.core.db import system_session

    async with system_session() as db:
        svc = RuntimeService(db, redis)
        ctx = await svc.validate_token(x_session_token)
        ctx["_token"] = x_session_token
        await svc.complete_session(session_id, ctx)

    await redis.aclose()

    # Fire-and-forget: recompute panel performance metrics for this deployment
    try:
        import redis as sync_redis
        from rq import Queue
        from api.modules.analytics.panel_metrics_jobs import run_panel_metrics

        r = sync_redis.from_url(get_settings().redis_url)
        Queue("analysis", connection=r).enqueue(
            run_panel_metrics, ctx["deployment_id"], job_timeout=120
        )
    except Exception:
        pass  # metric recompute is best-effort; never fail the session complete

    return {"status": "completed"}


@router.get("/booth-session")
async def get_booth_session(
    booth: str,
    x_deployment_token: str | None = Header(default=None, alias="X-Deployment-Token"),
) -> dict:
    """Return the active schedule slot for a booth label.

    Used by the runner SPA in booth mode to identify the assigned panelist
    without manual ID entry. Matches the 'assigned' slot within ±2 hours of now.
    """
    if not x_deployment_token:
        raise Forbidden("Missing X-Deployment-Token header")

    from api.core.db import system_session
    from sqlalchemy import text

    async with system_session() as db:
        dep_row = await db.execute(
            text("SELECT id FROM deployments WHERE access_token = :t AND status = 'open'"),
            {"t": x_deployment_token},
        )
        dep = dep_row.mappings().first()
        if not dep:
            raise Forbidden("Invalid or closed deployment")

        row = await db.execute(
            text(
                "SELECT ss.id, ss.panelist_id, ss.booth_label, ss.slot_time, ss.status, "
                "pa.display_name, pa.external_id "
                "FROM schedule_slots ss "
                "LEFT JOIN panelists pa ON pa.id = ss.panelist_id "
                "WHERE ss.deployment_id = :dep "
                "AND ss.booth_label = :booth "
                "AND ss.status = 'assigned' "
                "AND ss.slot_time BETWEEN NOW() - INTERVAL '2 hours' AND NOW() + INTERVAL '2 hours' "
                "ORDER BY ABS(EXTRACT(EPOCH FROM (ss.slot_time - NOW()))) "
                "LIMIT 1"
            ),
            {"dep": str(dep["id"]), "booth": booth},
        )
        slot = row.mappings().first()

    if not slot:
        raise HTTPException(status_code=404, detail="No active scheduled session for this booth")

    return {
        "slot_id": str(slot["id"]),
        "panelist_id": str(slot["panelist_id"]),
        "panelist_name": slot["display_name"],
        "external_id": slot["external_id"],
        "booth_label": slot["booth_label"],
        "slot_time": slot["slot_time"].isoformat() if slot["slot_time"] else None,
    }


@router.post("/sessions/{session_id}/timeseries", response_model=TimeseriesUploadResult, status_code=201)
async def upload_timeseries(
    session_id: UUID,
    payload: TimeseriesUploadRequest,
    x_session_token: str | None = Header(default=None, alias="X-Session-Token"),
) -> TimeseriesUploadResult:
    """Bulk-insert TDS or TI timeseries points linked to a new response record."""
    if not x_session_token:
        raise Forbidden("Missing X-Session-Token header")

    redis = _get_redis()
    from api.core.db import system_session
    from sqlalchemy import text

    async with system_session() as db:
        svc = RuntimeService(db, redis)
        ctx = await svc.validate_token(x_session_token)
        if str(session_id) != ctx["session_id"]:
            raise Forbidden("Token does not match session")

        now = datetime.now(timezone.utc)
        response_id = uuid4()
        rv_id = uuid4()

        await db.execute(
            text(
                "INSERT INTO responses "
                "(id, session_id, question_id, serving_id, duration_ms, responded_at) "
                "VALUES (:id, :sid, :qid, :srv, :dur, :at)"
            ),
            {
                "id": str(response_id),
                "sid": str(session_id),
                "qid": str(payload.question_id),
                "srv": str(payload.serving_id) if payload.serving_id else None,
                "dur": payload.duration_ms,
                "at": now,
            },
        )

        has_intensity = any(p.intensity is not None for p in payload.points)
        has_toggle = any(p.event in ("check", "uncheck") for p in payload.points)
        summary = json.dumps({
            "type": "ti" if has_intensity else ("tcata" if has_toggle else "tds"),
            "n_points": len(payload.points),
            "duration_ms": payload.duration_ms,
        })
        await db.execute(
            text(
                "INSERT INTO response_values "
                "(id, response_id, attribute_id, value_type, json_value) "
                "VALUES (:id, :rid, NULL, 'json', CAST(:json AS JSONB))"
            ),
            {"id": str(rv_id), "rid": str(response_id), "json": summary},
        )

        if payload.points:
            await db.execute(
                text(
                    "INSERT INTO timeseries_points "
                    "(response_value_id, t_ms, attribute_id, event, intensity) "
                    "VALUES (:rv_id, :t_ms, :attr_id, CAST(:event AS tds_event), :intensity)"
                ),
                [
                    {
                        "rv_id": str(rv_id),
                        "t_ms": pt.t_ms,
                        "attr_id": str(pt.attribute_id) if pt.attribute_id else None,
                        "event": pt.event,
                        "intensity": pt.intensity,
                    }
                    for pt in payload.points
                ],
            )

    await redis.aclose()
    return TimeseriesUploadResult(
        response_id=response_id,
        accepted=True,
        points_saved=len(payload.points),
    )


@router.get("/sessions/{session_id}", response_model=SessionStatus)
async def get_session(
    session_id: UUID,
    x_session_token: str | None = Header(default=None, alias="X-Session-Token"),
) -> SessionStatus:
    if not x_session_token:
        raise Forbidden("Missing X-Session-Token header")

    redis = _get_redis()
    from api.core.db import system_session
    from sqlalchemy import text

    async with system_session() as db:
        svc = RuntimeService(db, redis)
        ctx = await svc.validate_token(x_session_token)
        if str(session_id) != ctx["session_id"]:
            raise Forbidden("Token does not match session")
        row = await db.execute(
            text("SELECT id, status, started_at, completed_at FROM sessions WHERE id = :id"),
            {"id": str(session_id)},
        )
        sess = row.mappings().first()

    await redis.aclose()
    from api.core.errors import NotFound
    if not sess:
        raise NotFound("Session", str(session_id))
    return SessionStatus(
        session_id=sess["id"],
        status=sess["status"],
        started_at=sess["started_at"],
        completed_at=sess["completed_at"],
    )
