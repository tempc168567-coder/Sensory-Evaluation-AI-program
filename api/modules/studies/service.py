"""Studies business logic: version management, locking, design matrix generation."""
import secrets
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.errors import Conflict, Forbidden, LockedResource, NotFound, Validation

from .design_matrix import (
    generate_triangle_matrix, generate_duo_trio_matrix,
    generate_tetrad_matrix, generate_two_afc_matrix,
    generate_three_afc_matrix, generate_paired_comparison_matrix,
    generate_complete_block_matrix, generate_williams_matrix,
    generate_bibd_matrix, generate_random_qda_matrix,
)
from .models import DesignMatrix, Deployment, Question, QuestionOption, StudySample, StudyVersion
from .question_configs import (
    condition_question_codes,
    discrimination_types,
    validate_condition,
    validate_question_config,
    validate_screener_config,
)
from .repository import (
    DesignMatrixRepo,
    DeploymentRepo,
    QuestionRepo,
    StudySampleRepo,
    StudyVersionRepo,
)
from .schemas import (
    DeploymentCreate,
    DesignMatrixCreate,
    DesignMatrixPublic,
    QuestionCreate,
    QuestionPatch,
    StudySampleCreate,
    StudyVersionCreate,
)


class StudyVersionService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = StudyVersionRepo(session)
        self.q_repo = QuestionRepo(session)
        self.ss_repo = StudySampleRepo(session)
        self.dm_repo = DesignMatrixRepo(session)

    async def list_versions(self, study_id: UUID) -> list[StudyVersion]:
        return await self.repo.list(study_id)

    async def get_version(self, study_id: UUID, version_no: int) -> StudyVersion:
        sv = await self.repo.get_by_study_and_no(study_id, version_no)
        if not sv:
            raise NotFound("StudyVersion", f"{study_id}/v{version_no}")
        return sv

    async def create_draft(
        self,
        study_id: UUID,
        created_by: UUID,
        notes: str | None = None,
        from_version_no: int | None = None,
    ) -> StudyVersion:
        next_no = (await self.repo.max_version_no(study_id)) + 1
        sv = StudyVersion(
            id=uuid4(),
            study_id=study_id,
            version_no=next_no,
            status="draft",
            notes=notes,
            created_by=created_by,
            created_at=datetime.now(timezone.utc),
        )
        return await self.repo.create(sv)

    async def lock_version(
        self,
        study_id: UUID,
        version_no: int,
        locked_by: UUID,
    ) -> StudyVersion:
        sv = await self.get_version(study_id, version_no)
        if sv.status == "locked":
            raise LockedResource("Study version is already locked")
        if sv.status == "archived":
            raise Conflict("Cannot lock an archived version")

        errors = await self._validate_for_lock(sv)
        if errors:
            raise Validation(errors=[{"path": e["path"], "code": "invalid", "message": e["msg"]} for e in errors])

        sv.status = "locked"
        sv.locked_at = datetime.now(timezone.utc)
        sv.locked_by = locked_by
        return sv

    async def _validate_for_lock(self, sv: StudyVersion) -> list[dict[str, str]]:
        errors: list[dict[str, str]] = []
        questions = await self.q_repo.list(sv.id)
        study_samples = await self.ss_repo.list(sv.id)
        design_matrices = await self.dm_repo.list(sv.id)

        has_samples = len(study_samples) > 0
        discrim_types = discrimination_types()

        for q in questions:
            config_errors = validate_question_config(q.type, q.config)
            for ce in config_errors:
                errors.append({"path": f"question[{q.order_no}].config", "msg": ce})

            if q.per_sample and not has_samples:
                errors.append({
                    "path": f"question[{q.order_no}]",
                    "msg": "per_sample=True requires at least one study sample",
                })

            if q.type in discrim_types and not design_matrices:
                errors.append({
                    "path": f"question[{q.order_no}]",
                    "msg": f"Discrimination question type '{q.type}' requires a design matrix",
                })

        # show_when references must point at questions defined earlier in the ballot
        codes_by_order = {q.code: q.order_no for q in questions if q.code}
        for q in questions:
            if not q.show_when:
                continue
            for ref in condition_question_codes(q.show_when):
                if ref not in codes_by_order:
                    errors.append({
                        "path": f"question[{q.order_no}].show_when",
                        "msg": f"show_when references unknown question code '{ref}'",
                    })
                elif codes_by_order[ref] >= q.order_no:
                    errors.append({
                        "path": f"question[{q.order_no}].show_when",
                        "msg": f"show_when references '{ref}' which is not answered before this question",
                    })

        return errors


