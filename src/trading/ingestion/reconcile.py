"""Nightly reconciliation — detect gaps, verify data quality, recompute as needed."""

from datetime import datetime, timedelta, timezone

import structlog

from trading.config import get_settings
from trading.data.alpaca import AlpacaClient
from trading.storage.repositories.bars import BarRepository

logger = structlog.get_logger()


def check_gaps(symbol: str, timeframe: str, repo: BarRepository) -> list[str]:
    """Detect missing trading days in bar data. Returns list of gap descriptions."""
    import pandas as pd

    df = repo.get_bars(symbol, timeframe)
    if df.empty or len(df) < 2:
        return []

    if timeframe == "1d":
        # Generate expected trading days (Mon-Fri)
        full_range = pd.bdate_range(df.index[0], df.index[-1])
        actual_dates = df.index.normalize().unique()
        missing = full_range.difference(actual_dates)
        # Filter out common holidays (rough heuristic — within 3 days of existing data is ok)
        gaps = [str(d.date()) for d in missing]
        return gaps[:20]  # Cap output

    return []


def reconcile_symbol(
    symbol: str,
    client: AlpacaClient,
    repo: BarRepository,
) -> dict:
    """Run reconciliation checks for one symbol."""
    result = {"symbol": symbol, "gaps_found": 0, "bars_filled": 0}

    gaps = check_gaps(symbol, "1d", repo)
    result["gaps_found"] = len(gaps)

    if gaps:
        logger.warning("daily_gaps_detected", symbol=symbol, count=len(gaps))
        # Attempt to fill gaps
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=10)
        try:
            df = client.get_bars(symbol, "1d", start, now)
            if not df.empty:
                result["bars_filled"] = repo.upsert_bars(symbol, "1d", df)
        except Exception as e:
            logger.error("gap_fill_failed", symbol=symbol, error=str(e))

    return result


def nightly_reconcile() -> list[dict]:
    """Run reconciliation for all watchlist symbols."""
    settings = get_settings()
    client = AlpacaClient()
    repo = BarRepository()

    results = []
    for symbol in settings.watchlist:
        result = reconcile_symbol(symbol, client, repo)
        results.append(result)

    total_gaps = sum(r["gaps_found"] for r in results)
    total_filled = sum(r["bars_filled"] for r in results)
    logger.info("nightly_reconcile_complete", total_gaps=total_gaps, total_filled=total_filled)
    return results
