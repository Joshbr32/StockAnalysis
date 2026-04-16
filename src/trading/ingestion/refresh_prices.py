"""Incremental price refresh — keeps bar data current during market hours.

Three entry points:
  - refresh_symbol():  Update one symbol's bars since last known timestamp.
  - refresh_all():     Update all watchlist symbols (called every 5 min).
  - refresh_eod():     End-of-day daily bar reconciliation (called at close).

The refresh logic overlaps by 5 minutes when fetching new bars to catch
late-arriving trades that Alpaca may backfill after initial publication.
"""

from datetime import datetime, timedelta, timezone

import structlog

from trading.config import get_settings
from trading.data.alpaca import AlpacaClient
from trading.storage.repositories.bars import BarRepository

logger = structlog.get_logger()

# Overlap window to catch late-arriving trade corrections
_OVERLAP_MINUTES = 5
# Bootstrap window when no data exists for a symbol
_BOOTSTRAP_DAYS = 5
# EOD fetch window (covers weekends + holidays)
_EOD_LOOKBACK_DAYS = 3


def is_market_hours() -> bool:
    """Check if US equity markets are currently open (rough UTC heuristic).

    Uses a simplified check: weekdays between 14:30-21:00 UTC, which
    corresponds to NYSE hours (9:30 AM - 4:00 PM ET) without DST
    adjustment. Sufficient for a polling scheduler — not for
    latency-sensitive logic.
    """
    now = datetime.now(timezone.utc)
    if now.weekday() >= 5:  # Saturday=5, Sunday=6
        return False
    return 14 <= now.hour <= 21


def refresh_symbol(
    symbol: str,
    timeframe: str = "1min",
    client: AlpacaClient | None = None,
    repo: BarRepository | None = None,
) -> int:
    """Fetch and upsert bars newer than the last known bar for a symbol.

    Args:
        symbol:    Ticker symbol.
        timeframe: Bar interval to refresh, default "1min".
        client:    Alpaca client (created if None).
        repo:      Bar repository (created if None).

    Returns:
        Number of rows upserted (0 if nothing new or on error).
    """
    client = client or AlpacaClient()
    repo = repo or BarRepository()

    latest = repo.get_latest_timestamp(symbol, timeframe)
    now = datetime.now(timezone.utc)

    if latest is None:
        # No data yet — bootstrap with a short lookback
        start = now - timedelta(days=_BOOTSTRAP_DAYS)
    else:
        # Overlap to catch late-arriving trade corrections
        start = latest - timedelta(minutes=_OVERLAP_MINUTES)

    try:
        df = client.get_bars(symbol, timeframe, start, now)
        if df.empty:
            return 0
        return repo.upsert_bars(symbol, timeframe, df)
    except Exception as e:
        logger.error("refresh_failed", symbol=symbol, timeframe=timeframe, error=str(e))
        return 0


def refresh_all(timeframe: str = "1min") -> dict[str, int]:
    """Refresh bars for all watchlist symbols.

    Reuses a single client and repo for the entire batch to avoid
    re-creating connections.

    Returns:
        Dict mapping symbol -> number of rows upserted.
    """
    settings = get_settings()
    client = AlpacaClient()
    repo = BarRepository()

    results: dict[str, int] = {}
    for symbol in settings.watchlist:
        results[symbol] = refresh_symbol(symbol, timeframe, client=client, repo=repo)

    total = sum(results.values())
    logger.info("refresh_all_complete", timeframe=timeframe, total_bars=total)
    return results


def refresh_eod() -> dict[str, int]:
    """End-of-day daily bar refresh — runs once after market close.

    Pulls the last few days of daily bars to catch any corrections
    and ensure weekend/holiday gaps don't accumulate.

    Returns:
        Dict mapping symbol -> number of daily rows upserted.
    """
    settings = get_settings()
    client = AlpacaClient()
    repo = BarRepository()
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=_EOD_LOOKBACK_DAYS)

    results: dict[str, int] = {}
    for symbol in settings.watchlist:
        try:
            df = client.get_bars(symbol, "1d", start, now)
            results[symbol] = repo.upsert_bars(symbol, "1d", df) if not df.empty else 0
        except Exception as e:
            logger.error("eod_refresh_failed", symbol=symbol, error=str(e))
            results[symbol] = 0

    logger.info("eod_refresh_complete", total_bars=sum(results.values()))
    return results
