"""APScheduler job registration — runs inside the FastAPI process."""

import structlog
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from trading.config import get_settings

logger = structlog.get_logger()

_scheduler: BackgroundScheduler | None = None


def _refresh_prices_job():
    from trading.ingestion.refresh_prices import refresh_all
    refresh_all(timeframe="1min")


def _refresh_daily_job():
    from trading.ingestion.refresh_prices import refresh_eod
    refresh_eod()


def _recompute_indicators_job():
    from trading.config import get_settings
    from trading.indicators.compute import compute_all_indicators

    settings = get_settings()
    for symbol in settings.watchlist:
        compute_all_indicators(symbol, "1d")


def _nightly_reconcile_job():
    from trading.ingestion.reconcile import nightly_reconcile
    nightly_reconcile()


def start_scheduler():
    global _scheduler
    if _scheduler is not None:
        return

    settings = get_settings()
    _scheduler = BackgroundScheduler()

    # Refresh prices every N minutes during market hours (Mon-Fri, 9:00-17:00 ET)
    _scheduler.add_job(
        _refresh_prices_job,
        trigger=IntervalTrigger(minutes=settings.price_refresh_minutes),
        id="refresh_prices",
        name="Refresh intraday prices",
        replace_existing=True,
    )

    # EOD daily refresh at 4:30 PM ET (21:30 UTC)
    _scheduler.add_job(
        _refresh_daily_job,
        trigger=CronTrigger(hour=21, minute=30, day_of_week="mon-fri"),
        id="refresh_daily",
        name="EOD daily bar refresh",
        replace_existing=True,
    )

    # Recompute indicators after market close (5:00 PM ET / 22:00 UTC)
    _scheduler.add_job(
        _recompute_indicators_job,
        trigger=CronTrigger(hour=22, minute=0, day_of_week="mon-fri"),
        id="recompute_indicators",
        name="Recompute daily indicators",
        replace_existing=True,
    )

    # Nightly reconciliation at 11 PM UTC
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
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("scheduler_shutdown")


def get_job_status() -> list[dict]:
    """Return current job state for monitoring."""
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
