from datetime import datetime

import pandas as pd
import structlog
import yfinance as yf

from trading.data.models import CorporateAction, EarningsEvent, NewsArticle

logger = structlog.get_logger()

TIMEFRAME_MAP = {
    "1min": "1m",
    "5min": "5m",
    "15min": "15m",
    "1h": "1h",
    "1d": "1d",
    "1w": "1wk",
    "1m": "1mo",
}


class YFinanceClient:
    """Backup MarketDataClient using yfinance. Never primary — fallback only."""

    def get_bars(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> pd.DataFrame:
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

    def get_news(
        self,
        symbols: list[str],
        start: datetime,
        end: datetime,
    ) -> list[NewsArticle]:
        return []

    def get_corporate_actions(self, symbol: str) -> list[CorporateAction]:
        return []

    def get_earnings(self, symbol: str) -> list[EarningsEvent]:
        return []
