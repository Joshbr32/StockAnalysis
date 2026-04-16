"""FRED (Federal Reserve Economic Data) client for macro indicators.

Provides VIX, Treasury yields, Dollar index, CPI, unemployment, and
Fed Funds rate. These become exogenous features for the forecast models
in Phase 4 and context for event correlation in Phase 2.

Free, stable, no practical rate limits at our scale.
API key: https://fred.stlouisfed.org/docs/api/api_key.html
"""

from datetime import datetime

import pandas as pd
import structlog

from trading.config import get_settings

logger = structlog.get_logger()

# FRED series IDs mapped to human-readable names.
# Each series is fetched independently and joined into a single DataFrame.
MACRO_SERIES: dict[str, str] = {
    "VIXCLS": "VIX",                  # CBOE Volatility Index (daily)
    "DGS10": "10Y Treasury Yield",    # 10-Year Treasury Constant Maturity Rate
    "DTWEXBGS": "Dollar Index",       # Trade-Weighted US Dollar Index
    "CPIAUCSL": "CPI",                # Consumer Price Index (monthly)
    "UNRATE": "Unemployment Rate",    # Civilian Unemployment Rate (monthly)
    "FEDFUNDS": "Fed Funds Rate",     # Effective Federal Funds Rate (monthly)
}


class FredClient:
    """Client for Federal Reserve Economic Data (FRED).

    Wraps the fredapi library. Degrades gracefully if no API key is
    configured — all methods return empty results instead of raising.

    Args:
        api_key: FRED API key. Falls back to settings if None.
    """

    def __init__(self, api_key: str | None = None):
        settings = get_settings()
        key = api_key or settings.fred_api_key
        if not key:
            logger.warning("fred_no_api_key", msg="FRED client disabled — no API key set")
            self._fred = None
            return

        from fredapi import Fred
        self._fred = Fred(api_key=key)

    @property
    def is_available(self) -> bool:
        """True if the FRED client has a valid API key configured."""
        return self._fred is not None

    def get_series(
        self,
        series_id: str,
        start: datetime,
        end: datetime,
    ) -> pd.Series:
        """Fetch a single FRED time series.

        Args:
            series_id: FRED series identifier, e.g. "VIXCLS".
            start:     Observation start date.
            end:       Observation end date.

        Returns:
            pd.Series with DatetimeIndex. Empty Series if unavailable.
        """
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
        """Fetch all tracked macro series and join into a single DataFrame.

        Each column is named after the human-readable label in MACRO_SERIES.
        Missing series are logged as warnings and skipped (partial results
        are still returned).

        Returns:
            DataFrame with DatetimeIndex and one column per series.
            Empty DataFrame if FRED is not configured.
        """
        if self._fred is None:
            return pd.DataFrame()

        frames: dict[str, pd.Series] = {}
        for series_id, label in MACRO_SERIES.items():
            try:
                frames[label] = self.get_series(series_id, start, end)
            except Exception as e:
                logger.warning("fred_series_failed", series=series_id, error=str(e))

        if not frames:
            return pd.DataFrame()

        return pd.DataFrame(frames)
