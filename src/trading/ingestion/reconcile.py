"""Nightly data reconciliation — detects gaps, verifies quality, backfills.

Runs after market close to catch any bars that were missed during the
trading day. Checks for missing trading days (comparing actual dates
against the expected business-day calendar) and attempts to fill gaps
by re-fetching from Alpaca.

Future phases will add: corporate action verification, split/dividend
round-trip checks, and stale-feed alarms via Discord webhook.
"""

from datetime import datetime, timedelta, timezone

import pandas as pd
import structlog

from trading.config import get_settings
from trading.data.alpaca import AlpacaClient
from trading.storage.repositories.bars import BarRepository

logger = structlog.get_logger()

# How far back to re-fetch when filling gaps
_GAP_FILL_LOOKBACK_DAYS = 10
# Maximum number of gap dates to report (avoids log spam on initial runs)
_MAX_GAP_REPORT = 20


def check_daily_gaps(symbol: str, repo: BarRepository) -> list[str]:
    """Detect missing trading days in daily bar data.

    Compares actual bar dates against a business-day calendar (Mon-Fri).
    Note: this will report market holidays as gaps — acceptable for a
    rough quality check. Phase 2 adds a proper holiday calendar.

    Args:
        symbol: Ticker symbol to check.
        repo:   Bar repository instance.

    Returns:
        List of missing date strings (YYYY-MM-DD), capped at 20.
    """
    df = repo.get_bars(symbol, "1d")
    if df.empty or len(df) < 2:
        return []

    # Build expected trading days between first and last bar
    expected = pd.bdate_range(df.index[0], df.index[-1])
    actual = df.index.normalize().unique()
    missing = expected.difference(actual)

    return [str(d.date()) for d in missing][:_MAX_GAP_REPORT]


def reconcile_symbol(
    symbol: str,
    client: AlpacaClient,
    repo: BarRepository,
) -> dict:
    """Run data quality checks and gap-fill for one symbol.

    Args:
        symbol: Ticker symbol.
        client: Alpaca client for re-fetching.
        repo:   Bar repository for reads and writes.

    Returns:
        Summary dict: {"symbol", "gaps_found", "bars_filled"}.
    """
    result = {"symbol": symbol, "gaps_found": 0, "bars_filled": 0}

    gaps = check_daily_gaps(symbol, repo)
    result["gaps_found"] = len(gaps)

    if gaps:
        logger.warning("daily_gaps_detected", symbol=symbol, count=len(gaps))

        # Re-fetch recent daily bars to fill any recent gaps
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=_GAP_FILL_LOOKBACK_DAYS)
        try:
            df = client.get_bars(symbol, "1d", start, now)
            if not df.empty:
                result["bars_filled"] = repo.upsert_bars(symbol, "1d", df)
        except Exception as e:
            logger.error("gap_fill_failed", symbol=symbol, error=str(e))

    return result


def nightly_reconcile() -> list[dict]:
    """Run reconciliation for all watchlist symbols.

    Called by the scheduler after market close. Reuses a single
    client and repo for the entire batch.

    Returns:
        List of per-symbol reconciliation summaries.
    """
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
