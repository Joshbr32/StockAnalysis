import time
from datetime import datetime

import pandas as pd
import structlog
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame as AlpacaTimeFrame

from trading.config import get_settings
from trading.data.models import CorporateAction, EarningsEvent, NewsArticle

logger = structlog.get_logger()

TIMEFRAME_MAP = {
    "1min": AlpacaTimeFrame.Minute,
    "5min": AlpacaTimeFrame(5, AlpacaTimeFrame.Minute),
    "15min": AlpacaTimeFrame(15, AlpacaTimeFrame.Minute),
    "1h": AlpacaTimeFrame.Hour,
    "1d": AlpacaTimeFrame.Day,
    "1w": AlpacaTimeFrame.Week,
    "1m": AlpacaTimeFrame.Month,
}


class AlpacaClient:
    """MarketDataClient implementation backed by Alpaca Markets free tier."""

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
        """Fetch OHLCV bars from Alpaca.

        Returns DataFrame with columns: open, high, low, close, volume
        and a DatetimeIndex named 'timestamp'.
        """
        alpaca_tf = TIMEFRAME_MAP.get(timeframe)
        if alpaca_tf is None:
            raise ValueError(f"Unsupported timeframe: {timeframe}. Use one of {list(TIMEFRAME_MAP)}")

        request = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=alpaca_tf,
            start=start,
            end=end,
        )

        bars = self._fetch_with_retry(lambda: self._client.get_stock_bars(request))
        df = bars.df

        if df.empty:
            logger.warning("no_bars_returned", symbol=symbol, timeframe=timeframe)
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

        # Alpaca returns a MultiIndex (symbol, timestamp) — flatten it
        if isinstance(df.index, pd.MultiIndex):
            df = df.reset_index(level=0, drop=True)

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

    def get_news(
        self,
        symbols: list[str],
        start: datetime,
        end: datetime,
    ) -> list[NewsArticle]:
        # Phase 2 — full implementation
        return []

    def get_corporate_actions(self, symbol: str) -> list[CorporateAction]:
        # Phase 2 — full implementation
        return []

    def get_earnings(self, symbol: str) -> list[EarningsEvent]:
        # Phase 2 — full implementation
        return []

    @staticmethod
    def _fetch_with_retry(fn, max_retries: int = 3, base_delay: float = 1.0):
        """Retry with exponential backoff for transient API errors."""
        for attempt in range(max_retries):
            try:
                return fn()
            except Exception as e:
                if attempt == max_retries - 1:
                    raise
                delay = base_delay * (2 ** attempt)
                logger.warning(
                    "alpaca_retry",
                    attempt=attempt + 1,
                    delay=delay,
                    error=str(e),
                )
                time.sleep(delay)
