"""Background loop: enqueues due scheduled reports every 15 minutes."""
import asyncio
from datetime import datetime, timezone

from sqlalchemy import text

from api.core.config import get_settings
from api.core.db import system_session
from api.core.logging import get_logger


async def scheduled_reports_loop() -> None:
    log = get_logger("scheduler")
    while True:
        await asyncio.sleep(900)  # check every 15 minutes
        try:
            await _enqueue_due_reports(log)
        except Exception:
            log.exception("scheduler_tick_failed")


async def _enqueue_due_reports(log) -> None:
    import redis as sync_redis
    from rq import Queue
    from api.modules.exports.schedule_report_jobs import run_scheduled_report

    now = datetime.now(timezone.utc)
    async with system_session() as db:
        rows = await db.execute(
            text(
                "SELECT id FROM scheduled_reports "
                "WHERE is_active = true AND next_run_at <= :now"
            ),
            {"now": now},
        )
        due = [str(r["id"]) for r in rows.mappings().all()]

    if not due:
        return

    settings = get_settings()
    r = sync_redis.from_url(settings.redis_url)
    q = Queue("exports", connection=r)
    for sr_id in due:
        q.enqueue(run_scheduled_report, sr_id, job_timeout=300)
        log.info("scheduled_report_enqueued", id=sr_id)
    r.close()