class QuestionService:
    def __init__(self, session: AsyncSession) -> None:
        self.q_repo = QuestionRepo(session)
        self.sv_repo = StudyVersionRepo(session)

    async def _assert_draft(self, study_id: UUID, version_no: int) -> StudyVersion:
        sv = await self.sv_repo.get_by_study_and_no(study_id, version_no)
        if not sv:
            raise NotFound("StudyVersion", f"{study_id}/v{version_no}")
        if sv.status != "draft":
            raise LockedResource(f"Study version {version_no} is {sv.status} — cannot modify")
        return sv

    async def list_questions(self, study_id: UUID, version_no: int) -> list[Question]:
        sv = await self.sv_repo.get_by_study_and_no(study_id, version_no)
        if not sv:
            raise NotFound("StudyVersion", f"{study_id}/v{version_no}")
        return await self.q_repo.list(sv.id)

    async def create_question(
        self,
        study_id: UUID,
        version_no: int,
        payload: QuestionCreate,
    ) -> Question:
        sv = await self._assert_draft(study_id, version_no)

        if payload.show_when is not None:
            cond_errors = validate_condition(payload.show_when)
            if cond_errors:
                raise Validation(errors=[{"path": "show_when", "code": "invalid", "message": e} for e in cond_errors])

        q = Question(
            id=uuid4(),
            study_version_id=sv.id,
            order_no=payload.order_no,
            type=payload.type,
            code=payload.code,
            prompt=payload.prompt,
            prompt_localized=payload.prompt_localized,
            config=payload.config,
            attribute_id=payload.attribute_id,
            per_sample=payload.per_sample,
            is_required=payload.is_required,
            show_when=payload.show_when,
            created_at=datetime.now(timezone.utc),
        )
        await self.q_repo.create(q)

        for opt in payload.options:
            qo = QuestionOption(
                id=uuid4(),
                question_id=q.id,
                order_no=opt.order_no,
                label=opt.label,
                label_localized=opt.label_localized,
                value=opt.value,
                attribute_id=opt.attribute_id,
            )
            q.options.append(qo)

        return q

    async def patch_question(
        self,
        study_id: UUID,
        version_no: int,
        question_id: UUID,
        payload: QuestionPatch,
    ) -> Question:
        await self._assert_draft(study_id, version_no)
        q = await self.q_repo.get(question_id)
        if not q:
            raise NotFound("Question", str(question_id))
        if payload.prompt is not None:
            q.prompt = payload.prompt
        if payload.prompt_localized is not None:
            q.prompt_localized = payload.prompt_localized
        if payload.config is not None:
            config_errors = validate_question_config(q.type, payload.config)
            if config_errors:
                raise Validation(errors=[{"path": "config", "code": "invalid", "message": e} for e in config_errors])
            q.config = payload.config
        if payload.per_sample is not None:
            q.per_sample = payload.per_sample
        if payload.is_required is not None:
            q.is_required = payload.is_required
        if payload.order_no is not None:
            q.order_no = payload.order_no
        if "show_when" in payload.model_fields_set:
            if payload.show_when is not None:
                cond_errors = validate_condition(payload.show_when)
                if cond_errors:
                    raise Validation(errors=[{"path": "show_when", "code": "invalid", "message": e} for e in cond_errors])
            q.show_when = payload.show_when
        return q

    async def delete_question(self, study_id: UUID, version_no: int, question_id: UUID) -> None:
        await self._assert_draft(study_id, version_no)
        q = await self.q_repo.get(question_id)
        if not q:
            raise NotFound("Question", str(question_id))
        await self.q_repo.delete(q)


class StudySampleService:
    def __init__(self, session: AsyncSession) -> None:
        self.ss_repo = StudySampleRepo(session)
        self.sv_repo = StudyVersionRepo(session)

    async def _assert_draft(self, study_id: UUID, version_no: int) -> StudyVersion:
        sv = await self.sv_repo.get_by_study_and_no(study_id, version_no)
        if not sv:
            raise NotFound("StudyVersion", f"{study_id}/v{version_no}")
        if sv.status != "draft":
            raise LockedResource(f"Study version {version_no} is {sv.status} — cannot modify")
        return sv

    async def list(self, study_id: UUID, version_no: int) -> list[StudySample]:
        sv = await self.sv_repo.get_by_study_and_no(study_id, version_no)
        if not sv:
            raise NotFound("StudyVersion", f"{study_id}/v{version_no}")
        return await self.ss_repo.list(sv.id)

    async def add(self, study_id: UUID, version_no: int, payload: StudySampleCreate) -> StudySample:
        sv = await self._assert_draft(study_id, version_no)
        ss = StudySample(
            id=uuid4(),
            study_version_id=sv.id,
            sample_id=payload.sample_id,
            internal_code=payload.internal_code,
            default_blind_code=payload.default_blind_code,
            display_order=payload.display_order,
        )
        try:
            return await self.ss_repo.create(ss)
        except IntegrityError as e:
            pgcode = getattr(e.orig, "pgcode", None)
            if pgcode == "23503":
                raise NotFound("Sample", str(payload.sample_id))
            if pgcode == "23505":
                raise Conflict("Sample or internal code already added to this study version.")
            raise

    async def remove(self, study_id: UUID, version_no: int, sample_id: UUID) -> None:
        sv = await self._assert_draft(study_id, version_no)
        ss = await self.ss_repo.get(sample_id)
        if not ss or ss.study_version_id != sv.id:
            raise NotFound("StudySample", str(sample_id))
        await self.ss_repo.delete(ss)


