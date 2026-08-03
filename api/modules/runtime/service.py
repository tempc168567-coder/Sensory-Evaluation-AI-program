"""Runtime service: session lifecycle, serving delivery, response submission."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import get_settings
from api.core.errors import Conflict, Forbidden, NotFound, Validation

from .models import Response, ResponseValue, Session, Serving, SessionPlan
from .schemas import ResponseSubmit, SessionStartRequest
from .screener import eval_condition, extract_scalar


_SESSION_TOKEN_PREFIX = "session_token:"


class RuntimeService:
    def __init__(self, db: AsyncSession, redis: Redis) -> None:
        self.db = db
        self.redis = redis

    # ------------------------------------------------------------------
    # Session start
    # ------------------------------------------------------------------

    async def start_session(
        self,
        deployment_token: str,
        panelist_id: UUID,
        payload: SessionStartRequest,
        user_agent: str | None,
        ip: str | None,
    ) -> dict[str, Any]:
        # 1. Validate deployment token
        dep_row = await self.db.execute(
            text("SELECT id, study_version_id, status, closes_at FROM deployments WHERE access_token = :t"),
            {"t": deployment_token},
        )
        dep = dep_row.mappings().first()
        if not dep:
            raise Forbidden("Invalid deployment token")
        if dep["status"] != "open":
            from fastapi import HTTPException
            raise HTTPException(status_code=410, detail="Deployment is closed")
        if dep["closes_at"] < datetime.now(timezone.utc):
            raise HTTPException(status_code=410, detail="Deployment window has expired")

        deployment_id = dep["id"]
        study_version_id = dep["study_version_id"]

        # 2. Validate panelist exists
        pan_row = await self.db.execute(
            text("SELECT id, organization_id FROM panelists WHERE id = :pid AND deleted_at IS NULL"),
            {"pid": str(panelist_id)},
        )
        panelist = pan_row.mappings().first()
        if not panelist:
            raise NotFound("Panelist", str(panelist_id))

        org_id = panelist["organization_id"]

        # 3. Find session_plan slot from design_matrix (if exists)
        session_plan_id = await self._get_or_create_session_plan(
            deployment_id=deployment_id,
            panelist_id=panelist_id,
        )

        # 4. Create session row
        ip_hash = hashlib.sha256(ip.encode()).hexdigest()[:16] if ip else None
        session = Session(
            id=uuid4(),
            deployment_id=deployment_id,
            panelist_id=panelist_id,
            session_plan_id=session_plan_id,
            status="in_progress",
            started_at=datetime.now(timezone.utc),
            user_agent=user_agent,
            ip_hash=ip_hash,
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(session)
        await self.db.flush()

        # 5. Issue session token → Redis
        settings = get_settings()
        token = secrets.token_hex(32)
        ttl = settings.session_token_ttl_seconds
        await self.redis.setex(
            f"{_SESSION_TOKEN_PREFIX}{token}",
            ttl,
            f"{session.id}:{panelist_id}:{deployment_id}:{org_id}",
        )
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)

        # 6. Build questionnaire payload
        questionnaire = await self._build_questionnaire(study_version_id, session_plan_id, payload.locale)

        return {
            "session_id": session.id,
            "session_token": token,
            "expires_at": expires_at,
            "questionnaire": questionnaire,
        }

    async def _get_or_create_session_plan(
        self,
        deployment_id: UUID,
        panelist_id: UUID,
    ) -> UUID | None:
        """Return existing session_plan for this panelist, or create one from the design matrix."""
        row = await self.db.execute(
            text("SELECT id FROM session_plans WHERE deployment_id = :d AND panelist_id = :p AND session_no = 1"),
            {"d": str(deployment_id), "p": str(panelist_id)},
        )
        existing = row.mappings().first()
        if existing:
            return existing["id"]

        # Look up the design matrix for this deployment's study version
        dm_row = await self.db.execute(
            text(
                "SELECT dm.id, dm.assignment_table "
                "FROM design_matrices dm "
                "JOIN deployments dep ON dep.study_version_id = dm.study_version_id "
                "WHERE dep.id = :dep_id "
                "ORDER BY dm.generated_at DESC LIMIT 1"
            ),
            {"dep_id": str(deployment_id)},
        )
        dm = dm_row.mappings().first()
        if not dm:
            return None  # no design matrix → free-form session, no servings

        assignment_table: list[dict] = dm["assignment_table"]

        # Find the next unassigned slot (slot_no not yet used in session_plans for this deployment)
        taken_row = await self.db.execute(
            text("SELECT slot_no FROM session_plans WHERE deployment_id = :d AND slot_no IS NOT NULL"),
            {"d": str(deployment_id)},
        )
        taken_slots = {r["slot_no"] for r in taken_row.mappings()}

        next_slot: dict | None = None
        for entry in assignment_table:
            if entry["slot"] not in taken_slots:
                next_slot = entry
                break

        if next_slot is None:
            return None  # all slots exhausted

        odd_pos = next_slot.get("odd_position")
        correct_blind_code = str(next_slot["blind_codes"][odd_pos - 1]) if odd_pos else None

        sp = SessionPlan(
            id=uuid4(),
            design_matrix_id=UUID(str(dm["id"])),
            deployment_id=deployment_id,
            panelist_id=panelist_id,
            session_no=1,
            slot_no=next_slot["slot"],
            correct_blind_code=correct_blind_code,
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(sp)
        await self.db.flush()

        for i, (sample_id, blind_code) in enumerate(
            zip(next_slot["sample_ids"], next_slot["blind_codes"]), start=1
        ):
            serving = Serving(
                id=uuid4(),
                session_plan_id=sp.id,
                study_sample_id=UUID(str(sample_id)),
                position=i,
                blind_code=str(blind_code),
            )
            self.db.add(serving)

        await self.db.flush()
        return sp.id

    async def _build_questionnaire(
        self,
        study_version_id: UUID,
        session_plan_id: UUID | None,
        locale: str = "en",
    ) -> dict[str, Any]:
        """Load questions, their options, and servings for this session."""
        q_rows = await self.db.execute(
            text(
                "SELECT id, order_no, type, code, prompt, prompt_localized, config, attribute_id, per_sample, is_required, show_when "
                "FROM questions WHERE study_version_id = :v ORDER BY order_no"
            ),
            {"v": str(study_version_id)},
        )
        questions = [dict(r) for r in q_rows.mappings()]

        # Load options for all questions (used by CATA, category, jar, rata, etc.)
        opt_rows = await self.db.execute(
            text(
                "SELECT question_id, id, order_no, label, label_localized, value, attribute_id "
                "FROM question_options "
                "WHERE question_id IN (SELECT id FROM questions WHERE study_version_id = :v) "
                "ORDER BY order_no"
            ),
            {"v": str(study_version_id)},
        )
        options_by_q: dict[str, list[dict]] = {}
        for opt in opt_rows.mappings():
            qid = str(opt["question_id"])
            label_localized: dict = opt["label_localized"] or {}
            options_by_q.setdefault(qid, []).append({
                "id": str(opt["id"]),
                "order_no": opt["order_no"],
                "label": label_localized.get(locale) or opt["label"],
                "value": opt["value"],
                "attribute_id": str(opt["attribute_id"]) if opt["attribute_id"] else None,
            })

        for q in questions:
            prompt_localized: dict = q.get("prompt_localized") or {}
            if locale and locale in prompt_localized:
                q["prompt"] = prompt_localized[locale]
            q["options"] = options_by_q.get(str(q["id"]), [])
            if q.get("attribute_id"):
                q["attribute_id"] = str(q["attribute_id"])

        servings: list[dict] = []
        if session_plan_id:
            s_rows = await self.db.execute(
                text(
                    "SELECT s.id, s.position, s.blind_code, s.study_sample_id "
                    "FROM servings s WHERE s.session_plan_id = :sp ORDER BY s.position"
                ),
                {"sp": str(session_plan_id)},
            )
            servings = [dict(r) for r in s_rows.mappings()]

        return {"questions": questions, "servings": servings}

    # ------------------------------------------------------------------
    # Response submission
    # ------------------------------------------------------------------

    async def validate_token(self, token: str) -> dict[str, str]:
        raw = await self.redis.get(f"{_SESSION_TOKEN_PREFIX}{token}")
        if not raw:
            raise Forbidden("Invalid or expired session token")
        parts = raw.decode().split(":")
        return {
            "session_id": parts[0],
            "panelist_id": parts[1],
            "deployment_id": parts[2],
            "org_id": parts[3],
        }

    async def submit_response(
        self,
        session_id: UUID,
        payload: ResponseSubmit,
        token_ctx: dict[str, str],
    ) -> dict[str, Any]:
        if str(session_id) != token_ctx["session_id"]:
            raise Forbidden("Session token does not match session_id")

        # Validate session is in_progress
        sess_row = await self.db.execute(
            text("SELECT status, session_plan_id FROM sessions WHERE id = :id"),
            {"id": str(session_id)},
        )
        sess = sess_row.mappings().first()
        if not sess:
            raise NotFound("Session", str(session_id))
        if sess["status"] != "in_progress":
            raise Conflict(f"Session is {sess['status']}")

        # Validate serving blind_code if serving_id given
        if payload.serving_id:
            srv_row = await self.db.execute(
                text(
                    "SELECT s.id FROM servings s "
                    "JOIN session_plans sp ON sp.id = s.session_plan_id "
                    "JOIN sessions se ON se.session_plan_id = sp.id "
                    "WHERE s.id = :srv AND se.id = :sid"
                ),
                {"srv": str(payload.serving_id), "sid": str(session_id)},
            )
            if not srv_row.first():
                raise Validation(errors=[{"path": "serving_id", "code": "not_found", "message": "serving does not belong to this session"}])

        responded_at = payload.responded_at or datetime.now(timezone.utc)
        response = Response(
            id=uuid4(),
            session_id=session_id,
            question_id=payload.question_id,
            serving_id=payload.serving_id,
            responded_at=responded_at,
            duration_ms=payload.duration_ms,
        )
        self.db.add(response)
        await self.db.flush()

        for v in payload.values:
            rv = ResponseValue(
                id=uuid4(),
                response_id=response.id,
                attribute_id=v.attribute_id,
                option_id=v.option_id,
                value_type=v.value_type,
                numeric_value=v.numeric_value,
                integer_value=v.integer_value,
                text_value=v.text_value,
                bool_value=v.bool_value,
                json_value=v.json_value,
            )
            self.db.add(rv)

        await self.db.flush()

        # Screener: answering may disqualify the session or fill a quota
        session_status = await self._apply_screener(
            session_id=session_id,
            deployment_id=UUID(token_ctx["deployment_id"]),
            token=token_ctx.get("_token"),
        )
        return {"response_id": response.id, "session_status": session_status}

    # ------------------------------------------------------------------
    # Screener / quota engine
    # ------------------------------------------------------------------

    async def _apply_screener(
        self,
        session_id: UUID,
        deployment_id: UUID,
        token: str | None,
    ) -> str:
        """Evaluate deployment screener rules against this session's answers.

        Returns the resulting session status: 'in_progress', 'screened_out'
        or 'quota_full'. Terminal statuses also revoke the session token.
        """
        dep_row = await self.db.execute(
            text("SELECT config FROM deployments WHERE id = :d"),
            {"d": str(deployment_id)},
        )
        dep = dep_row.mappings().first()
        screener = ((dep["config"] if dep else None) or {}).get("screener")
        if not screener:
            return "in_progress"

        answers = await self._load_answers_by_code(session_id)

        disqualify = screener.get("disqualify_when")
        if disqualify and eval_condition(disqualify, answers):
            await self._terminate_session(session_id, "screened_out", "screener_disqualified", token)
            return "screened_out"

        for quota in screener.get("quotas") or []:
            if not eval_condition(quota["when"], answers):
                continue
            # Serialize concurrent claims on the same quota cell
            await self.db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
                {"key": f"{deployment_id}:{quota['name']}"},
            )
            await self.db.execute(
                text(
                    "INSERT INTO quota_claims (deployment_id, quota_name, session_id) "
                    "VALUES (:d, :q, :s) ON CONFLICT DO NOTHING"
                ),
                {"d": str(deployment_id), "q": quota["name"], "s": str(session_id)},
            )
            cnt_row = await self.db.execute(
                text(
                    "SELECT COUNT(*) AS n, "
                    "  BOOL_OR(session_id = :s) AS mine "
                    "FROM quota_claims WHERE deployment_id = :d AND quota_name = :q"
                ),
                {"d": str(deployment_id), "q": quota["name"], "s": str(session_id)},
            )
            cnt = cnt_row.mappings().first()
            if int(cnt["n"]) > int(quota["limit"]):
                # Over quota — release this session's claim and terminate
                await self.db.execute(
                    text(
                        "DELETE FROM quota_claims "
                        "WHERE deployment_id = :d AND quota_name = :q AND session_id = :s"
                    ),
                    {"d": str(deployment_id), "q": quota["name"], "s": str(session_id)},
                )
                await self._terminate_session(
                    session_id, "quota_full", f"quota_full:{quota['name']}", token
                )
                return "quota_full"

        return "in_progress"

    async def _load_answers_by_code(self, session_id: UUID) -> dict[str, Any]:
        """Scalar answer per question code for this session (first value wins)."""
        rows = await self.db.execute(
            text(
                "SELECT q.code, rv.text_value, rv.numeric_value, rv.integer_value, rv.bool_value "
                "FROM responses r "
                "JOIN questions q ON q.id = r.question_id "
                "JOIN response_values rv ON rv.response_id = r.id "
                "WHERE r.session_id = :sid AND q.code IS NOT NULL "
                "ORDER BY r.responded_at, rv.id"
            ),
            {"sid": str(session_id)},
        )
        answers: dict[str, Any] = {}
        for row in rows.mappings():
            code = str(row["code"])
            if code in answers:
                continue
            scalar = extract_scalar(dict(row))
            if scalar is not None:
                answers[code] = scalar
        return answers

    async def _terminate_session(
        self,
        session_id: UUID,
        status: str,
        reason: str,
        token: str | None,
    ) -> None:
        await self.db.execute(
            text(
                "UPDATE sessions SET status = CAST(:st AS session_status), "
                "invalidation_reason = :reason, completed_at = :now WHERE id = :sid"
            ),
            {"st": status, "reason": reason, "now": datetime.now(timezone.utc), "sid": str(session_id)},
        )
        if token:
            await self.redis.delete(f"{_SESSION_TOKEN_PREFIX}{token}")

    async def complete_session(self, session_id: UUID, token_ctx: dict[str, str]) -> None:
        if str(session_id) != token_ctx["session_id"]:
            raise Forbidden("Session token does not match session_id")

        sess = await self.db.get(Session, session_id)
        if not sess:
            raise NotFound("Session", str(session_id))
        if sess.status not in ("in_progress", "not_started"):
            raise Conflict(f"Session is {sess.status}")
        sess.status = "completed"
        sess.completed_at = datetime.now(timezone.utc)
        await self.db.flush()

        # Revoke session token
        token = token_ctx.get("_token")
        if token:
            await self.redis.delete(f"{_SESSION_TOKEN_PREFIX}{token}")
