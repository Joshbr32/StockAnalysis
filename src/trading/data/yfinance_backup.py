"""Yahoo Finance backup client — fallback data source only.

yfinance is an unofficial Yahoo Finance scraper that has become
increasingly unreliable (rate-limiting, gating, intermittent breakage).
This client exists solely as a gap-filler when Alpaca is unavailable.

NEVER used as primary. Behind the same MarketDataClient interface
so it's a transparent fallback, not a dependency.
"""

from datetime import datetime

import pandas as pd
import structlog
import yfinance as yf

from trading.data.models import CorporateAction, EarningsEvent, NewsArticle

logger = structlog.get_logger()

# Maps our canonical timeframe strings to yfinance interval strings.
TIMEFRAME_MAP: dict[str, str] = {
    "1min": "1m",
    "5min": "5m",
    "15min": "15m",
    "1h": "1h",
    "1d": "1d",
    "1w": "1wk",
    "1m": "1mo",
}


class YFinanceClient:
    """Backup MarketDataClient using yfinance.

    Role: cross-check Alpaca corporate actions, fill gaps during Alpaca
    outages, pull supplementary fundamentals. Never the primary source.
    """

    def get_bars(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> pd.DataFrame:
        """Fetch OHLCV bars from Yahoo Finance.

        Args:
            symbol:    Ticker symbol, e.g. "NVDA".
            timeframe: One of the keys in TIMEFRAME_MAP.
            start:     Inclusive start date.
            end:       Inclusive end date.

        Returns:
            DataFrame with columns [open, high, low, close, volume],
            DatetimeIndex named "timestamp". Empty DataFrame on failure.
        """
        yf_interval = TIMEFRAME_MAP.get(timeframe)
        if yf_interval is None:
            raise ValueError(f"Unsupported timeframe: {timeframe}")

        ticker = yf.Ticker(symbol)
        df = ticker.history(
            start=start.strftime("%Y-%m-%d"),
            end=end.strftime("%Y-%m-%d"),
            interval=yf_interval,
        )

        if df.empty:
            logger.warning("yfinance_no_bars", symbol=symbol, timeframe=timeframe)
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

        # Normalize Yahoo's PascalCase columns to our lowercase convention
        df = df.rename(columns={
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Volume": "volume",
        })
        df.index.name = "timestamp"
        df = df[["open", "high", "low", "close", "volume"]]
        df = df.sort_index()

        logger.info("yfinance_bars_fetched", symbol=symbol, rows=len(df))
        return df

    # -- Stubs for protocol compliance --

    def get_news(self, symbols: list[str], start: datetime, end: datetime) -> list[NewsArticle]:
        """Not supported by yfinance."""
        return []

    def get_corporate_actions(self, symbol: str) -> list[CorporateAction]:
        """Not yet implemented — planned for Phase 2 gap-filling."""
        return []

    def get_earnings(self, symbol: str) -> list[EarningsEvent]:
        """Not yet implemented — planned for Phase 2 gap-filling."""
        return []
