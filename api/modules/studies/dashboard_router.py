"""Dashboard — single-request aggregation for the researcher home screen."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from api.core.db import system_session
from api.core.deps import AuthContext, require_role

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


# ── Response schemas ──────────────────────────────────────────────────────────

class DashboardStats(BaseModel):
    total_studies: int
    active_deployments: int
    total_panelists: int
    total_analyses: int


class ActiveDeployment(BaseModel):
    id: str
    name: str
    study_id: str
    study_title: str
    study_code: str
    mode: str
    status: str
    session_count: int
    target_n: int | None
    opens_at: str
    closes_at: str


class RecentStudy(BaseModel):
    id: str
    code: str
    title: str
    method: str
    version_status: str | None
    has_active_deployment: bool
    created_at: str


class RecentAnalysis(BaseModel):
    id: str
    study_id: str
    study_title: str
    study_code: str
    method: str
    created_at: str


class DashboardResponse(BaseModel):
    stats: DashboardStats
    active_deployments: list[ActiveDeployment]
    recent_studies: list[RecentStudy]
    recent_analyses: list[RecentAnalysis]


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.get("", response_model=DashboardResponse)
async def get_dashboard(
    auth: AuthContext = Depends(require_role("researcher", "panel_manager", "viewer")),
) -> DashboardResponse:
    org = str(auth.org_id)

    async with system_session() as db:
        # ── Aggregate stats ───────────────────────────────────────────────────
        stats_row = await db.execute(
            text("""
                SELECT
                  (SELECT COUNT(*) FROM studies
                   WHERE organization_id = :org AND deleted_at IS NULL) AS total_studies,
                  (SELECT COUNT(DISTINCT d.id)
                   FROM deployments d
                   JOIN study_versions sv ON sv.id = d.study_version_id
                   JOIN studies s ON s.id = sv.study_id
                   WHERE s.organization_id = :org AND d.status = 'open') AS active_deployments,
                  (SELECT COUNT(*) FROM panelists
                   WHERE organization_id = :org AND deleted_at IS NULL) AS total_panelists,
                  (SELECT COUNT(DISTINCT a.id)
                   FROM analyses a
                   JOIN study_versions sv ON sv.id = a.study_version_id
                   JOIN studies s ON s.id = sv.study_id
                   WHERE s.organization_id = :org) AS total_analyses
            """),
            {"org": org},
        )
        stats = stats_row.mappings().first()

        # ── Active deployments with session counts ────────────────────────────
        dep_rows = await db.execute(
            text("""
                SELECT
                  d.id, d.name, d.mode, d.status, d.target_n,
                  d.opens_at, d.closes_at,
                  s.id AS study_id, s.title AS study_title, s.code AS study_code,
                  COUNT(sess.id) AS session_count
                FROM deployments d
                JOIN study_versions sv ON sv.id = d.study_version_id
                JOIN studies s ON s.id = sv.study_id
                LEFT JOIN sessions sess ON sess.deployment_id = d.id
                WHERE s.organization_id = :org AND d.status = 'open'
                GROUP BY d.id, s.id, s.title, s.code
                ORDER BY d.opens_at DESC
                LIMIT 10
            """),
            {"org": org},
        )
        active_deps = [
            ActiveDeployment(
                id=str(r["id"]),
                name=r["name"],
                study_id=str(r["study_id"]),
                study_title=r["study_title"],
                study_code=r["study_code"],
                mode=r["mode"],
                status=r["status"],
                session_count=r["session_count"] or 0,
                target_n=r["target_n"],
                opens_at=r["opens_at"].isoformat() if r["opens_at"] else "",
                closes_at=r["closes_at"].isoformat() if r["closes_at"] else "",
            )
            for r in dep_rows.mappings()
        ]

        # ── Recent studies ────────────────────────────────────────────────────
        study_rows = await db.execute(
            text("""
                SELECT
                  s.id, s.code, s.title, s.method, s.created_at,
                  sv.status AS version_status,
                  (d.id IS NOT NULL) AS has_active_deployment
                FROM studies s
                LEFT JOIN study_versions sv ON sv.study_id = s.id AND sv.version_no = 1
                LEFT JOIN deployments d ON d.study_version_id = sv.id AND d.status = 'open'
                WHERE s.organization_id = :org AND s.deleted_at IS NULL
                ORDER BY s.created_at DESC
                LIMIT 6
            """),
            {"org": org},
        )
        recent_studies = [
            RecentStudy(
                id=str(r["id"]),
                code=r["code"],
                title=r["title"],
                method=r["method"],
                version_status=r["version_status"],
                has_active_deployment=bool(r["has_active_deployment"]),
                created_at=r["created_at"].isoformat() if r["created_at"] else "",
            )
            for r in study_rows.mappings()
        ]

        # ── Recent completed analyses ─────────────────────────────────────────
        analysis_rows = await db.execute(
            text("""
                SELECT
                  a.id, a.method, a.created_at,
                  s.id AS study_id, s.title AS study_title, s.code AS study_code
                FROM analyses a
                JOIN study_versions sv ON sv.id = a.study_version_id
                JOIN studies s ON s.id = sv.study_id
                WHERE s.organization_id = :org AND a.status = 'completed'
                ORDER BY a.created_at DESC
                LIMIT 5
            """),
            {"org": org},
        )
        recent_analyses = [
            RecentAnalysis(
                id=str(r["id"]),
                study_id=str(r["study_id"]),
                study_title=r["study_title"],
                study_code=r["study_code"],
                method=r["method"],
                created_at=r["created_at"].isoformat() if r["created_at"] else "",
            )
            for r in analysis_rows.mappings()
        ]

    return DashboardResponse(
        stats=DashboardStats(
            total_studies=stats["total_studies"] or 0,
            active_deployments=stats["active_deployments"] or 0,
            total_panelists=stats["total_panelists"] or 0,
            total_analyses=stats["total_analyses"] or 0,
        ),
        active_deployments=active_deps,
        recent_studies=recent_studies,
        recent_analyses=recent_analyses,
    )
