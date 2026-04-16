from datetime import datetime
from typing import Protocol

from pandas import DataFrame

from trading.data.models import CorporateAction, EarningsEvent, NewsArticle


class MarketDataClient(Protocol):
    """Protocol defining the interface all data vendors must implement."""

    def get_bars(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> DataFrame:
        """Fetch OHLCV bars. Returns DataFrame with columns:
        open, high, low, close, volume, [adjusted_close].
        Index is DatetimeIndex named 'timestamp'.
        """
        ...

    def get_news(
        self,
        symbols: list[str],
        start: datetime,
        end: datetime,
    ) -> list[NewsArticle]:
        ...

    def get_corporate_actions(self, symbol: str) -> list[CorporateAction]:
        ...

    def get_earnings(self, symbol: str) -> list[EarningsEvent]:
        ...
