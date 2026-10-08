"""Custom Prometheus metrics — business KPIs and RQ queue health.

HTTP request metrics (latency, rate, error rate) are handled automatically by
prometheus-fastapi-instrumentator (wired in main.py).

This module adds application-level Gauges updated every 60 s:
  sensory_active_studies_total        — non-deleted studies
  sensory_open_deployments_total      — deployments with status='open'
  sensory_sessions_completed_today    — sessions completed since midnight UTC
  sensory_rq_queue_depth{queue}       — jobs waiting in each RQ queue
  sensory_rq_failed_jobs_total{queue} — jobs in each RQ failed registry

Call start_metrics_loop() once at application startup.
"""
import asyncio
import logging

import sqlalchemy as sa
from prometheus_client import Gauge

log = logging.getLogger(__name__)

# ── Business KPIs ────────────────────────────────────────────────────────────

active_studies = Gauge(
    "sensory_active_studies_total",
    "Number of studies that are not soft-deleted",
)
open_deployments = Gauge(
    "sensory_open_deployments_total",
    "Number of deployments currently open for participation",
)
sessions_completed_today = Gauge(
    "sensory_sessions_completed_today",
    "Panelist sessions completed since midnight UTC",
)

# ── RQ queue health ──────────────────────────────────────────────────────────

rq_queue_depth = Gauge(
    "sensory_rq_queue_depth",
    "Number of jobs waiting in an RQ queue",
    ["queue"],
)
rq_failed_jobs = Gauge(
    "sensory_rq_failed_jobs_total",
    "Number of jobs currently in the RQ failed registry",
    ["queue"],
)

_RQ_QUEUES = ("analysis", "exports", "panelists", "invitations")

# ── Updaters ─────────────────────────────────────────────────────────────────

async def _refresh_business_kpis() -> None:
    from api.core.db import system_session

    async with system_session() as db:
        row = await db.execute(sa.text("""
            SELECT
              (SELECT COUNT(*) FROM studies      WHERE deleted_at IS NULL)  AS n_studies,
              (SELECT COUNT(*) FROM deployments  WHERE status = 'open')     AS n_open,
              (SELECT COUNT(*) FROM sessions
               WHERE  status = 'completed'
                 AND  completed_at >= date_trunc('day', NOW() AT TIME ZONE 'UTC')
              )                                                              AS n_sessions_today
        """))
        r = row.mappings().first()
        if r:
            active_studies.set(r["n_studies"])
            open_deployments.set(r["n_open"])
            sessions_completed_today.set(r["n_sessions_today"])


def _refresh_rq_metrics() -> None:
    try:
        import redis as sync_redis
        from rq import Queue
        from rq.registry import FailedJobRegistry

        from api.core.config import get_settings

        r = sync_redis.from_url(get_settings().redis_url)
        for name in _RQ_QUEUES:
            q = Queue(name, connection=r)
            rq_queue_depth.labels(queue=name).set(len(q))
            rq_failed_jobs.labels(queue=name).set(
                FailedJobRegistry(name, connection=r).count
            )
    except Exception as exc:  # Redis may be absent during startup
        log.debug("rq_metrics_skipped", reason=str(exc))


async def metrics_background_loop() -> None:
    """Refresh all custom gauges every 60 s. Designed to run as an asyncio task."""
    loop = asyncio.get_event_loop()
    while True:
        try:
            await _refresh_business_kpis()
        except Exception as exc:
            log.warning("business_kpis_refresh_failed", error=str(exc))
        try:
            await loop.run_in_executor(None, _refresh_rq_metrics)
        except Exception as exc:
            log.warning("rq_metrics_refresh_failed", error=str(exc))
        await asyncio.sleep(60)
