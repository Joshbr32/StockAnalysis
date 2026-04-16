"""APScheduler job registration — background tasks running inside the FastAPI process.

All scheduled jobs are defined here and registered with a single
BackgroundScheduler instance. The scheduler starts on app startup
and shuts down gracefully on app shutdown (managed by the FastAPI
lifespan in api/main.py).

Job cadences (all times UTC):
  - refresh_prices:       Every 5 min (configurable)
  - refresh_daily:        4:30 PM ET (21:30 UTC) on weekdays
  - recompute_indicators: 5:00 PM ET (22:00 UTC) on weekdays
  - nightly_reconcile:    11:00 PM UTC daily

Each job function uses lazy imports to avoid circular dependencies
and to keep the scheduler module lightweight.
"""

import structlog
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from trading.config import get_settings

logger = structlog.get_logger()

# Module-level singleton — only one scheduler per process
_scheduler: BackgroundScheduler | None = None


# ======================================================================
# Job functions (lazy imports to avoid circular dependencies)
# ======================================================================

def _refresh_prices_job():
    """Pull latest intraday bars for all watchlist symbols."""
    from trading.ingestion.refresh_prices import refresh_all
    refresh_all(timeframe="1min")


def _refresh_daily_job():
    """Pull end-of-day daily bars for reconciliation."""
    from trading.ingestion.refresh_prices import refresh_eod
    refresh_eod()


def _recompute_indicators_job():
    """Recompute all indicators on daily bars after market close."""
    from trading.indicators.compute import compute_all_indicators
    settings = get_settings()
    for symbol in settings.watchlist:
        compute_all_indicators(symbol, "1d")


def _nightly_reconcile_job():
    """Detect and fill data gaps, verify data quality."""
    from trading.ingestion.reconcile import nightly_reconcile
    nightly_reconcile()


# ======================================================================
# Scheduler lifecycle
# ======================================================================

def start_scheduler():
    """Initialize and start the background scheduler.

    Idempotent — calling multiple times is safe (skips if already running).
    """
    global _scheduler
    if _scheduler is not None:
        return

    settings = get_settings()
    _scheduler = BackgroundScheduler()

    # -- Intraday price refresh (every N minutes) --
    _scheduler.add_job(
        _refresh_prices_job,
        trigger=IntervalTrigger(minutes=settings.price_refresh_minutes),
        id="refresh_prices",
        name="Refresh intraday prices",
        replace_existing=True,
    )

    # -- EOD daily bar refresh (4:30 PM ET = 21:30 UTC, weekdays) --
    _scheduler.add_job(
        _refresh_daily_job,
        trigger=CronTrigger(hour=21, minute=30, day_of_week="mon-fri"),
        id="refresh_daily",
        name="EOD daily bar refresh",
        replace_existing=True,
    )

    # -- Recompute indicators (5:00 PM ET = 22:00 UTC, weekdays) --
    _scheduler.add_job(
        _recompute_indicators_job,
        trigger=CronTrigger(hour=22, minute=0, day_of_week="mon-fri"),
        id="recompute_indicators",
        name="Recompute daily indicators",
        replace_existing=True,
    )

    # -- Nightly reconciliation (11:00 PM UTC, daily) --
    _scheduler.add_job(
        _nightly_reconcile_job,
        trigger=CronTrigger(hour=23, minute=0),
        id="nightly_reconcile",
        name="Nightly data reconciliation",
        replace_existing=True,
    )

    _scheduler.start()
    logger.info("scheduler_started", jobs=len(_scheduler.get_jobs()))


def shutdown_scheduler():
    """Stop the scheduler gracefully. Safe to call if not running."""
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("scheduler_shutdown")


def get_job_status() -> list[dict]:
    """Return current state of all scheduled jobs (for monitoring/UI).

    Returns:
        List of dicts with keys: id, name, next_run.
    """
    if not _scheduler:
        return []
    return [
        {
            "id": job.id,
            "name": job.name,
            "next_run": str(job.next_run_time) if job.next_run_time else None,
        }
        for job in _scheduler.get_jobs()
    ]
