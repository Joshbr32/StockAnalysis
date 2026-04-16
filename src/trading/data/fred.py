from datetime import datetime

import pandas as pd
import structlog

from trading.config import get_settings

logger = structlog.get_logger()

# Key FRED series for market analysis
MACRO_SERIES = {
    "VIXCLS": "VIX",
    "DGS10": "10Y Treasury Yield",
    "DTWEXBGS": "Trade-Weighted Dollar Index",
    "CPIAUCSL": "CPI",
    "UNRATE": "Unemployment Rate",
    "FEDFUNDS": "Fed Funds Rate",
}


class FredClient:
    """Client for Federal Reserve Economic Data (FRED)."""

    def __init__(self, api_key: str | None = None):
        settings = get_settings()
        key = api_key or settings.fred_api_key
        if not key:
            logger.warning("fred_no_api_key", msg="FRED client disabled — no API key")
            self._fred = None
            return

        from fredapi import Fred
        self._fred = Fred(api_key=key)

    def get_series(
        self,
        series_id: str,
        start: datetime,
        end: datetime,
    ) -> pd.Series:
        if self._fred is None:
            return pd.Series(dtype=float)

        data = self._fred.get_series(
            series_id,
            observation_start=start,
            observation_end=end,
        )
        logger.info("fred_series_fetched", series=series_id, rows=len(data))
        return data

    def get_all_macro(
        self,
        start: datetime,
        end: datetime,
    ) -> pd.DataFrame:
        if self._fred is None:
            return pd.DataFrame()

        frames = {}
        for series_id, label in MACRO_SERIES.items():
            try:
                frames[label] = self.get_series(series_id, start, end)
            except Exception as e:
                logger.warning("fred_series_failed", series=series_id, error=str(e))

        if not frames:
            return pd.DataFrame()

        return pd.DataFrame(frames)
