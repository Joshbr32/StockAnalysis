"""Alpaca Markets data client — primary data source for the platform.

Wraps the alpaca-py SDK to implement the MarketDataClient protocol.
Uses the free Basic plan which provides:
  - 7+ years of historical daily/minute bars (split-adjusted)
  - IEX live streaming via WebSocket
  - Full-market bars with 15-min delay
  - Benzinga news API (Phase 2)
  - 200 req/min rate limit (plenty for a 12-symbol watchlist)

All API calls use exponential-backoff retry to handle transient failures.
"""

import time
from datetime import datetime
from typing import Callable, TypeVar

import pandas as pd
import structlog
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame as AlpacaTimeFrame

from trading.config import get_settings
from trading.data.models import CorporateAction, EarningsEvent, NewsArticle

logger = structlog.get_logger()

T = TypeVar("T")

# Maps our canonical timeframe strings to Alpaca SDK TimeFrame objects.
# These strings are used consistently across the entire platform.
TIMEFRAME_MAP: dict[str, AlpacaTimeFrame] = {
    "1min": AlpacaTimeFrame.Minute,
    "5min": AlpacaTimeFrame(5, AlpacaTimeFrame.Minute),
    "15min": AlpacaTimeFrame(15, AlpacaTimeFrame.Minute),
    "1h": AlpacaTimeFrame.Hour,
    "1d": AlpacaTimeFrame.Day,
    "1w": AlpacaTimeFrame.Week,
    "1m": AlpacaTimeFrame.Month,
}


def fetch_with_retry(
    fn: Callable[[], T],
    max_retries: int = 3,
    base_delay: float = 1.0,
    context: str = "api_call",
) -> T:
    """Execute a callable with exponential-backoff retry on failure.

    Args:
        fn:           Zero-arg callable to execute.
        max_retries:  Maximum number of attempts before raising.
        base_delay:   Initial delay in seconds (doubled on each retry).
        context:      Label for log messages (e.g. "alpaca_bars").

    Returns:
        The return value of fn() on the first successful call.

    Raises:
        The last exception if all retries are exhausted.
    """
    for attempt in range(max_retries):
        try:
            return fn()
        except Exception as e:
            if attempt == max_retries - 1:
                raise
            delay = base_delay * (2 ** attempt)
            logger.warning(
                f"{context}_retry",
                attempt=attempt + 1,
                delay=delay,
                error=str(e),
            )
            time.sleep(delay)
    # Unreachable, but satisfies type checker
    raise RuntimeError("retry loop exited unexpectedly")


class AlpacaClient:
    """MarketDataClient implementation backed by the Alpaca Markets free tier.

    Instantiate once and reuse — the underlying SDK client manages
    connection pooling internally.

    Args:
        api_key:    Alpaca API key (falls back to settings if None).
        secret_key: Alpaca secret key (falls back to settings if None).
    """

    def __init__(self, api_key: str | None = None, secret_key: str | None = None):
        settings = get_settings()
        self._client = StockHistoricalDataClient(
            api_key=api_key or settings.alpaca_api_key,
            secret_key=secret_key or settings.alpaca_secret_key,
        )

    def get_bars(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> pd.DataFrame:
        """Fetch OHLCV bars from Alpaca for a single symbol.

        Args:
            symbol:    Ticker symbol, e.g. "NVDA".
            timeframe: One of the keys in TIMEFRAME_MAP.
            start:     Inclusive UTC start time.
            end:       Inclusive UTC end time.

        Returns:
            DataFrame with columns [open, high, low, close, volume],
            DatetimeIndex named "timestamp", sorted chronologically,
            de-duplicated by timestamp (keeps last).
        """
        alpaca_tf = TIMEFRAME_MAP.get(timeframe)
        if alpaca_tf is None:
            raise ValueError(
                f"Unsupported timeframe: {timeframe}. "
                f"Valid options: {list(TIMEFRAME_MAP)}"
            )

        request = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=alpaca_tf,
            start=start,
            end=end,
        )

        bars = fetch_with_retry(
            lambda: self._client.get_stock_bars(request),
            context="alpaca_bars",
        )
        df = bars.df

        if df.empty:
            logger.warning("no_bars_returned", symbol=symbol, timeframe=timeframe)
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

        # Alpaca returns a MultiIndex (symbol, timestamp) — flatten to just timestamp
        if isinstance(df.index, pd.MultiIndex):
            df = df.reset_index(level=0, drop=True)

        # Normalize to our canonical DataFrame format
        df.index.name = "timestamp"
        df = df[["open", "high", "low", "close", "volume"]]
        df = df.sort_index()
        df = df[~df.index.duplicated(keep="last")]

        logger.info(
            "bars_fetched",
            symbol=symbol,
            timeframe=timeframe,
            rows=len(df),
            start=str(df.index[0]),
            end=str(df.index[-1]),
        )
        return df

    # -- Phase 2 stubs (news, corporate actions, earnings) --

    def get_news(
        self,
        symbols: list[str],
        start: datetime,
        end: datetime,
    ) -> list[NewsArticle]:
        """Fetch news articles from Alpaca's Benzinga feed. (Phase 2)"""
        return []

    def get_corporate_actions(self, symbol: str) -> list[CorporateAction]:
        """Fetch splits, dividends, and mergers from Alpaca. (Phase 2)"""
        return []

    def get_earnings(self, symbol: str) -> list[EarningsEvent]:
        """Fetch earnings calendar from Alpaca. (Phase 2)"""
        return []
