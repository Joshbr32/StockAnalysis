"""Historical data backfill — run once per symbol to seed the database.

Pulls 7 years of daily bars + 2 years of 1-minute bars from Alpaca.
Idempotent: safe to re-run (upsert on conflict).
"""

from datetime import datetime, timedelta, timezone

import structlog

from trading.config import get_settings
from trading.data.alpaca import AlpacaClient
from trading.storage.repositories.bars import BarRepository

logger = structlog.get_logger()


def backfill_symbol(
    symbol: str,
    client: AlpacaClient | None = None,
    repo: BarRepository | None = None,
) -> dict:
    """Backfill historical bars for a single symbol.

    Returns a summary dict with row counts.
    """
    client = client or AlpacaClient()
    repo = repo or BarRepository()
    now = datetime.now(timezone.utc)
    summary = {"symbol": symbol, "daily": 0, "minute": 0}

    # --- Daily bars: 7 years ---
    daily_start = now - timedelta(days=7 * 365)
    logger.info("backfill_daily_start", symbol=symbol, start=str(daily_start.date()))

    try:
        daily_df = client.get_bars(symbol, "1d", daily_start, now)
        if not daily_df.empty:
            summary["daily"] = repo.upsert_bars(symbol, "1d", daily_df)
    except Exception as e:
        logger.error("backfill_daily_failed", symbol=symbol, error=str(e))

    # --- Minute bars: 2 years, fetched in monthly chunks ---
    minute_start = now - timedelta(days=2 * 365)
    logger.info("backfill_minute_start", symbol=symbol, start=str(minute_start.date()))

    chunk_start = minute_start
    total_minute = 0

    while chunk_start < now:
        chunk_end = min(chunk_start + timedelta(days=30), now)
        try:
            minute_df = client.get_bars(symbol, "1min", chunk_start, chunk_end)
            if not minute_df.empty:
                count = repo.upsert_bars(symbol, "1min", minute_df)
                total_minute += count
                logger.info(
                    "backfill_minute_chunk",
                    symbol=symbol,
                    chunk_start=str(chunk_start.date()),
                    rows=count,
                )
        except Exception as e:
            logger.error(
                "backfill_minute_chunk_failed",
                symbol=symbol,
                chunk_start=str(chunk_start.date()),
                error=str(e),
            )
        chunk_start = chunk_end

    summary["minute"] = total_minute
    logger.info("backfill_complete", **summary)
    return summary


def backfill_all(symbols: list[str] | None = None) -> list[dict]:
    """Backfill all watchlist symbols. Returns list of summaries."""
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
        backfill_symbol(sys.argv[1])
    else:
        backfill_all()
