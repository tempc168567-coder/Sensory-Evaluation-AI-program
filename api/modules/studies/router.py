"""Studies module — full Sprint 1 API surface."""
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, select, text
from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role
from api.shared.base import Base

from .models import StudyVersion as SVModel
from .schemas import (
    DeploymentCreate,
    DeploymentPublic,
    DeploymentReopen,
    DesignMatrixCreate,
    DesignMatrixPublic,
    QuestionCreate,
    QuestionPatch,
    QuestionPublic,
    StudySampleBulkCreate,
    StudySampleCopyFrom,
    StudySampleCreate,
    StudySamplePublic,
    StudyVersionCreate,
    StudyVersionSummary,
)
from .service import (
    DeploymentService,
    DesignMatrixService,
    QuestionService,
    StudySampleService,
    StudyVersionService,
)

router = APIRouter(tags=["Studies"])


# --------------------------------------------------------------------------
# Study model (Sprint 0 kept inline here; Sprint 2 can extract to models.py)
# --------------------------------------------------------------------------

class Study(Base):
    __tablename__ = "studies"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str | None] = mapped_column(nullable=True)
    method: Mapped[str] = mapped_column(PG_ENUM("discrimination", "descriptive", "consumer", "tds", "ti", "mixed", name="study_method", create_type=False), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StudyCreateRequest(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9_-]+$")
    title: str
    method: str = Field(pattern=r"^(discrimination|descriptive|consumer|tds|ti|mixed)$")
    description: str | None = None


class StudyPublic(BaseModel):
    id: UUID
    code: str
    title: str
    method: str
    description: str | None
    owner_id: UUID
    created_at: datetime


# --------------------------------------------------------------------------
# Studies CRUD
# --------------------------------------------------------------------------

@router.get("/studies", response_model=list[StudyPublic])
async def list_studies(
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[StudyPublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        stmt = (
            select(Study)
            .where(Study.organization_id == auth.org_id, Study.deleted_at.is_(None))
            .order_by(Study.created_at.desc())
            .limit(50)
        )
        rows = list((await session.execute(stmt)).scalars().all())
        return [StudyPublic.model_validate(r, from_attributes=True) for r in rows]


@router.post("/studies", response_model=StudyPublic, status_code=201)
async def create_study(
    payload: StudyCreateRequest,
    auth: AuthContext = Depends(require_role("researcher")),
) -> StudyPublic:
    now = datetime.now(UTC)
    study_id = uuid4()
    study = Study(
        id=study_id,
        organization_id=auth.org_id,
        code=payload.code,
        title=payload.title,
        description=payload.description,
        method=payload.method,
        owner_id=auth.user_id,
        created_at=now,
        updated_at=now,
    )
    try:
        async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
            session.add(study)
            await session.flush()  # ensure studies row exists before FK reference
            sv = SVModel(
                id=uuid4(),
                study_id=study_id,
                version_no=1,
                status="draft",
                created_by=auth.user_id,
                created_at=now,
            )
            session.add(sv)
    except IntegrityError as e:
        raise HTTPException(
            status_code=409, detail=f"代碼 '{payload.code}' 已存在 (Study code already exists)"
        ) from e
    return StudyPublic.model_validate(study, from_attributes=True)


@router.get("/studies/{study_id}", response_model=StudyPublic)
async def get_study(
    study_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> StudyPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        stmt = select(Study).where(Study.id == study_id, Study.organization_id == auth.org_id, Study.deleted_at.is_(None))
        study = (await session.execute(stmt)).scalar_one_or_none()
        if not study:
            from api.core.errors import NotFound
            raise NotFound("Study", str(study_id))
        return StudyPublic.model_validate(study, from_attributes=True)


class StudyCloneRequest(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9_-]+$")
    title: str


@router.delete("/studies/{study_id}", status_code=204)
async def delete_study(
    study_id: UUID,
    auth: AuthContext = Depends(require_role("researcher")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        stmt = select(Study).where(
            Study.id == study_id,
            Study.organization_id == auth.org_id,
            Study.deleted_at.is_(None),
        )
        study = (await session.execute(stmt)).scalar_one_or_none()
        if not study:
            from api.core.errors import NotFound
            raise NotFound("Study", str(study_id))
        study.deleted_at = datetime.now(UTC)


@router.post("/studies/{study_id}/clone", response_model=StudyPublic, status_code=201)
async def clone_study(
    study_id: UUID,
    payload: StudyCloneRequest,
    auth: AuthContext = Depends(require_role("researcher")),
) -> StudyPublic:
    """Deep-copy a study (questions + options + samples) into a new draft study."""
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        # Load source study
        source_stmt = select(Study).where(
            Study.id == study_id,
            Study.organization_id == auth.org_id,
            Study.deleted_at.is_(None),
        )
        source = (await session.execute(source_stmt)).scalar_one_or_none()
        if not source:
            from api.core.errors import NotFound
            raise NotFound("Study", str(study_id))

        # Get latest source version
        sv_stmt = (
            select(SVModel)
            .where(SVModel.study_id == study_id)
            .order_by(SVModel.version_no.desc())
            .limit(1)
        )
        source_sv = (await session.execute(sv_stmt)).scalar_one_or_none()

        now = datetime.now(UTC)
        new_study_id = uuid4()
        new_sv_id = uuid4()

        # Create new Study
        new_study = Study(
            id=new_study_id,
            organization_id=auth.org_id,
            code=payload.code,
            title=payload.title,
            description=source.description,
            method=source.method,
            owner_id=auth.user_id,
            created_at=now,
            updated_at=now,
        )
        session.add(new_study)
        await session.flush()

        # Create new StudyVersion v1 draft
        new_sv = SVModel(
            id=new_sv_id,
            study_id=new_study_id,
            version_no=1,
            status="draft",
            created_by=auth.user_id,
            created_at=now,
        )
        session.add(new_sv)
        await session.flush()

        if source_sv:
            # Copy questions
            q_rows = await session.execute(
                text(
                    "SELECT id, order_no, type, code, prompt, prompt_localized, config, "
                    "attribute_id, per_sample, is_required, show_when "
                    "FROM questions WHERE study_version_id = :v ORDER BY order_no"
                ),
                {"v": str(source_sv.id)},
            )
            questions = list(q_rows.mappings())
            old_to_new_q: dict[str, str] = {}
            for q in questions:
                new_qid = str(uuid4())
                old_to_new_q[str(q["id"])] = new_qid
                await session.execute(
                    text(
                        "INSERT INTO questions "
                        "(id, study_version_id, order_no, type, code, prompt, prompt_localized, "
                        " config, attribute_id, per_sample, is_required, show_when, created_at) "
                        "VALUES (:id, :sv, :order_no, :type, :code, :prompt, "
                        "        CAST(:prompt_loc AS JSONB), CAST(:config AS JSONB), :attr_id, "
                        "        :per_sample, :is_required, CAST(:show_when AS JSONB), :now)"
                    ),
                    {
                        "id": new_qid,
                        "sv": str(new_sv_id),
                        "order_no": q["order_no"],
                        "type": q["type"],
                        "code": q["code"],
                        "prompt": q["prompt"],
                        "prompt_loc": json.dumps(q["prompt_localized"] or {}),
                        "config": json.dumps(dict(q["config"] or {})),
                        "attr_id": str(q["attribute_id"]) if q["attribute_id"] else None,
                        "per_sample": q["per_sample"],
                        "is_required": q["is_required"],
                        "show_when": json.dumps(dict(q["show_when"])) if q["show_when"] else None,
                        "now": now,
                    },
                )

            # Copy question options
            for old_qid, new_qid in old_to_new_q.items():
                opt_rows = await session.execute(
                    text(
                        "SELECT order_no, label, label_localized, value, attribute_id "
                        "FROM question_options WHERE question_id = :q ORDER BY order_no"
                    ),
                    {"q": old_qid},
                )
                for opt in opt_rows.mappings():
                    await session.execute(
                        text(
                            "INSERT INTO question_options "
                            "(id, question_id, order_no, label, label_localized, value, attribute_id) "
                            "VALUES (:id, :qid, :order_no, :label, CAST(:label_loc AS JSONB), :value, :attr_id)"
                        ),
                        {
                            "id": str(uuid4()),
                            "qid": new_qid,
                            "order_no": opt["order_no"],
                            "label": opt["label"],
                            "label_loc": json.dumps(dict(opt["label_localized"] or {})),
                            "value": opt["value"],
                            "attr_id": str(opt["attribute_id"]) if opt["attribute_id"] else None,
                        },
                    )

            # Copy study samples
            ss_rows = await session.execute(
                text(
                    "SELECT sample_id, internal_code, default_blind_code, display_order "
                    "FROM study_samples WHERE study_version_id = :v ORDER BY display_order"
                ),
                {"v": str(source_sv.id)},
            )
            for ss in ss_rows.mappings():
                await session.execute(
                    text(
                        "INSERT INTO study_samples "
                        "(id, study_version_id, sample_id, internal_code, default_blind_code, display_order) "
                        "VALUES (:id, :sv, :sample_id, :code, :blind_code, :order)"
                    ),
                    {
                        "id": str(uuid4()),
                        "sv": str(new_sv_id),
                        "sample_id": str(ss["sample_id"]),
                        "code": ss["internal_code"],
                        "blind_code": ss["default_blind_code"],
                        "order": ss["display_order"],
                    },
                )

        return StudyPublic.model_validate(new_study, from_attributes=True)


# --------------------------------------------------------------------------
# Study Versions
# --------------------------------------------------------------------------

@router.get("/studies/{study_id}/versions", response_model=list[StudyVersionSummary])
async def list_versions(
    study_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[StudyVersionSummary]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = StudyVersionService(session)
        versions = await svc.list_versions(study_id)
        return [StudyVersionSummary.model_validate(v, from_attributes=True) for v in versions]


@router.get("/studies/{study_id}/versions/{version_no}", response_model=StudyVersionSummary)
async def get_version(
    study_id: UUID,
    version_no: int,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> StudyVersionSummary:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = StudyVersionService(session)
        v = await svc.get_version(study_id, version_no)
        return StudyVersionSummary.model_validate(v, from_attributes=True)


@router.post("/studies/{study_id}/versions", response_model=StudyVersionSummary, status_code=201)
async def create_version(
    study_id: UUID,
    payload: StudyVersionCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> StudyVersionSummary:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = StudyVersionService(session)
        v = await svc.create_draft(study_id, auth.user_id, payload.notes, payload.from_version_no)
        return StudyVersionSummary.model_validate(v, from_attributes=True)


@router.post("/studies/{study_id}/versions/{version_no}/lock", response_model=StudyVersionSummary)
async def lock_version(
    study_id: UUID,
    version_no: int,
    auth: AuthContext = Depends(require_role("researcher")),
) -> StudyVersionSummary:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = StudyVersionService(session)
        v = await svc.lock_version(study_id, version_no, auth.user_id)
        return StudyVersionSummary.model_validate(v, from_attributes=True)


# --------------------------------------------------------------------------
# Questions
# --------------------------------------------------------------------------

@router.get("/studies/{study_id}/versions/{version_no}/questions", response_model=list[QuestionPublic])
async def list_questions(
    study_id: UUID,
    version_no: int,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[QuestionPublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = QuestionService(session)
        questions = await svc.list_questions(study_id, version_no)
        return [QuestionPublic.model_validate(q, from_attributes=True) for q in questions]


@router.post("/studies/{study_id}/versions/{version_no}/questions", response_model=QuestionPublic, status_code=201)
async def create_question(
    study_id: UUID,
    version_no: int,
    payload: QuestionCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> QuestionPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = QuestionService(session)
        q = await svc.create_question(study_id, version_no, payload)
        return QuestionPublic.model_validate(q, from_attributes=True)


@router.patch("/studies/{study_id}/versions/{version_no}/questions/{question_id}", response_model=QuestionPublic)
async def patch_question(
    study_id: UUID,
    version_no: int,
    question_id: UUID,
    payload: QuestionPatch,
    auth: AuthContext = Depends(require_role("researcher")),
) -> QuestionPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = QuestionService(session)
        q = await svc.patch_question(study_id, version_no, question_id, payload)
        return QuestionPublic.model_validate(q, from_attributes=True)


@router.delete("/studies/{study_id}/versions/{version_no}/questions/{question_id}", status_code=204)
async def delete_question(
    study_id: UUID,
    version_no: int,
    question_id: UUID,
    auth: AuthContext = Depends(require_role("researcher")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = QuestionService(session)
        await svc.delete_question(study_id, version_no, question_id)


# --------------------------------------------------------------------------
# Study Samples
# --------------------------------------------------------------------------

@router.get("/studies/{study_id}/versions/{version_no}/samples", response_model=list[StudySamplePublic])
async def list_study_samples(
    study_id: UUID,
    version_no: int,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[StudySamplePublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = StudySampleService(session)
        samples = await svc.list(study_id, version_no)
        return [StudySamplePublic.model_validate(s, from_attributes=True) for s in samples]


@router.post("/studies/{study_id}/versions/{version_no}/samples", response_model=StudySamplePublic, status_code=201)
async def add_study_sample(
    study_id: UUID,
    version_no: int,
    payload: StudySampleCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> StudySamplePublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = StudySampleService(session)
        ss = await svc.add(study_id, version_no, payload)
        return StudySamplePublic.model_validate(ss, from_attributes=True)


@router.delete("/studies/{study_id}/versions/{version_no}/samples/{sample_id}", status_code=204)
async def remove_study_sample(
    study_id: UUID,
    version_no: int,
    sample_id: UUID,
    auth: AuthContext = Depends(require_role("researcher")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = StudySampleService(session)
        await svc.remove(study_id, version_no, sample_id)


@router.post(
    "/studies/{study_id}/versions/{version_no}/samples/bulk",
    response_model=list[StudySamplePublic],
    status_code=201,
)
async def bulk_add_study_samples(
    study_id: UUID,
    version_no: int,
    payload: StudySampleBulkCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> list[StudySamplePublic]:
    """Add multiple samples to a draft study version in a single request."""
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = StudySampleService(session)
        added: list[StudySamplePublic] = []
        for item in payload.samples:
            ss = await svc.add(study_id, version_no, item)
            added.append(StudySamplePublic.model_validate(ss, from_attributes=True))
        return added


@router.post(
    "/studies/{study_id}/versions/{version_no}/samples/copy-from",
    response_model=list[StudySamplePublic],
    status_code=201,
)
async def copy_samples_from_version(
    study_id: UUID,
    version_no: int,
    payload: StudySampleCopyFrom,
    auth: AuthContext = Depends(require_role("researcher")),
) -> list[StudySamplePublic]:
    """Copy all samples from another study version into this draft version."""
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = StudySampleService(session)
        sv_repo = svc.sv_repo

        # Verify target is draft
        await svc._assert_draft(study_id, version_no)

        # Fetch source samples (org-level check: source must belong to same org)
        source_rows = await session.execute(
            text(
                "SELECT ss.sample_id, ss.internal_code, ss.default_blind_code, ss.display_order "
                "FROM study_samples ss "
                "JOIN study_versions sv ON sv.id = ss.study_version_id "
                "JOIN studies s ON s.id = sv.study_id "
                "WHERE ss.study_version_id = :svid AND s.organization_id = :org "
                "ORDER BY ss.display_order"
            ),
            {"svid": str(payload.source_version_id), "org": str(auth.org_id)},
        )
        source_samples = list(source_rows.mappings())
        if not source_samples:
            return []

        added: list[StudySamplePublic] = []
        for row in source_samples:
            item = StudySampleCreate(
                sample_id=row["sample_id"],
                internal_code=row["internal_code"],
                default_blind_code=row["default_blind_code"],
                display_order=row["display_order"],
            )
            try:
                ss = await svc.add(study_id, version_no, item)
                added.append(StudySamplePublic.model_validate(ss, from_attributes=True))
            except Exception:
                pass  # skip duplicates (same internal_code already exists)
        return added


# --------------------------------------------------------------------------
# Design Matrices
# --------------------------------------------------------------------------

@router.get("/studies/{study_id}/versions/{version_no}/design-matrices", response_model=list[DesignMatrixPublic])
async def list_design_matrices(
    study_id: UUID,
    version_no: int,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[DesignMatrixPublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = DesignMatrixService(session)
        mxs = await svc.list(study_id, version_no)
        return [DesignMatrixPublic.model_validate(m, from_attributes=True) for m in mxs]


@router.post("/studies/{study_id}/versions/{version_no}/design-matrices", response_model=DesignMatrixPublic, status_code=201)
async def generate_design_matrix(
    study_id: UUID,
    version_no: int,
    payload: DesignMatrixCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> DesignMatrixPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = DesignMatrixService(session)
        dm = await svc.generate(study_id, version_no, payload)
        return DesignMatrixPublic.model_validate(dm, from_attributes=True)


# --------------------------------------------------------------------------
# Deployments
# --------------------------------------------------------------------------

@router.post("/studies/{study_id}/versions/{version_no}/deployments", response_model=DeploymentPublic, status_code=201)
async def create_deployment(
    study_id: UUID,
    version_no: int,
    payload: DeploymentCreate,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> DeploymentPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = DeploymentService(session)
        dep = await svc.create(study_id, version_no, payload, auth.user_id)
        return DeploymentPublic.model_validate(dep, from_attributes=True)


@router.get("/studies/{study_id}/versions/{version_no}/deployments", response_model=list[DeploymentPublic])
async def list_deployments(
    study_id: UUID,
    version_no: int,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[DeploymentPublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = DeploymentService(session)
        deps = await svc.list_for_version(study_id, version_no)
        return [DeploymentPublic.model_validate(d, from_attributes=True) for d in deps]


@router.get("/deployments/{deployment_id}", response_model=DeploymentPublic)
async def get_deployment(
    deployment_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> DeploymentPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        from .repository import DeploymentRepo
        repo = DeploymentRepo(session)
        dep = await repo.get(deployment_id)
        if not dep:
            from api.core.errors import NotFound
            raise NotFound("Deployment", str(deployment_id))
        return DeploymentPublic.model_validate(dep, from_attributes=True)


@router.post("/deployments/{deployment_id}/open", response_model=DeploymentPublic)
async def open_deployment(
    deployment_id: UUID,
    payload: DeploymentReopen | None = None,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> DeploymentPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = DeploymentService(session)
        dep = await svc.open(deployment_id, closes_at=payload.closes_at if payload else None)
        return DeploymentPublic.model_validate(dep, from_attributes=True)


@router.post("/deployments/{deployment_id}/close", response_model=DeploymentPublic)
async def close_deployment(
    deployment_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> DeploymentPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = DeploymentService(session)
        dep = await svc.close(deployment_id)
        return DeploymentPublic.model_validate(dep, from_attributes=True)


@router.delete("/deployments/{deployment_id}", status_code=204)
async def delete_deployment(
    deployment_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        svc = DeploymentService(session)
        await svc.delete(deployment_id)


class QuotaStats(BaseModel):
    name: str
    limit: int
    claimed: int


class DeploymentStats(BaseModel):
    session_count: int
    completed_count: int
    screened_out_count: int = 0
    quota_full_count: int = 0
    quotas: list[QuotaStats] = []


@router.get("/deployments/{deployment_id}/stats", response_model=DeploymentStats)
async def get_deployment_stats(
    deployment_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> DeploymentStats:
    from api.core.db import system_session as sys_session
    async with sys_session() as db:
        dep_row = await db.execute(
            text(
                "SELECT d.id, d.config FROM deployments d "
                "JOIN study_versions sv ON sv.id = d.study_version_id "
                "JOIN studies s ON s.id = sv.study_id "
                "WHERE d.id = :id AND s.organization_id = :org"
            ),
            {"id": str(deployment_id), "org": str(auth.org_id)},
        )
        dep = dep_row.mappings().first()
        if not dep:
            from api.core.errors import NotFound
            raise NotFound("Deployment", str(deployment_id))

        stats_row = await db.execute(
            text(
                "SELECT COUNT(*) AS session_count, "
                "COUNT(*) FILTER (WHERE status = 'completed') AS completed_count, "
                "COUNT(*) FILTER (WHERE status = 'screened_out') AS screened_out_count, "
                "COUNT(*) FILTER (WHERE status = 'quota_full') AS quota_full_count "
                "FROM sessions WHERE deployment_id = :id"
            ),
            {"id": str(deployment_id)},
        )
        stats = stats_row.mappings().first()

        quotas: list[QuotaStats] = []
        quota_defs = ((dep["config"] or {}).get("screener") or {}).get("quotas") or []
        if quota_defs:
            claim_rows = await db.execute(
                text(
                    "SELECT quota_name, COUNT(*) AS n FROM quota_claims "
                    "WHERE deployment_id = :id GROUP BY quota_name"
                ),
                {"id": str(deployment_id)},
            )
            claimed = {r["quota_name"]: int(r["n"]) for r in claim_rows.mappings()}
            quotas = [
                QuotaStats(name=q["name"], limit=int(q["limit"]), claimed=claimed.get(q["name"], 0))
                for q in quota_defs
            ]
    return DeploymentStats(
        session_count=int(stats["session_count"] or 0),
        completed_count=int(stats["completed_count"] or 0),
        screened_out_count=int(stats["screened_out_count"] or 0),
        quota_full_count=int(stats["quota_full_count"] or 0),
        quotas=quotas,
    )
