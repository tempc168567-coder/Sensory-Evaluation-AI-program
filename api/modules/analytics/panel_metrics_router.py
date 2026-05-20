"""Panel metrics API — per-panelist performance monitoring."""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from api.core.db import system_session
from api.core.deps import AuthContext, require_role

router = APIRouter(prefix="/panel-metrics", tags=["Panel Metrics"])


class PanelMetricPublic(BaseModel):
    panelist_id: UUID
    panelist_label: str | None
    question_code: str
    n_samples: int | None
    n_reps: int | None
    panelist_f: float | None
    panelist_p: float | None
    can_discriminate: bool | None
    agreement_r: float | None
    retest_r: float | None
    computed_at: datetime


@router.get("", response_model=list[PanelMetricPublic])
async def list_panel_metrics(
    deployment_id: UUID,
    question_code: str | None = None,
    auth: AuthContext = Depends(require_role("researcher", "viewer")),
) -> list[PanelMetricPublic]:
    """Return per-panelist metrics for a deployment (optionally filtered by question_code)."""
    async with system_session() as db:
        # Join back to studies to enforce org-level access control
        where = (
            "pm.deployment_id = :dep_id "
            "AND s.organization_id = :org_id"
        )
        bind: dict = {"dep_id": str(deployment_id), "org_id": str(auth.org_id)}

        if question_code:
            where += " AND pm.question_code = :qc"
            bind["qc"] = question_code

        rows = await db.execute(
            text(
                "SELECT pm.panelist_id, pm.panelist_label, pm.question_code, "
                "       pm.n_samples, pm.n_reps, pm.panelist_f, pm.panelist_p, "
                "       pm.can_discriminate, pm.agreement_r, pm.retest_r, pm.computed_at "
                "FROM panel_metrics pm "
                "JOIN deployments d   ON d.id  = pm.deployment_id "
                "JOIN study_versions sv ON sv.id = d.study_version_id "
                "JOIN studies s       ON s.id  = sv.study_id "
                f"WHERE {where} "
                "ORDER BY pm.question_code, pm.panelist_label"
            ),
            bind,
        )
        return [PanelMetricPublic(**dict(r)) for r in rows.mappings()]
