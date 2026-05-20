"""Cross-study comparison endpoint."""
import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role

router = APIRouter(prefix="/compare", tags=["Analytics"])


class CompareRequest(BaseModel):
    study_ids: list[UUID]
    metric: str = "anova_means"
    question_code: str | None = None


class StudyMeta(BaseModel):
    study_id: UUID
    study_code: str
    study_title: str
    version_no: int


class CompareResult(BaseModel):
    metric: str
    question_code: str | None
    studies: list[StudyMeta]
    samples: list[str]
    data: dict[str, dict[str, float | None]]


@router.post("", response_model=CompareResult)
async def compare_studies(
    payload: CompareRequest,
    auth: AuthContext = Depends(require_role("researcher", "viewer")),
) -> CompareResult:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        studies = await _fetch_study_metas(payload.study_ids, auth.org_id, db)
        if not studies:
            return CompareResult(
                metric=payload.metric, question_code=payload.question_code,
                studies=[], samples=[], data={},
            )

        sv_ids = [s["version_id"] for s in studies]
        study_keys = {s["version_id"]: s["study_code"] for s in studies}

        if payload.metric in ("anova_means", "anova_mixed_means"):
            data, samples = await _fetch_anova_means(sv_ids, study_keys, payload.question_code, db)
        elif payload.metric == "descriptive_stats":
            data, samples = await _fetch_descriptive_means(sv_ids, study_keys, payload.question_code, db)
        elif payload.metric == "completion_rate":
            data, samples = await _fetch_completion_rates(sv_ids, study_keys, db)
        else:
            data, samples = {}, []

        study_metas = [
            StudyMeta(
                study_id=s["study_id"],
                study_code=s["study_code"],
                study_title=s["study_title"],
                version_no=s["version_no"],
            )
            for s in studies
        ]
        return CompareResult(
            metric=payload.metric,
            question_code=payload.question_code,
            studies=study_metas,
            samples=samples,
            data=data,
        )


# ── Query helpers ─────────────────────────────────────────────────────────────

async def _fetch_study_metas(study_ids: list[UUID], org_id: UUID, db) -> list[dict]:
    """Return the latest locked study_version for each requested study."""
    id_list = ", ".join(f"'{str(sid)}'" for sid in study_ids)
    rows = await db.execute(text(f"""
        SELECT DISTINCT ON (s.id)
            s.id AS study_id, s.code AS study_code, s.title AS study_title,
            sv.id AS version_id, sv.version_no
        FROM studies s
        JOIN study_versions sv ON sv.study_id = s.id
        WHERE s.id IN ({id_list})
          AND s.organization_id = :org
          AND sv.status = 'locked'
        ORDER BY s.id, sv.version_no DESC
    """), {"org": str(org_id)})
    return [dict(r) for r in rows.mappings().all()]


async def _fetch_anova_means(
    sv_ids: list[UUID],
    study_keys: dict[UUID, str],
    question_code: str | None,
    db,
) -> tuple[dict[str, dict[str, float | None]], list[str]]:
    id_list = ", ".join(f"'{str(sv)}'" for sv in sv_ids)
    methods = "'anova_oneway', 'anova_mixed'"
    rows = await db.execute(text(f"""
        SELECT DISTINCT ON (a.study_version_id)
            a.study_version_id, a.result
        FROM analyses a
        WHERE a.study_version_id IN ({id_list})
          AND a.method IN ({methods})
          AND a.status = 'completed'
        ORDER BY a.study_version_id, a.created_at DESC
    """))

    all_samples: set[str] = set()
    raw: dict[str, dict[str, float | None]] = {}

    for row in rows.mappings().all():
        sv_id = UUID(str(row["study_version_id"]))
        study_code = study_keys.get(sv_id, str(sv_id))
        result = row["result"]
        if isinstance(result, str):
            result = json.loads(result)
        descriptive: dict[str, Any] = (result or {}).get("descriptive") or {}
        raw[study_code] = {s: float(v.get("mean") or 0) for s, v in descriptive.items()}
        all_samples.update(raw[study_code].keys())

    samples = sorted(all_samples)
    data: dict[str, dict[str, float | None]] = {
        sample: {code: raw.get(code, {}).get(sample) for code in study_keys.values()}
        for sample in samples
    }
    return data, samples


async def _fetch_descriptive_means(
    sv_ids: list[UUID],
    study_keys: dict[UUID, str],
    question_code: str | None,
    db,
) -> tuple[dict[str, dict[str, float | None]], list[str]]:
    id_list = ", ".join(f"'{str(sv)}'" for sv in sv_ids)
    qcode_filter = "AND q_code = :qcode" if question_code else ""
    rows = await db.execute(
        text(f"""
            SELECT study_version_id, sample_internal_code, AVG(numeric_value) AS mean_val
            FROM v_responses_flat
            WHERE study_version_id IN ({id_list})
              AND numeric_value IS NOT NULL
              {qcode_filter}
            GROUP BY study_version_id, sample_internal_code
        """),
        ({"qcode": question_code} if question_code else {}),
    )

    all_samples: set[str] = set()
    raw: dict[str, dict[str, float]] = {}
    for row in rows.mappings().all():
        sv_id = UUID(str(row["study_version_id"]))
        study_code = study_keys.get(sv_id, str(sv_id))
        sample = row["sample_internal_code"] or "—"
        raw.setdefault(study_code, {})[sample] = float(row["mean_val"] or 0)
        all_samples.add(sample)

    samples = sorted(all_samples)
    data: dict[str, dict[str, float | None]] = {
        sample: {code: raw.get(code, {}).get(sample) for code in study_keys.values()}
        for sample in samples
    }
    return data, samples


async def _fetch_completion_rates(
    sv_ids: list[UUID],
    study_keys: dict[UUID, str],
    db,
) -> tuple[dict[str, dict[str, float | None]], list[str]]:
    id_list = ", ".join(f"'{str(sv)}'" for sv in sv_ids)
    rows = await db.execute(text(f"""
        SELECT sv_id, study_version_id,
               COUNT(*) FILTER (WHERE status='completed')::float / NULLIF(COUNT(*),0) AS rate
        FROM (
            SELECT d.study_version_id,
                   d.study_version_id AS sv_id,
                   ses.status
            FROM sessions ses
            JOIN deployments d ON d.id = ses.deployment_id
            WHERE d.study_version_id IN ({id_list})
        ) sub
        GROUP BY sv_id, study_version_id
    """))

    data: dict[str, dict[str, float | None]] = {
        "Completion Rate": {}
    }
    for row in rows.mappings().all():
        sv_id = UUID(str(row["study_version_id"]))
        study_code = study_keys.get(sv_id, str(sv_id))
        data["Completion Rate"][study_code] = round(float(row["rate"] or 0) * 100, 1)

    samples = ["Completion Rate"]
    return data, samples