class DesignMatrixService:
    def __init__(self, session: AsyncSession) -> None:
        self.dm_repo = DesignMatrixRepo(session)
        self.ss_repo = StudySampleRepo(session)
        self.sv_repo = StudyVersionRepo(session)

    async def _assert_draft(self, study_id: UUID, version_no: int) -> StudyVersion:
        sv = await self.sv_repo.get_by_study_and_no(study_id, version_no)
        if not sv:
            raise NotFound("StudyVersion", f"{study_id}/v{version_no}")
        if sv.status != "draft":
            raise LockedResource(f"Study version {version_no} is {sv.status} — cannot modify")
        return sv

    async def list(self, study_id: UUID, version_no: int) -> list[DesignMatrix]:
        sv = await self.sv_repo.get_by_study_and_no(study_id, version_no)
        if not sv:
            raise NotFound("StudyVersion")
        return await self.dm_repo.list(sv.id)

    async def generate(
        self,
        study_id: UUID,
        version_no: int,
        payload: DesignMatrixCreate,
    ) -> DesignMatrix:
        sv = await self._assert_draft(study_id, version_no)

        _DISC_TYPES = {"triangle", "duo_trio", "tetrad", "two_afc", "three_afc", "paired_comparison"}
        if payload.design_type in _DISC_TYPES:
            study_samples = await self.ss_repo.list(sv.id)
            if len(study_samples) < 2:
                raise Validation(errors=[{"path": "study_samples", "code": "too_few",
                                          "message": f"{payload.design_type} needs at least 2 study samples"}])
            sample_ids = [str(ss.id) for ss in study_samples[:2]]

            if payload.design_type == "triangle":
                result = generate_triangle_matrix(
                    n_panelists=payload.n_panelists,
                    sample_pair=sample_ids,
                    random_seed=payload.random_seed,
                )
            elif payload.design_type == "duo_trio":
                balanced = payload.parameters.get("balanced", True)
                result = generate_duo_trio_matrix(
                    n_panelists=payload.n_panelists,
                    sample_pair=sample_ids,
                    balanced=balanced,
                    random_seed=payload.random_seed,
                )
            elif payload.design_type == "tetrad":
                result = generate_tetrad_matrix(
                    n_panelists=payload.n_panelists,
                    sample_pair=sample_ids,
                    random_seed=payload.random_seed,
                )
            elif payload.design_type == "two_afc":
                result = generate_two_afc_matrix(
                    n_panelists=payload.n_panelists,
                    sample_pair=sample_ids,
                    random_seed=payload.random_seed,
                )
            elif payload.design_type == "three_afc":
                result = generate_three_afc_matrix(
                    n_panelists=payload.n_panelists,
                    sample_pair=sample_ids,
                    random_seed=payload.random_seed,
                )
            elif payload.design_type == "paired_comparison":
                result = generate_paired_comparison_matrix(
                    n_panelists=payload.n_panelists,
                    sample_pair=sample_ids,
                    random_seed=payload.random_seed,
                )

            dm = DesignMatrix(
                id=uuid4(),
                study_version_id=sv.id,
                design_type=payload.design_type,
                parameters=result["parameters"],
                assignment_table=result["assignment_table"],
                generated_at=datetime.now(timezone.utc),
            )
        elif payload.design_type in {"williams", "complete_block", "balanced_incomplete_block", "random"}:
            study_samples = await self.ss_repo.list(sv.id)
            if len(study_samples) < 2:
                raise Validation(errors=[{"path": "study_samples", "code": "too_few",
                                          "message": "QDA design needs at least 2 study samples"}])
            all_sample_ids = [str(ss.id) for ss in study_samples]

            if payload.design_type == "complete_block":
                result = generate_complete_block_matrix(
                    n_panelists=payload.n_panelists,
                    sample_ids=all_sample_ids,
                    random_seed=payload.random_seed,
                )
            elif payload.design_type == "williams":
                result = generate_williams_matrix(
                    n_panelists=payload.n_panelists,
                    sample_ids=all_sample_ids,
                    random_seed=payload.random_seed,
                )
            elif payload.design_type == "balanced_incomplete_block":
                n_per = payload.parameters.get("n_per_session")
                if not n_per or not isinstance(n_per, int) or n_per < 2:
                    raise Validation(errors=[{"path": "parameters.n_per_session", "code": "required",
                                              "message": "n_per_session (integer ≥ 2) is required for BIB design"}])
                try:
                    result = generate_bibd_matrix(
                        n_panelists=payload.n_panelists,
                        sample_ids=all_sample_ids,
                        n_per_session=n_per,
                        random_seed=payload.random_seed,
                    )
                except ValueError as exc:
                    raise Validation(errors=[{"path": "parameters.n_per_session", "code": "invalid",
                                              "message": str(exc)}]) from exc
            elif payload.design_type == "random":
                result = generate_random_qda_matrix(
                    n_panelists=payload.n_panelists,
                    sample_ids=all_sample_ids,
                    random_seed=payload.random_seed,
                )

            dm = DesignMatrix(
                id=uuid4(),
                study_version_id=sv.id,
                design_type=payload.design_type,
                parameters=result["parameters"],
                assignment_table=result["assignment_table"],
                generated_at=datetime.now(timezone.utc),
            )
        else:
            raise Validation(errors=[{"path": "design_type", "code": "unsupported",
                                      "message": f"Design type '{payload.design_type}' not supported"}])

        return await self.dm_repo.create(dm)


