"""Analytics API — async job submission and polling."""
from uuid import UUID, uuid4
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select

from api.core.config import get_settings
from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound, Validation

from .models import Analysis
from .schemas import AnalysisPublic, AnalysisRequest, SUPPORTED_METHODS

router = APIRouter(prefix="/analyses", tags=["Analytics"])


@router.get("", response_model=list[AnalysisPublic])
async def list_analyses(
    study_version_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer")),
) -> list[AnalysisPublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        result = await session.execute(
            select(Analysis)
            .where(Analysis.organization_id == auth.org_id)
            .where(Analysis.study_version_id == study_version_id)
            .order_by(Analysis.created_at.desc())
        )
        analyses = result.scalars().all()
        return [AnalysisPublic.model_validate(a, from_attributes=True) for a in analyses]


@router.post("", response_model=AnalysisPublic, status_code=202)
async def submit_analysis(
    payload: AnalysisRequest,
    auth: AuthContext = Depends(require_role("researcher")),
) -> AnalysisPublic:
    if payload.method not in SUPPORTED_METHODS:
        raise Validation(errors=[{"path": "method", "code": "unsupported", "message": f"'{payload.method}' is not a supported method"}])

    analysis = Analysis(
        id=uuid4(),
        organization_id=auth.org_id,
        study_version_id=payload.study_version_id,
        deployment_id=payload.deployment_id,
        method=payload.method,
        parameters=payload.parameters,
        status="queued",
        progress=0,
        created_by=auth.user_id,
        created_at=datetime.now(timezone.utc),
    )

    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        session.add(analysis)

    # Enqueue RQ job
    import redis as sync_redis
    from rq import Queue
    from .jobs import run_analysis

    r = sync_redis.from_url(get_settings().redis_url)
    q = Queue("analysis", connection=r)
    q.enqueue(run_analysis, str(analysis.id), job_timeout=300)

    return AnalysisPublic.model_validate(analysis, from_attributes=True)


@router.get("/{analysis_id}", response_model=AnalysisPublic)
async def get_analysis(
    analysis_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer")),
) -> AnalysisPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        analysis = await session.get(Analysis, analysis_id)
        if not analysis or analysis.organization_id != auth.org_id:
            raise NotFound("Analysis", str(analysis_id))
        return AnalysisPublic.model_validate(analysis, from_attributes=True)
