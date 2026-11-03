"""RQ job functions for analytics. Each function is enqueued and runs in the worker process."""
import asyncio
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text

from api.core.db import system_session
from api.core.logging import configure_logging, get_logger

from .methods.anova import oneway_anova
from .methods.binomial import binomial_discrimination, dprime_thurstonian
from .methods.bradley_terry import bradley_terry_model
from .methods.cata import cochran_q_test, correspondence_analysis
from .methods.dfc import dfc_analysis
from .methods.friedman import friedman_rank_test
from .methods.jar import jar_penalty_analysis
from .methods.mfa import multiple_factor_analysis
from .methods.mixed_anova import repeated_measures_anova
from .methods.pca import run_pca
from .methods.preference_mapping import preference_mapping
from .methods.tcata import tcata_citation_curves
from .methods.tds import tds_dominance_curves
from .methods.text_frequency import text_frequency
from .methods.ti import ti_parameters
from .models import Analysis


def run_analysis(analysis_id: str) -> None:
    """RQ entry point — wraps async execution."""
    configure_logging()
    asyncio.run(_run_analysis_async(UUID(analysis_id)))


async def _run_analysis_async(analysis_id: UUID) -> None:
    log = get_logger("analytics.job")
    log.info("analysis_started", analysis_id=str(analysis_id))

    async with system_session() as db:
        analysis = await db.get(Analysis, analysis_id)
        if not analysis:
            log.error("analysis_not_found", analysis_id=str(analysis_id))
            return

        analysis.status = "running"
        analysis.started_at = datetime.now(UTC)
        await db.flush()

        try:
            result = await _dispatch(
                analysis.method,
                dict(analysis.parameters),
                str(analysis.deployment_id) if analysis.deployment_id else None,
                db,
            )
            analysis.status = "completed"
            analysis.progress = 1.0
            analysis.result = result
            analysis.completed_at = datetime.now(UTC)
            await db.flush()
            log.info("analysis_completed", analysis_id=str(analysis_id), method=analysis.method)

            # In-app notification for the submitting user
            from uuid import uuid4 as _uuid4
            _now = datetime.now(UTC)
            await db.execute(
                text(
                    "INSERT INTO notifications "
                    "(id, user_id, channel, subject, body, related_type, related_id, "
                    " scheduled_for, sent_at, delivery_meta) "
                    "VALUES (:id, :uid, 'in_app', :sub, :body, 'analysis', :rid, "
                    "        :now, :now, '{}'::jsonb)"
                ),
                {
                    "id": str(_uuid4()),
                    "uid": str(analysis.created_by),
                    "sub": "Analysis complete",
                    "body": f"{analysis.method} completed successfully.",
                    "rid": str(analysis.id),
                    "now": _now,
                },
            )
            await db.flush()
        except Exception as exc:
            log.exception("analysis_failed", analysis_id=str(analysis_id))
            analysis.status = "failed"
            analysis.error_detail = str(exc)
            await db.flush()


