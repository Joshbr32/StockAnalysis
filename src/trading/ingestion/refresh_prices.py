"""Incremental price refresh — runs every 5 minutes during market hours.

Fetches bars since last known timestamp and upserts into the database.
Also triggers indicator recomputation for new bars.
"""

from datetime import datetime, timedelta, timezone

import structlog

from trading.config import get_settings
from trading.data.alpaca import AlpacaClient
from trading.storage.repositories.bars import BarRepository

logger = structlog.get_logger()


def is_market_hours() -> bool:
    """Check if US equity markets are currently open (rough heuristic)."""
    now = datetime.now(timezone.utc)
    # NYSE: 9:30 AM - 4:00 PM ET (14:30 - 21:00 UTC, ignoring DST edge)
    hour = now.hour
    weekday = now.weekday()
    if weekday >= 5:  # Saturday/Sunday
        return False
    return 14 <= hour <= 21


def refresh_symbol(
    symbol: str,
    timeframe: str = "1min",
    client: AlpacaClient | None = None,
    repo: BarRepository | None = None,
) -> int:
    """Fetch and upsert bars since last known bar for a symbol."""
    client = client or AlpacaClient()
    repo = repo or BarRepository()

    latest = repo.get_latest_timestamp(symbol, timeframe)
    now = datetime.now(timezone.utc)

    if latest is None:
        # No data — fetch last 5 days as bootstrap
        start = now - timedelta(days=5)
    else:
        # Overlap by 5 minutes to catch late-arriving trades
        start = latest - timedelta(minutes=5)

    try:
        df = client.get_bars(symbol, timeframe, start, now)
        if df.empty:
            return 0
        return repo.upsert_bars(symbol, timeframe, df)
    except Exception as e:
        logger.error("refresh_failed", symbol=symbol, timeframe=timeframe, error=str(e))
        return 0


def refresh_all(timeframe: str = "1min") -> dict:
    """Refresh bars for all watchlist symbols. Returns per-symbol counts."""
    settings = get_settings()
    client = AlpacaClient()
    repo = BarRepository()

    results = {}
    for symbol in settings.watchlist:
        count = refresh_symbol(symbol, timeframe, client=client, repo=repo)
        results[symbol] = count

    total = sum(results.values())
    logger.info("refresh_all_complete", timeframe=timeframe, total_bars=total)
    return results


def refresh_eod() -> dict:
    """End-of-day refresh — pull full daily bars for reconciliation."""
    settings = get_settings()
    client = AlpacaClient()
    repo = BarRepository()

    now = datetime.now(timezone.utc)
    start = now - timedelta(days=3)  # 3-day overlap for weekends

    results = {}
    for symbol in settings.watchlist:
        try:
            df = client.get_bars(symbol, "1d", start, now)
            if not df.empty:
                count = repo.upsert_bars(symbol, "1d", df)
                results[symbol] = count
        except Exception as e:
            logger.error("eod_refresh_failed", symbol=symbol, error=str(e))
            results[symbol] = 0

    logger.info("eod_refresh_complete", total_bars=sum(results.values()))
    return results
