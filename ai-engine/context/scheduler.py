"""
Nightly Context Refresh Scheduler.

Uses APScheduler's AsyncIOScheduler to schedule a nightly refresh of both
agent context documents at 02:00 UTC.

The scheduler is started and shut down from the FastAPI lifespan event,
so it shares the same event loop as the application.

On Render, the scheduler runs in-process. If you need the job to survive
Render's sleep-and-wake cycles, deploy as a Render Background Worker or
configure a Render Cron Job to call the POST /admin/context/refresh endpoint
instead.
"""

import logging
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from supabase import Client

from context.manager import refresh_context

logger = logging.getLogger(__name__)

_scheduler: Optional[AsyncIOScheduler] = None


# ---------------------------------------------------------------------------
# Scheduler lifecycle
# ---------------------------------------------------------------------------


def start_scheduler(client: Client) -> None:
    """
    Start the APScheduler instance and register the nightly refresh job.

    Parameters
    ----------
    client : Supabase client to pass to the refresh function.
    """
    global _scheduler

    if _scheduler is not None and _scheduler.running:
        logger.warning("Scheduler already running. Skipping start.")
        return

    _scheduler = AsyncIOScheduler(timezone="UTC")

    _scheduler.add_job(
        _nightly_refresh_job,
        trigger=CronTrigger(hour=2, minute=0, timezone="UTC"),
        id="nightly_context_refresh",
        name="Nightly Agent Context Refresh",
        replace_existing=True,
        kwargs={"client": client},
    )

    _scheduler.start()
    logger.info(
        "Context refresh scheduler started. "
        "Next run: nightly at 02:00 UTC."
    )


def stop_scheduler() -> None:
    """Gracefully shut down the scheduler on application shutdown."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Context refresh scheduler stopped.")
    _scheduler = None


# ---------------------------------------------------------------------------
# Job function
# ---------------------------------------------------------------------------


async def _nightly_refresh_job(client: Client) -> None:
    """
    APScheduler async job: regenerate and store both context documents.

    Errors are logged and swallowed so that a failed refresh does not
    crash the scheduler or terminate the application.
    """
    logger.info("Nightly context refresh job triggered.")
    try:
        await refresh_context(client)
        logger.info("Nightly context refresh completed successfully.")
    except Exception as exc:  # noqa: BLE001
        logger.error("Nightly context refresh failed: %s", exc)