async def _dispatch(
    method: str,
    parameters: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    if method == "binomial_discrimination":
        return await _run_binomial(parameters, deployment_id, db)
    if method == "dprime_thurstonian":
        return await _run_dprime(parameters, deployment_id, db)
    if method == "descriptive_stats":
        return await _run_descriptive_stats(parameters, deployment_id, db)
    if method == "anova_oneway":
        return await _run_anova_oneway(parameters, deployment_id, db)
    if method == "cata_cochran":
        return await _run_cata_cochran(parameters, deployment_id, db)
    if method == "correspondence_analysis":
        return await _run_correspondence_analysis(parameters, deployment_id, db)
    if method == "jar_penalty":
        return await _run_jar_penalty(parameters, deployment_id, db)
    if method == "anova_mixed":
        return await _run_anova_mixed(parameters, deployment_id, db)
    if method == "spider_plot":
        return await _run_spider_plot(parameters, deployment_id, db)
    if method == "pca":
        return await _run_pca(parameters, deployment_id, db)
    if method == "tds_dominance_curves":
        return await _run_tds(parameters, deployment_id, db)
    if method == "tcata_curves":
        return await _run_tcata(parameters, deployment_id, db)
    if method == "dfc":
        return await _run_dfc(parameters, deployment_id, db)
    if method == "ti_parameters":
        return await _run_ti(parameters, deployment_id, db)
    if method == "friedman_rank":
        return await _run_friedman_rank(parameters, deployment_id, db)
    if method == "bradley_terry":
        return await _run_bradley_terry(parameters, deployment_id, db)
    if method == "preference_mapping":
        return await _run_preference_mapping(parameters, deployment_id, db)
    if method == "mfa":
        return await _run_mfa(parameters, deployment_id, db)
    if method == "text_frequency":
        return await _run_text_frequency(parameters, deployment_id, db)
    raise ValueError(f"Method '{method}' not implemented")


async def _run_binomial(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Count correct discrimination responses for any test type.

    For text-answer tests (triangle, duo_trio, two_afc, three_afc):
      compares rv.text_value against session_plans.correct_blind_code.

    For tetrad (json-answer):
      compares the panelist's grouping against group_a_codes / group_b_codes
      stored in the design matrix assignment_table via session_plans.

    Parameters:
      question_code: str          — question to score
      test_type: str              — triangle | duo_trio | tetrad | two_afc | three_afc
      chance_level: float | None  — override chance (default from test_type)
    """
    question_code = params.get("question_code")
    test_type = params.get("test_type", "triangle")
    alpha = float(params.get("alpha", 0.05))

    _DEFAULT_CHANCE: dict[str, float] = {
        "triangle": 1 / 3, "duo_trio": 1 / 2, "tetrad": 1 / 3,
        "two_afc": 1 / 2, "three_afc": 1 / 3,
    }
    chance = float(params.get("chance_level") or _DEFAULT_CHANCE.get(test_type, 1 / 3))

    bind_params: dict[str, Any] = {}
    dep_clause = ""
    q_clause = ""

    if deployment_id:
        dep_clause = "AND s.deployment_id = :dep_id"
        bind_params["dep_id"] = deployment_id
    if question_code:
        q_clause = "AND q.code = :qc"
        bind_params["qc"] = question_code

    if test_type == "tetrad":
        # Tetrad: json response — score via assignment_table group codes
        rows = await db.execute(
            text(
                f"SELECT rv.json_value, dm_row.assignment "
                f"FROM response_values rv "
                f"JOIN responses r ON r.id = rv.response_id "
                f"JOIN sessions s ON s.id = r.session_id "
                f"JOIN questions q ON q.id = r.question_id "
                f"JOIN session_plans sp ON sp.id = s.session_plan_id "
                f"JOIN design_matrices dm ON dm.id = sp.design_matrix_id, "
                f"LATERAL ( "
                f"  SELECT elem AS assignment "
                f"  FROM jsonb_array_elements(dm.assignment_table) elem "
                f"  WHERE (elem->>'slot')::int = sp.slot_no "
                f"  LIMIT 1 "
                f") dm_row "
                f"WHERE rv.value_type = 'json' "
                f"{dep_clause} {q_clause}"
            ),
            bind_params,
        )
        responses = rows.mappings().all()
        n_total = len(responses)
        n_correct = 0
        for row in responses:
            try:
                import json as _json
                grouping = row["json_value"] if isinstance(row["json_value"], dict) else _json.loads(row["json_value"])
                assignment = row["assignment"] if isinstance(row["assignment"], dict) else _json.loads(row["assignment"])
                group_a: set[str] = set(assignment.get("group_a_codes") or [])
                group_b: set[str] = set(assignment.get("group_b_codes") or [])
                g1: set[str] = {str(c) for c in (grouping.get("group1") or [])}
                g2: set[str] = {str(c) for c in (grouping.get("group2") or [])}
                # Correct if g1⊆A∧g2⊆B or g1⊆B∧g2⊆A
                if (g1 <= group_a and g2 <= group_b) or (g1 <= group_b and g2 <= group_a):
                    n_correct += 1
            except Exception:
                pass
    else:
        # Text-answer tests: compare blind code against correct_blind_code
        rows = await db.execute(
            text(
                f"SELECT rv.text_value, sp.correct_blind_code "
                f"FROM response_values rv "
                f"JOIN responses r ON r.id = rv.response_id "
                f"JOIN sessions s ON s.id = r.session_id "
                f"JOIN questions q ON q.id = r.question_id "
                f"LEFT JOIN session_plans sp ON sp.id = s.session_plan_id "
                f"WHERE rv.value_type = 'text' "
                f"{dep_clause} {q_clause}"
            ),
            bind_params,
        )
        responses = rows.mappings().all()
        n_total = len(responses)
        n_correct = sum(
            1 for r in responses
            if r["correct_blind_code"] is not None
            and r["text_value"] is not None
            and r["text_value"].strip() == r["correct_blind_code"].strip()
        )

    return binomial_discrimination(n_correct, n_total, chance_level=chance, alpha=alpha)


async def _run_dprime(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """Compute Thurstonian d' — reuses binomial scoring, then converts to d'."""
    # Reuse binomial for the n_correct/n_total counting (handles both text and tetrad)
    binomial_result = await _run_binomial(params, deployment_id, db)
    test_type = params.get("test_type", "triangle")
    alpha = float(params.get("alpha", 0.05))
    return dprime_thurstonian(
        binomial_result["n_correct"],
        binomial_result["n_total"],
        test_type=test_type,
        alpha=alpha,
    )


async def _run_descriptive_stats(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    where_clauses = ["value_type = 'numeric' OR value_type = 'integer'"]
    bind_params: dict[str, Any] = {}
    if deployment_id:
        where_clauses.append("deployment_id = :dep_id")
        bind_params["dep_id"] = deployment_id

    where_sql = "WHERE " + " AND ".join(where_clauses)
    rows = await db.execute(
        text(
            f"SELECT question_code, sample_internal_code, "
            f"  AVG(COALESCE(numeric_value, integer_value)) AS mean, "
            f"  STDDEV(COALESCE(numeric_value, integer_value)) AS sd, "
            f"  COUNT(*) AS n "
            f"FROM v_responses_flat {where_sql} "
            f"GROUP BY question_code, sample_internal_code "
            f"ORDER BY question_code, sample_internal_code"
        ),
        bind_params,
    )
    tables = [
        {
            "question_code": r["question_code"],
            "sample_internal_code": r["sample_internal_code"],
            "mean": round(float(r["mean"]), 4) if r["mean"] is not None else None,
            "sd": round(float(r["sd"]), 4) if r["sd"] is not None else None,
            "n": int(r["n"]),
        }
        for r in rows.mappings()
    ]
    return {"method": "descriptive_stats", "tables": tables}


async def _run_anova_oneway(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    One-way ANOVA of integer/numeric ratings across samples.

    Expected parameters:
      question_code: str  (hedonic_9pt or numeric question code)
      alpha: float        (default 0.05)
    """
    question_code = params.get("question_code")
    alpha = float(params.get("alpha", 0.05))

    where_clauses = ["(value_type = 'integer' OR value_type = 'numeric')"]
    bind_params: dict[str, Any] = {}

    if deployment_id:
        where_clauses.append("deployment_id = :dep_id")
        bind_params["dep_id"] = deployment_id
    if question_code:
        where_clauses.append("question_code = :qc")
        bind_params["qc"] = question_code

    where_sql = "WHERE " + " AND ".join(where_clauses)

    rows = await db.execute(
        text(
            f"SELECT sample_internal_code, "
            f"       COALESCE(integer_value, numeric_value::integer) AS score "
            f"FROM v_responses_flat "
            f"{where_sql} "
            f"AND sample_internal_code IS NOT NULL"
        ),
        bind_params,
    )
    data = rows.mappings().all()

    groups: dict[str, list[float]] = {}
    for row in data:
        code = str(row["sample_internal_code"])
        score = row["score"]
        if score is not None:
            groups.setdefault(code, []).append(float(score))

    if not groups:
        return {"error": "No integer/numeric responses found for this query"}

    return oneway_anova(groups, alpha=alpha)


# ── CATA shared data fetch ─────────────────────────────────────────────────────

async def _fetch_cata_data(
    question_code: str,
    deployment_id: str,
    db,
) -> dict[str, Any]:
    """
    Load binary check data for a CATA question.

    Returns dict with keys:
      options         list[dict]  — [{option_id, label}, ...]  ordered by order_no
      all_samples     list[str]   — sorted sample internal codes
      balanced_pans   list[str]   — panelist IDs who evaluated ALL samples
      checked_set     set[tuple]  — (panelist_id, sample_code, option_id) that were ticked
    """
    # All options for this question (ordered)
    opt_rows = await db.execute(
        text(
            "SELECT qo.id::text AS option_id, qo.label "
            "FROM question_options qo "
            "JOIN questions q ON q.id = qo.question_id "
            "JOIN study_versions sv ON sv.id = q.study_version_id "
            "JOIN deployments d ON d.study_version_id = sv.id "
            "WHERE q.code = :qc AND d.id = :dep_id "
            "ORDER BY qo.order_no"
        ),
        {"qc": question_code, "dep_id": deployment_id},
    )
    options = [dict(r) for r in opt_rows.mappings()]

    # All (panelist, sample) pairs that answered this question
    ps_rows = await db.execute(
        text(
            "SELECT DISTINCT s.panelist_id::text, sv2.internal_code AS sample_code "
            "FROM responses r "
            "JOIN questions q ON q.id = r.question_id "
            "JOIN sessions s ON s.id = r.session_id "
            "LEFT JOIN servings srv ON srv.id = r.serving_id "
            "LEFT JOIN study_samples sv2 ON sv2.id = srv.study_sample_id "
            "WHERE q.code = :qc AND s.deployment_id = :dep_id"
        ),
        {"qc": question_code, "dep_id": deployment_id},
    )
    ps_pairs = [(r["panelist_id"], r["sample_code"]) for r in ps_rows.mappings()]

    all_samples = sorted({s for _, s in ps_pairs if s is not None})

    # Balanced panelists: evaluated ALL samples
    pan_samples: dict[str, set[str]] = {}
    for p, s in ps_pairs:
        if s:
            pan_samples.setdefault(p, set()).add(s)
    balanced_pans = sorted(
        p for p, ss in pan_samples.items() if set(all_samples) <= ss
    )

    # Checked responses (bool_value = true)
    chk_rows = await db.execute(
        text(
            "SELECT s.panelist_id::text, sv2.internal_code AS sample_code, "
            "       rv.option_id::text "
            "FROM response_values rv "
            "JOIN responses r ON r.id = rv.response_id "
            "JOIN questions q ON q.id = r.question_id "
            "JOIN sessions s ON s.id = r.session_id "
            "LEFT JOIN servings srv ON srv.id = r.serving_id "
            "LEFT JOIN study_samples sv2 ON sv2.id = srv.study_sample_id "
            "WHERE rv.value_type = 'boolean' AND rv.bool_value = true "
            "AND q.code = :qc AND s.deployment_id = :dep_id"
        ),
        {"qc": question_code, "dep_id": deployment_id},
    )
    checked_set: set[tuple[str, str, str]] = set()
    for r in chk_rows.mappings():
        if r["sample_code"] and r["option_id"]:
            checked_set.add((r["panelist_id"], r["sample_code"], r["option_id"]))

    return {
        "options": options,
        "all_samples": all_samples,
        "balanced_pans": balanced_pans,
        "checked_set": checked_set,
    }


async def _run_cata_cochran(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Cochran's Q test for each CATA term across samples.

    Expected parameters:
      question_code: str
      alpha: float (default 0.05)
    """
    question_code = params.get("question_code")
    alpha = float(params.get("alpha", 0.05))

    if not question_code or not deployment_id:
        return {"error": "question_code and deployment_id are required"}

    data = await _fetch_cata_data(question_code, deployment_id, db)
    options = data["options"]
    all_samples = data["all_samples"]
    balanced_pans = data["balanced_pans"]
    checked_set = data["checked_set"]

    if not options:
        return {"error": "No options found for this CATA question"}
    if len(balanced_pans) < 2:
        return {"error": "Need ≥ 2 panelists who evaluated all samples"}
    if len(all_samples) < 2:
        return {"error": "Need ≥ 2 samples"}

    frequency_table: dict[str, dict[str, float]] = {}
    cochran_results: dict[str, Any] = {}

    for opt in options:
        opt_id = opt["option_id"]
        label = opt["label"]

        # Binary matrix: balanced_pans × all_samples
        matrix = [
            [1 if (p, s, opt_id) in checked_set else 0 for s in all_samples]
            for p in balanced_pans
        ]

        col_sums = [sum(row[j] for row in matrix) for j in range(len(all_samples))]
        n = len(balanced_pans)
        frequency_table[label] = {s: round(col_sums[j] / n, 3) for j, s in enumerate(all_samples)}
        cochran_results[label] = cochran_q_test(matrix, all_samples, alpha)

    return {
        "method": "cata_cochran",
        "question_code": question_code,
        "alpha": alpha,
        "n_panelists": len(balanced_pans),
        "n_samples": len(all_samples),
        "samples": all_samples,
        "terms": [opt["label"] for opt in options],
        "frequency_table": frequency_table,
        "cochran_q": cochran_results,
    }


async def _run_correspondence_analysis(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Correspondence analysis on a CATA frequency contingency table (samples × terms).

    Expected parameters:
      question_code: str
      n_components: int (default 2)
    """
    question_code = params.get("question_code")
    n_components = int(params.get("n_components", 2))

    if not question_code or not deployment_id:
        return {"error": "question_code and deployment_id are required"}

    data = await _fetch_cata_data(question_code, deployment_id, db)
    options = data["options"]
    all_samples = data["all_samples"]
    balanced_pans = data["balanced_pans"]
    checked_set = data["checked_set"]

    if not options or not balanced_pans or len(all_samples) < 2:
        return {"error": "Insufficient data for correspondence analysis"}

    # Build contingency table: {sample: {term: count}}
    contingency: dict[str, dict[str, float]] = {}
    for sample in all_samples:
        contingency[sample] = {}
        for opt in options:
            count = sum(
                1 for p in balanced_pans if (p, sample, opt["option_id"]) in checked_set
            )
            contingency[sample][opt["label"]] = float(count)

    return correspondence_analysis(contingency, n_components=n_components)


async def _run_jar_penalty(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    JAR penalty analysis: pairs each JAR response with the hedonic rating for the
    same session × serving, then computes mean liking drop per non-JAR category.

    Expected parameters:
      jar_question_code:     str   (question of type 'jar')
      hedonic_question_code: str   (question of type 'hedonic_9pt' or any integer scale)
      alpha:                 float (default 0.05)
    """
    jar_qc = params.get("jar_question_code")
    hedonic_qc = params.get("hedonic_question_code")
    alpha = float(params.get("alpha", 0.05))

    if not jar_qc or not hedonic_qc or not deployment_id:
        return {"error": "jar_question_code, hedonic_question_code, and deployment_id are required"}

    # Resolve JAR scale levels from the question config
    q_row = await db.execute(
        text(
            "SELECT q.config "
            "FROM questions q "
            "JOIN study_versions sv ON sv.id = q.study_version_id "
            "JOIN deployments d ON d.study_version_id = sv.id "
            "WHERE q.code = :qc AND d.id = :dep_id LIMIT 1"
        ),
        {"qc": jar_qc, "dep_id": deployment_id},
    )
    q = q_row.mappings().first()
    if not q:
        return {"error": f"JAR question '{jar_qc}' not found for this deployment"}

    jar_levels = int((q["config"] or {}).get("levels", 5))

    # Paired JAR + hedonic responses joined on (session_id, serving_id)
    rows = await db.execute(
        text(
            "SELECT sv2.internal_code        AS sample_code, "
            "       rv_jar.integer_value     AS jar_value, "
            "       rv_hed.integer_value     AS hedonic_value "
            "FROM responses r_jar "
            "JOIN response_values rv_jar ON rv_jar.response_id = r_jar.id "
            "JOIN questions q_jar        ON q_jar.id = r_jar.question_id "
            "JOIN sessions s             ON s.id = r_jar.session_id "
            "LEFT JOIN servings srv      ON srv.id = r_jar.serving_id "
            "LEFT JOIN study_samples sv2 ON sv2.id = srv.study_sample_id "
            "JOIN responses r_hed        ON r_hed.session_id = r_jar.session_id "
            "                           AND r_hed.serving_id = r_jar.serving_id "
            "JOIN response_values rv_hed ON rv_hed.response_id = r_hed.id "
            "JOIN questions q_hed        ON q_hed.id = r_hed.question_id "
            "WHERE q_jar.code  = :jar_qc "
            "AND   q_hed.code  = :hedonic_qc "
            "AND   rv_jar.value_type = 'integer' "
            "AND   rv_hed.value_type = 'integer' "
            "AND   s.deployment_id = :dep_id "
            "AND   sv2.internal_code IS NOT NULL"
        ),
        {"jar_qc": jar_qc, "hedonic_qc": hedonic_qc, "dep_id": deployment_id},
    )
    data = [dict(r) for r in rows.mappings()]

    if not data:
        return {
            "error": (
                "No paired JAR + hedonic responses found. "
                "Ensure both questions are per_sample=true and panelists completed both."
            )
        }

    return jar_penalty_analysis(data, jar_levels, alpha)


async def _run_anova_mixed(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Repeated-measures ANOVA for QDA / descriptive line_scale data.

    Expected parameters:
      question_code: str   (line_scale or numeric question code)
      attribute_id:  str   (optional — filter to one attribute when a question covers multiple)
      alpha:         float (default 0.05)
      correction:    bool  (Greenhouse-Geisser sphericity correction, default True)
    """
    question_code = params.get("question_code")
    attribute_id = params.get("attribute_id")
    alpha = float(params.get("alpha", 0.05))
    correction = bool(params.get("correction", True))

    where_clauses = ["(value_type = 'numeric' OR value_type = 'integer')"]
    bind_params: dict[str, Any] = {}

    if deployment_id:
        where_clauses.append("deployment_id = :dep_id")
        bind_params["dep_id"] = deployment_id
    if question_code:
        where_clauses.append("question_code = :qc")
        bind_params["qc"] = question_code
    if attribute_id:
        where_clauses.append("attribute_id = :attr_id")
        bind_params["attr_id"] = attribute_id

    where_sql = "WHERE " + " AND ".join(where_clauses)

    rows = await db.execute(
        text(
            f"SELECT panelist_id::text, sample_internal_code, "
            f"       COALESCE(numeric_value, integer_value::numeric) AS score "
            f"FROM v_responses_flat "
            f"{where_sql} "
            f"AND sample_internal_code IS NOT NULL "
            f"AND panelist_id IS NOT NULL"
        ),
        bind_params,
    )
    records = [
        {
            "panelist_id": r["panelist_id"],
            "sample_code": str(r["sample_internal_code"]),
            "score": r["score"],
        }
        for r in rows.mappings()
        if r["score"] is not None
    ]

    if not records:
        return {"error": "No numeric responses found for this query"}

    return repeated_measures_anova(records, alpha=alpha, correction=correction)


# ── Shared helper for biplot methods ──────────────────────────────────────────

async def _fetch_attribute_means(
    deployment_id: str,
    question_codes: list[str] | None,
    db,
) -> dict[str, Any]:
    """
    Aggregate mean scores per (sample, question_code) for spider / PCA methods.

    Returns {'matrix': {sample: {qc: mean}}, 'n_panelists': int}
    """
    clauses = [
        "deployment_id = :dep_id",
        "(value_type = 'numeric' OR value_type = 'integer')",
        "sample_internal_code IS NOT NULL",
        "question_code IS NOT NULL",
    ]
    bind: dict[str, Any] = {"dep_id": deployment_id}

    if question_codes:
        placeholders = ", ".join(f":qc{i}" for i in range(len(question_codes)))
        clauses.append(f"question_code IN ({placeholders})")
        for i, qc in enumerate(question_codes):
            bind[f"qc{i}"] = qc

    where_sql = "WHERE " + " AND ".join(clauses)

    rows = await db.execute(
        text(
            f"SELECT question_code, sample_internal_code, "
            f"       AVG(COALESCE(numeric_value, integer_value::numeric)) AS mean_score, "
            f"       COUNT(DISTINCT panelist_id) AS n_pans "
            f"FROM v_responses_flat "
            f"{where_sql} "
            f"GROUP BY question_code, sample_internal_code"
        ),
        bind,
    )
    data = [dict(r) for r in rows.mappings()]
    if not data:
        return {}

    matrix: dict[str, dict[str, float]] = {}
    n_panelists = 0
    for row in data:
        sample = str(row["sample_internal_code"])
        qc = str(row["question_code"])
        matrix.setdefault(sample, {})[qc] = float(row["mean_score"])
        n_panelists = max(n_panelists, int(row["n_pans"]))

    return {"matrix": matrix, "n_panelists": n_panelists}


async def _run_spider_plot(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Spider / radar plot: mean attribute scores per sample.

    Expected parameters:
      question_codes: list[str]  (attribute question codes; blank = all numeric)
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    question_codes: list[str] | None = params.get("question_codes") or None
    fetched = await _fetch_attribute_means(deployment_id, question_codes, db)
    if not fetched:
        return {"error": "No numeric responses found for this deployment"}

    matrix: dict[str, dict[str, float]] = fetched["matrix"]
    n_panelists: int = fetched["n_panelists"]

    samples = sorted(matrix.keys())
    attributes = sorted({a for row in matrix.values() for a in row})

    if len(samples) < 2:
        return {"error": "Need ≥ 2 samples"}
    if len(attributes) < 3:
        return {"error": "Need ≥ 3 attributes for a meaningful spider chart"}

    # Scale: use observed max across all means (with 10 % headroom)
    all_vals = [v for row in matrix.values() for v in row.values()]
    scale_max = round(max(all_vals) * 1.1, 1) if all_vals else 1.0
    scale_min = 0.0

    # Build clean data dict: fill missing (sample, attribute) with 0
    data: dict[str, dict[str, float]] = {
        s: {a: round(matrix[s].get(a, 0.0), 3) for a in attributes}
        for s in samples
    }

    return {
        "method": "spider_plot",
        "n_panelists": n_panelists,
        "samples": samples,
        "attributes": attributes,
        "data": data,
        "scale_min": scale_min,
        "scale_max": scale_max,
    }


async def _run_pca(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    PCA biplot on autoscaled sample × attribute mean matrix.

    Expected parameters:
      question_codes: list[str]  (attribute question codes; blank = all numeric)
      n_components:   int        (default 2)
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    question_codes: list[str] | None = params.get("question_codes") or None
    n_components = int(params.get("n_components", 2))

    fetched = await _fetch_attribute_means(deployment_id, question_codes, db)
    if not fetched:
        return {"error": "No numeric responses found for this deployment"}

    result = run_pca(fetched["matrix"], n_components=n_components)
    result["n_panelists"] = fetched["n_panelists"]
    return result


# ── TDS / TI shared timeseries query ─────────────────────────────────────────

async def _fetch_timeseries_rows(
    deployment_id: str,
    question_code: str,
    filter_col: str,   # "tp.event IS NOT NULL" (TDS) or "tp.intensity IS NOT NULL" (TI)
    db,
) -> list[Any]:
    rows = await db.execute(
        text(
            "SELECT tp.t_ms, tp.attribute_id::text, tp.event::text, tp.intensity, "
            "       COALESCE(a.term, tp.attribute_id::text) AS attribute_label, "
            "       s.panelist_id::text, ss.internal_code AS sample_code "
            "FROM timeseries_points tp "
            "JOIN response_values rv ON rv.id = tp.response_value_id "
            "JOIN responses r ON r.id = rv.response_id "
            "JOIN sessions s ON s.id = r.session_id "
            "JOIN questions q ON q.id = r.question_id "
            "LEFT JOIN attributes a ON a.id = tp.attribute_id "
            "LEFT JOIN servings srv ON srv.id = r.serving_id "
            "LEFT JOIN study_samples ss ON ss.id = srv.study_sample_id "
            f"WHERE s.deployment_id = :dep_id "
            f"  AND q.code = :qc "
            f"  AND {filter_col} "
            "ORDER BY s.panelist_id, ss.internal_code, tp.t_ms"
        ),
        {"dep_id": deployment_id, "qc": question_code},
    )
    return rows.mappings().all()


async def _run_tds(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    TDS dominance rate curves per sample.

    Expected parameters:
      question_code: str
      step_ms:       int   (default 500)
      alpha:         float (default 0.05)
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    question_code = params.get("question_code")
    if not question_code:
        return {"error": "question_code is required"}

    step_ms = int(params.get("step_ms", 500))
    alpha = float(params.get("alpha", 0.05))

    rows = await _fetch_timeseries_rows(
        deployment_id, question_code, "tp.event IS NOT NULL", db
    )
    if not rows:
        return {"error": "No TDS timeseries data found for this deployment/question"}

    # Group into {panelist: {sample: [(t_ms, attr_id, event)]}}
    events_by_pan_sample: dict[str, dict[str, list[tuple[int, str | None, str]]]] = {}
    attr_labels: dict[str, str] = {}

    for row in rows:
        pan = str(row["panelist_id"])
        sample = str(row["sample_code"]) if row["sample_code"] else "__no_sample__"
        attr_id = row["attribute_id"]
        if attr_id:
            attr_labels[attr_id] = str(row["attribute_label"] or attr_id)

        events_by_pan_sample.setdefault(pan, {}).setdefault(sample, []).append(
            (int(row["t_ms"]), attr_id, str(row["event"]))
        )

    return tds_dominance_curves(
        events_by_pan_sample,
        attribute_labels=attr_labels,
        step_ms=step_ms,
        alpha=alpha,
    )


async def _run_tcata(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    TCATA citation proportion curves per sample.

    Expected parameters:
      question_code: str
      step_ms:       int   (default 500)
      alpha:         float (default 0.05)
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    question_code = params.get("question_code")
    if not question_code:
        return {"error": "question_code is required"}

    step_ms = int(params.get("step_ms", 500))
    alpha = float(params.get("alpha", 0.05))

    rows = await _fetch_timeseries_rows(
        deployment_id, question_code, "tp.event IN ('check','uncheck')", db
    )
    if not rows:
        return {"error": "No TCATA timeseries data found for this deployment/question"}

    events_by_pan_sample: dict[str, dict[str, list[tuple[int, str | None, str]]]] = {}
    attr_labels: dict[str, str] = {}

    for row in rows:
        pan = str(row["panelist_id"])
        sample = str(row["sample_code"]) if row["sample_code"] else "__no_sample__"
        attr_id = row["attribute_id"]
        if attr_id:
            attr_labels[attr_id] = str(row["attribute_label"] or attr_id)

        events_by_pan_sample.setdefault(pan, {}).setdefault(sample, []).append(
            (int(row["t_ms"]), attr_id, str(row["event"]))
        )

    return tcata_citation_curves(
        events_by_pan_sample,
        attribute_labels=attr_labels,
        step_ms=step_ms,
        alpha=alpha,
    )


async def _run_dfc(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Difference-from-control analysis (Dunnett vs blind control).

    Expected parameters:
      question_code: str          — dfc question code
      control_sample: str | None  — blind control internal_code
                                    (default: question config control_sample)
      alpha: float                (default 0.05)
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    question_code = params.get("question_code")
    if not question_code:
        return {"error": "question_code is required"}

    alpha = float(params.get("alpha", 0.05))

    control_code = params.get("control_sample")
    if not control_code:
        q_row = await db.execute(
            text(
                "SELECT q.config "
                "FROM questions q "
                "JOIN study_versions sv ON sv.id = q.study_version_id "
                "JOIN deployments d ON d.study_version_id = sv.id "
                "WHERE q.code = :qc AND d.id = :dep_id LIMIT 1"
            ),
            {"qc": question_code, "dep_id": deployment_id},
        )
        q = q_row.mappings().first()
        if not q:
            return {"error": f"Question '{question_code}' not found for this deployment"}
        control_code = (q["config"] or {}).get("control_sample")
    if not control_code:
        return {"error": "control_sample is required (parameter or question config)"}

    rows = await db.execute(
        text(
            "SELECT sample_internal_code, "
            "       COALESCE(numeric_value, integer_value::numeric) AS score "
            "FROM v_responses_flat "
            "WHERE deployment_id = :dep_id "
            "  AND question_code = :qc "
            "  AND (value_type = 'numeric' OR value_type = 'integer') "
            "  AND sample_internal_code IS NOT NULL"
        ),
        {"dep_id": deployment_id, "qc": question_code},
    )
    groups: dict[str, list[float]] = {}
    for row in rows.mappings():
        if row["score"] is not None:
            groups.setdefault(str(row["sample_internal_code"]), []).append(float(row["score"]))

    if not groups:
        return {"error": "No numeric responses found for this question"}

    return dfc_analysis(groups, control_code=str(control_code), alpha=alpha)


async def _run_ti(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    TI parameter extraction + mean curves per sample.

    Expected parameters:
      question_code: str
      grid_step_ms:  int (default 500, used only for mean-curve visualization)
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    question_code = params.get("question_code")
    if not question_code:
        return {"error": "question_code is required"}

    grid_step_ms = int(params.get("grid_step_ms", 500))

    rows = await _fetch_timeseries_rows(
        deployment_id, question_code, "tp.intensity IS NOT NULL", db
    )
    if not rows:
        return {"error": "No TI timeseries data found for this deployment/question"}

    # Group into {panelist: {sample: [(t_ms, intensity)]}}
    points_by_pan_sample: dict[str, dict[str, list[tuple[int, float]]]] = {}

    for row in rows:
        pan = str(row["panelist_id"])
        sample = str(row["sample_code"]) if row["sample_code"] else "__no_sample__"
        points_by_pan_sample.setdefault(pan, {}).setdefault(sample, []).append(
            (int(row["t_ms"]), float(row["intensity"]))
        )

    return ti_parameters(points_by_pan_sample, grid_step_ms=grid_step_ms)


# ── Epic 11.2 — Advanced statistics ──────────────────────────────────────────


async def _run_friedman_rank(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Friedman rank test.  Supports two data shapes:

    1. ``rank`` question type — one json_value per session containing
       ``{"ranks": [{"blind_code": "357", "rank": 1}, ...]}``; blind_code
       is mapped back to study_sample internal_code via servings.

    2. Legacy integer-per-sample responses (e.g. researcher-assigned ranks
       stored as integer_value in v_responses_flat).

    Expected parameters:
      question_code: str    — rank question code
      alpha:         float  — significance level (default 0.05)
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    question_code = params.get("question_code")
    alpha = float(params.get("alpha", 0.05))
    bind: dict[str, Any] = {"dep_id": deployment_id}

    # ── Path 1: rank question (json_value) ─────────────────────────────────
    qc_clause = "AND q.code = :qc" if question_code else ""
    if question_code:
        bind["qc"] = question_code

    json_rows = await db.execute(
        text(
            f"""
            SELECT s.panelist_id::text            AS panelist_id,
                   ss.internal_code               AS sample_code,
                   (rank_elem->>'rank')::int       AS rank_value
            FROM   response_values rv
            JOIN   responses       r   ON rv.response_id     = r.id
            JOIN   sessions        s   ON r.session_id       = s.id
            JOIN   deployments     d   ON s.deployment_id    = d.id
            JOIN   questions       q   ON r.question_id      = q.id
            CROSS JOIN LATERAL
                   jsonb_array_elements(rv.json_value->'ranks') AS rank_elem
            JOIN   servings        srv ON srv.session_plan_id = s.session_plan_id
                                      AND srv.blind_code      = rank_elem->>'blind_code'
            JOIN   study_samples   ss  ON ss.id               = srv.study_sample_id
            WHERE  d.id            = :dep_id
              AND  rv.value_type   = 'json'
              AND  rv.json_value ? 'ranks'
              AND  s.panelist_id   IS NOT NULL
              {qc_clause}
            """
        ),
        bind,
    )
    json_data = json_rows.mappings().all()

    if json_data:
        matrix: dict[str, dict[str, int]] = {}
        for row in json_data:
            pan = str(row["panelist_id"])
            smp = str(row["sample_code"])
            matrix.setdefault(pan, {})[smp] = int(row["rank_value"])
        return friedman_rank_test(matrix, alpha=alpha)

    # ── Path 2: integer-per-sample (legacy / RATA-derived ranks) ──────────
    clauses: list[str] = [
        "deployment_id = :dep_id",
        "value_type = 'integer'",
        "integer_value IS NOT NULL",
        "panelist_id IS NOT NULL",
        "sample_internal_code IS NOT NULL",
    ]
    if question_code:
        clauses.append("question_code = :qc")

    int_rows = await db.execute(
        text(
            "SELECT panelist_id::text, sample_internal_code::text, "
            "       integer_value "
            "FROM v_responses_flat "
            f"WHERE {' AND '.join(clauses)}"
        ),
        bind,
    )
    int_data = int_rows.mappings().all()
    if not int_data:
        return {"error": "No rank responses found for this question"}

    matrix = {}
    for row in int_data:
        pan = str(row["panelist_id"])
        smp = str(row["sample_internal_code"])
        matrix.setdefault(pan, {})[smp] = int(row["integer_value"])

    return friedman_rank_test(matrix, alpha=alpha)


async def _run_bradley_terry(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Bradley-Terry model from hedonic/preference scores.

    Pairwise wins derived from scores: for each panelist who rated ≥2 samples
    on the given question, every pair (A,B) where score_A > score_B counts as
    one win for A.

    Expected parameters:
      question_code: str    — hedonic question code
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    question_code = params.get("question_code")
    clauses: list[str] = [
        "deployment_id = :dep_id",
        "(value_type = 'integer' OR value_type = 'numeric')",
        "panelist_id IS NOT NULL",
        "sample_internal_code IS NOT NULL",
    ]
    bind: dict[str, Any] = {"dep_id": deployment_id}
    if question_code:
        clauses.append("question_code = :qc")
        bind["qc"] = question_code

    rows = await db.execute(
        text(
            "SELECT panelist_id::text, sample_internal_code::text, "
            "       COALESCE(numeric_value, integer_value::numeric) AS score "
            "FROM v_responses_flat "
            f"WHERE {' AND '.join(clauses)}"
        ),
        bind,
    )
    data = rows.mappings().all()
    if not data:
        return {"error": "No numeric/integer responses found"}

    # Build {panelist: {sample: score}}
    scores_by_pan: dict[str, dict[str, float]] = {}
    for row in data:
        pan = str(row["panelist_id"])
        smp = str(row["sample_internal_code"])
        scores_by_pan.setdefault(pan, {})[smp] = float(row["score"])

    # Derive pairwise wins
    wins: dict[str, dict[str, int]] = {}
    for pan_scores in scores_by_pan.values():
        samples_rated = sorted(pan_scores.keys())
        for i, a in enumerate(samples_rated):
            for j, b in enumerate(samples_rated):
                if i >= j:
                    continue
                sa, sb = pan_scores[a], pan_scores[b]
                if sa > sb:
                    wins.setdefault(a, {}).setdefault(b, 0)
                    wins[a][b] += 1
                elif sb > sa:
                    wins.setdefault(b, {}).setdefault(a, 0)
                    wins[b][a] += 1

    if not wins:
        return {"error": "No pairwise comparisons could be derived (need ≥ 2 samples per panelist)"}

    # Ensure all items appear as keys
    all_items = sorted({s for pan in scores_by_pan.values() for s in pan})
    for item in all_items:
        wins.setdefault(item, {})

    return bradley_terry_model(wins)


async def _run_preference_mapping(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    External preference mapping (PREFMAP).

    Maps individual consumer hedonic scores onto a QDA product space.

    Expected parameters:
      qda_deployment_id:      str   — deployment with QDA line_scale data
      consumer_deployment_id: str   — deployment with hedonic data
      qda_question_codes:     list  — attribute question codes (blank = all numeric)
      hedonic_question_code:  str   — hedonic question code
      n_components:           int   — number of PCA dimensions (default 2)
      model:                  str   — "vector" | "ideal" (default "vector")
    """
    qda_dep_id  = params.get("qda_deployment_id") or deployment_id
    cons_dep_id = params.get("consumer_deployment_id") or deployment_id
    qda_qcodes: list[str] | None = params.get("qda_question_codes") or None
    hed_qcode   = params.get("hedonic_question_code")
    n_comp      = int(params.get("n_components", 2))
    model       = str(params.get("model", "vector"))

    if not qda_dep_id or not cons_dep_id:
        return {"error": "qda_deployment_id and consumer_deployment_id are required"}

    # Fetch QDA attribute means
    qda_fetched = await _fetch_attribute_means(qda_dep_id, qda_qcodes, db)
    if not qda_fetched:
        return {"error": "No QDA numeric data found"}

    # Fetch hedonic scores per panelist per sample
    hed_clauses = [
        "deployment_id = :dep_id",
        "(value_type = 'integer' OR value_type = 'numeric')",
        "panelist_id IS NOT NULL",
        "sample_internal_code IS NOT NULL",
    ]
    hed_bind: dict[str, Any] = {"dep_id": cons_dep_id}
    if hed_qcode:
        hed_clauses.append("question_code = :qc")
        hed_bind["qc"] = hed_qcode

    hed_rows = await db.execute(
        text(
            "SELECT panelist_id::text, sample_internal_code::text, "
            "       AVG(COALESCE(numeric_value, integer_value::numeric)) AS score "
            "FROM v_responses_flat "
            f"WHERE {' AND '.join(hed_clauses)} "
            "GROUP BY panelist_id, sample_internal_code"
        ),
        hed_bind,
    )
    hed_data = hed_rows.mappings().all()
    if not hed_data:
        return {"error": "No consumer hedonic data found"}

    hedonic_matrix: dict[str, dict[str, float]] = {}
    for row in hed_data:
        pan = str(row["panelist_id"])
        smp = str(row["sample_internal_code"])
        hedonic_matrix.setdefault(pan, {})[smp] = float(row["score"])

    return preference_mapping(
        qda_matrix=qda_fetched["matrix"],
        hedonic_matrix=hedonic_matrix,
        n_components=n_comp,
        model=model,
    )


async def _run_mfa(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Multiple Factor Analysis — multi-block QDA consensus map.

    Each block is defined as a named group of question codes from the same
    (or different) deployments.

    Expected parameters:
      blocks: dict[block_name, list[question_code]]
        e.g. {"Panel A": ["sweet", "bitter"], "Panel B": ["fruity", "floral"]}
        All blocks use deployment_id unless overridden per block.
      deployment_id is used as fallback for all blocks.
      n_components: int (default 2)
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    block_defs: dict[str, list[str]] = params.get("blocks") or {}
    n_comp = int(params.get("n_components", 2))

    if not block_defs:
        return {"error": "blocks parameter is required: {block_name: [question_codes]}"}

    blocks_data: dict[str, dict[str, dict[str, float]]] = {}
    for bname, qcodes in block_defs.items():
        if not qcodes:
            continue
        fetched = await _fetch_attribute_means(deployment_id, list(qcodes), db)
        if fetched:
            blocks_data[bname] = fetched["matrix"]

    if len(blocks_data) < 2:
        return {"error": "Need ≥ 2 blocks with data"}

    return multiple_factor_analysis(blocks_data, n_components=n_comp)


async def _run_text_frequency(
    params: dict[str, Any],
    deployment_id: str | None,
    db,
) -> dict[str, Any]:
    """
    Word frequency analysis for free_text responses.

    Expected parameters:
      question_code: str   — free_text question code
      top_n:         int   — number of top words to return (default 30)
    """
    if not deployment_id:
        return {"error": "deployment_id is required"}

    question_code = params.get("question_code")
    top_n = int(params.get("top_n", 30))
    bind: dict[str, Any] = {"dep_id": deployment_id}

    qc_clause = "AND question_code = :qc" if question_code else ""
    if question_code:
        bind["qc"] = question_code

    rows = await db.execute(
        text(
            f"SELECT text_value "
            f"FROM v_responses_flat "
            f"WHERE deployment_id = :dep_id "
            f"  AND value_type = 'text' "
            f"  AND text_value IS NOT NULL "
            f"  {qc_clause}"
        ),
        bind,
    )
    responses = [str(r["text_value"]) for r in rows.mappings().all()]

    if not responses:
        return {"error": "No text responses found for this question"}

    return text_frequency(responses, top_n=top_n)
