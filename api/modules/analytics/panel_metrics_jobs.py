"""RQ job: compute per-panelist panel performance metrics and upsert into panel_metrics."""
import asyncio
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from api.core.db import system_session
from api.core.logging import configure_logging, get_logger

from .methods.panel_performance import compute_panelist_metrics


def run_panel_metrics(deployment_id: str, question_code: str | None = None) -> None:
    """RQ entry point — wraps async execution."""
    configure_logging()
    asyncio.run(_run_async(deployment_id, question_code))


async def _run_async(deployment_id: str, question_code: str | None) -> None:
    log = get_logger("panel_metrics.job")
    log.info("panel_metrics_started", deployment_id=deployment_id, question_code=question_code)

    async with system_session() as db:
        if question_code:
            question_codes = [question_code]
        else:
            qc_rows = await db.execute(
                text(
                    "SELECT DISTINCT question_code FROM v_responses_flat "
                    "WHERE deployment_id = :dep_id "
                    "AND (value_type = 'numeric' OR value_type = 'integer') "
                    "AND question_code IS NOT NULL"
                ),
                {"dep_id": deployment_id},
            )
            question_codes = [r["question_code"] for r in qc_rows.mappings()]

        if not question_codes:
            log.info("panel_metrics_no_questions", deployment_id=deployment_id)
            return

        for qc in question_codes:
            await _compute_and_upsert(db, deployment_id, qc, log)

    log.info("panel_metrics_done", deployment_id=deployment_id, n_questions=len(question_codes))


async def _compute_and_upsert(db, deployment_id: str, question_code: str, log) -> None:
    rows = await db.execute(
        text(
            "SELECT vrf.panelist_id::text, "
            "       COALESCE(p.display_name, p.external_id, vrf.panelist_id::text) AS panelist_label, "
            "       vrf.sample_internal_code AS sample_code, "
            "       COALESCE(vrf.numeric_value, vrf.integer_value::numeric) AS score "
            "FROM v_responses_flat vrf "
            "LEFT JOIN panelists p ON p.id = vrf.panelist_id "
            "WHERE vrf.deployment_id = :dep_id "
            "AND vrf.question_code = :qc "
            "AND (vrf.value_type = 'numeric' OR vrf.value_type = 'integer') "
            "AND vrf.sample_internal_code IS NOT NULL "
            "AND vrf.panelist_id IS NOT NULL "
            "AND COALESCE(vrf.numeric_value, vrf.integer_value::numeric) IS NOT NULL"
        ),
        {"dep_id": deployment_id, "qc": question_code},
    )
    data = [dict(r) for r in rows.mappings()]
    if not data:
        return

    # Group by panelist
    by_panelist: dict[str, dict[str, Any]] = {}
    for row in data:
        pid = str(row["panelist_id"])
        if pid not in by_panelist:
            by_panelist[pid] = {"label": row["panelist_label"], "samples": {}}
        sample = str(row["sample_code"])
        by_panelist[pid]["samples"].setdefault(sample, []).append(float(row["score"]))

    # Panel mean per sample (all panelists, all reps)
    all_samples: set[str] = set()
    for pdata in by_panelist.values():
        all_samples.update(pdata["samples"].keys())

    panel_means: dict[str, float] = {}
    for sample in all_samples:
        all_scores = [s for pdata in by_panelist.values() for s in pdata["samples"].get(sample, [])]
        if all_scores:
            panel_means[sample] = float(sum(all_scores) / len(all_scores))

    now = datetime.now(timezone.utc)

    for panelist_id, pdata in by_panelist.items():
        metrics = compute_panelist_metrics(pdata["samples"], panel_means)
        if "error" in metrics:
            continue

        await db.execute(
            text("""
                INSERT INTO panel_metrics
                    (deployment_id, panelist_id, question_code, panelist_label,
                     n_samples, n_reps, panelist_f, panelist_p, can_discriminate,
                     agreement_r, retest_r, computed_at)
                VALUES
                    (:dep_id, CAST(:pan_id AS uuid), :qc, :label,
                     :n_samples, :n_reps, :f, :p, :disc,
                     :agr, :ret, :now)
                ON CONFLICT (deployment_id, panelist_id, question_code)
                DO UPDATE SET
                    panelist_label   = EXCLUDED.panelist_label,
                    n_samples        = EXCLUDED.n_samples,
                    n_reps           = EXCLUDED.n_reps,
                    panelist_f       = EXCLUDED.panelist_f,
                    panelist_p       = EXCLUDED.panelist_p,
                    can_discriminate = EXCLUDED.can_discriminate,
                    agreement_r      = EXCLUDED.agreement_r,
                    retest_r         = EXCLUDED.retest_r,
                    computed_at      = EXCLUDED.computed_at
            """),
            {
                "dep_id": deployment_id,
                "pan_id": panelist_id,
                "qc": question_code,
                "label": pdata["label"],
                "n_samples": metrics["n_samples"],
                "n_reps": metrics["n_reps"],
                "f": metrics["panelist_f"],
                "p": metrics["panelist_p"],
                "disc": metrics["can_discriminate"],
                "agr": metrics["agreement_r"],
                "ret": metrics["retest_r"],
                "now": now,
            },
        )
        await db.flush()

    log.info(
        "panel_metrics_upserted",
        deployment_id=deployment_id,
        question_code=question_code,
        n_panelists=len(by_panelist),
    )
