"""Protocol (interface) for all market data vendors.

Every data source (Alpaca, yfinance, FRED) implements this protocol so
the ingestion layer can swap vendors without changing any business logic.
See the architecture doc Section 6.1 for the full rationale.

Usage:
    def fetch(client: MarketDataClient, symbol: str) -> pd.DataFrame:
        return client.get_bars(symbol, "1d", start, end)

    # Works with AlpacaClient, YFinanceClient, or any future vendor
    fetch(AlpacaClient(), "NVDA")
"""

from datetime import datetime
from typing import Protocol

from pandas import DataFrame

from trading.data.models import CorporateAction, EarningsEvent, NewsArticle


class MarketDataClient(Protocol):
    """Structural interface that all data vendor clients must satisfy.

    Implementations:
      - AlpacaClient  (primary — free tier, covers most needs)
      - YFinanceClient (fallback only — unreliable, never primary)

    All methods return vendor-agnostic types so callers never
    depend on a specific SDK.
    """

    def get_bars(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> DataFrame:
        """Fetch OHLCV bars for a single symbol within a time range.

        Args:
            symbol:    Ticker symbol, e.g. "NVDA".
            timeframe: Bar interval — one of "1min", "5min", "15min", "1h", "1d".
            start:     Inclusive start time (UTC).
            end:       Inclusive end time (UTC).

        Returns:
            DataFrame with columns [open, high, low, close, volume]
            and a DatetimeIndex named "timestamp". Empty DataFrame if
            no data is available.
        """
        ...

    def get_news(
        self,
        symbols: list[str],
        start: datetime,
        end: datetime,
    ) -> list[NewsArticle]:
        """Fetch news articles mentioning any of the given symbols.

        Returns:
            List of NewsArticle models sorted by timestamp descending.
            Empty list if the vendor doesn't support news.
        """
        ...

    def get_corporate_actions(self, symbol: str) -> list[CorporateAction]:
        """Fetch splits, dividends, and other corporate actions for a symbol.

        Returns:
            List of CorporateAction models sorted by timestamp.
            Empty list if the vendor doesn't support this data.
        """
        ...

    def get_earnings(self, symbol: str) -> list[EarningsEvent]:
        """Fetch historical and upcoming earnings events for a symbol.

        Returns:
            List of EarningsEvent models sorted by report_date.
            Empty list if the vendor doesn't support this data.
        """
        ...