class DeploymentService:
    def __init__(self, session: AsyncSession) -> None:
        self.dep_repo = DeploymentRepo(session)
        self.sv_repo = StudyVersionRepo(session)

    async def list_for_version(self, study_id: UUID, version_no: int) -> list[Deployment]:
        sv = await self.sv_repo.get_by_study_and_no(study_id, version_no)
        if not sv:
            raise NotFound("StudyVersion", f"{study_id}/v{version_no}")
        return await self.dep_repo.list_by_version(sv.id)

    async def create(
        self,
        study_id: UUID,
        version_no: int,
        payload: DeploymentCreate,
        created_by: UUID,
    ) -> Deployment:
        sv = await self.sv_repo.get_by_study_and_no(study_id, version_no)
        if not sv:
            raise NotFound("StudyVersion", f"{study_id}/v{version_no}")
        if sv.status != "locked":
            raise Conflict("Can only deploy a locked version")

        existing = await self.dep_repo.list_by_version(sv.id)
        if any(d.mode == payload.mode and d.status != "closed" for d in existing):
            raise Conflict(
                f"An active '{payload.mode}' deployment already exists for this version — close it first"
            )

        screener = (payload.config or {}).get("screener")
        if screener is not None:
            scr_errors = validate_screener_config(screener)
            if scr_errors:
                raise Validation(errors=[{"path": "config.screener", "code": "invalid", "message": e} for e in scr_errors])

        token = secrets.token_hex(16)
        dep = Deployment(
            id=uuid4(),
            study_version_id=sv.id,
            name=payload.name,
            mode=payload.mode,
            opens_at=payload.opens_at,
            closes_at=payload.closes_at,
            target_n=payload.target_n,
            access_token=token,
            config=payload.config,
            created_by=created_by,
            created_at=datetime.now(timezone.utc),
        )
        return await self.dep_repo.create(dep)

    async def open(self, deployment_id: UUID, closes_at: datetime | None = None) -> Deployment:
        dep = await self.dep_repo.get(deployment_id)
        if not dep:
            raise NotFound("Deployment", str(deployment_id))
        if dep.status not in ("scheduled", "closed"):
            raise Conflict(f"Deployment is {dep.status}, cannot open")

        now = datetime.now(timezone.utc)
        if closes_at is not None:
            if closes_at <= now:
                raise Conflict("closes_at must be in the future")
            dep.closes_at = closes_at
        elif dep.closes_at <= now:
            raise Conflict("Deployment's closing time has already passed — provide a new closes_at to reopen it")

        dep.status = "open"
        return dep

    async def close(self, deployment_id: UUID) -> Deployment:
        dep = await self.dep_repo.get(deployment_id)
        if not dep:
            raise NotFound("Deployment", str(deployment_id))
        dep.status = "closed"
        return dep

    async def delete(self, deployment_id: UUID) -> None:
        dep = await self.dep_repo.get(deployment_id)
        if not dep:
            raise NotFound("Deployment", str(deployment_id))
        if await self.dep_repo.count_sessions(deployment_id) > 0:
            raise Conflict("Deployment has sessions and cannot be deleted")
        await self.dep_repo.delete(dep)
