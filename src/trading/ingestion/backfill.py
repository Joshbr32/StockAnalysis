"""Historical data backfill — seeds the database with years of price history.

Run once per symbol (or once for the whole watchlist) to populate the
bars hypertable. Pulls 7 years of daily bars and 2 years of 1-minute bars
from Alpaca, fetching minute data in 30-day chunks to stay within API
response limits.

Idempotent: uses ON CONFLICT upserts so re-running is always safe.

Usage:
    # Single symbol
    python -m trading.ingestion.backfill NVDA

    # All watchlist symbols
    python scripts/seed_backfill.py
"""

from datetime import datetime, timedelta, timezone

import structlog

from trading.config import get_settings
from trading.data.alpaca import AlpacaClient
from trading.storage.repositories.bars import BarRepository

logger = structlog.get_logger()

# How far back to pull each bar type
_DAILY_LOOKBACK_YEARS = 7
_MINUTE_LOOKBACK_YEARS = 2
# Minute data is fetched in chunks to avoid hitting API response-size limits
_MINUTE_CHUNK_DAYS = 30


def backfill_symbol(
    symbol: str,
    client: AlpacaClient | None = None,
    repo: BarRepository | None = None,
) -> dict:
    """Backfill all historical bars for a single symbol.

    Fetches daily bars for the full lookback period in one call, then
    fetches minute bars in 30-day chunks (Alpaca returns at most ~1M
    rows per request).

    Args:
        symbol: Ticker symbol, e.g. "NVDA".
        client: Alpaca client instance (created if None).
        repo:   Bar repository instance (created if None).

    Returns:
        Summary dict: {"symbol": str, "daily": int, "minute": int}
        with the count of rows upserted for each timeframe.
    """
    client = client or AlpacaClient()
    repo = repo or BarRepository()
    now = datetime.now(timezone.utc)
    summary = {"symbol": symbol, "daily": 0, "minute": 0}

    # --- Daily bars: 7 years in a single request ---
    daily_start = now - timedelta(days=_DAILY_LOOKBACK_YEARS * 365)
    logger.info("backfill_daily_start", symbol=symbol, start=str(daily_start.date()))

    try:
        daily_df = client.get_bars(symbol, "1d", daily_start, now)
        if not daily_df.empty:
            summary["daily"] = repo.upsert_bars(symbol, "1d", daily_df)
    except Exception as e:
        logger.error("backfill_daily_failed", symbol=symbol, error=str(e))

    # --- Minute bars: 2 years, fetched in monthly chunks ---
    minute_start = now - timedelta(days=_MINUTE_LOOKBACK_YEARS * 365)
    logger.info("backfill_minute_start", symbol=symbol, start=str(minute_start.date()))

    chunk_start = minute_start
    total_minute = 0

    while chunk_start < now:
        chunk_end = min(chunk_start + timedelta(days=_MINUTE_CHUNK_DAYS), now)
        try:
            minute_df = client.get_bars(symbol, "1min", chunk_start, chunk_end)
            if not minute_df.empty:
                count = repo.upsert_bars(symbol, "1min", minute_df)
                total_minute += count
                logger.info(
                    "backfill_minute_chunk",
                    symbol=symbol,
                    chunk=str(chunk_start.date()),
                    rows=count,
                )
        except Exception as e:
            logger.error(
                "backfill_minute_chunk_failed",
                symbol=symbol,
                chunk=str(chunk_start.date()),
                error=str(e),
            )
        chunk_start = chunk_end

    summary["minute"] = total_minute
    logger.info("backfill_complete", **summary)
    return summary


def backfill_all(symbols: list[str] | None = None) -> list[dict]:
    """Backfill historical bars for all watchlist symbols.

    Creates a single AlpacaClient and BarRepository for the entire run
    to reuse connections.

    Args:
        symbols: Override list. Uses settings.watchlist if None.

    Returns:
        List of per-symbol summary dicts.
    """
    settings = get_settings()
    symbols = symbols or settings.watchlist
    client = AlpacaClient()
    repo = BarRepository()

    results = []
    for symbol in symbols:
        result = backfill_symbol(symbol, client=client, repo=repo)
        results.append(result)

    logger.info(
        "backfill_all_complete",
        symbols=len(results),
        total_daily=sum(r["daily"] for r in results),
        total_minute=sum(r["minute"] for r in results),
    )
    return results


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        backfill_symbol(sys.argv[1].upper())
    else:
        backfill_all()
