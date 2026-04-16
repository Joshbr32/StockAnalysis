"""REST endpoints for computed indicator data.

Provides read access to the indicators hypertable. Supports fetching
multiple indicators in a single request via comma-separated names.

Endpoints:
  GET /api/indicators/{symbol}           — Fetch indicator values.
  GET /api/indicators/{symbol}/available — List stored indicator names.
"""

from datetime import datetime

from fastapi import APIRouter, Query

from trading.storage.repositories.indicators import IndicatorRepository

router = APIRouter()


@router.get("/{symbol}")
def get_indicators(
    symbol: str,
    timeframe: str = Query("1d", description="Bar interval the indicators were computed on"),
    names: str = Query("ema_20", description="Comma-separated indicator names, e.g. 'ema_20,rsi_14'"),
    start: datetime | None = Query(None, description="Inclusive start time (ISO 8601)"),
    end: datetime | None = Query(None, description="Inclusive end time (ISO 8601)"),
):
    """Fetch one or more indicator series for a symbol.

    Returns a dict of {indicator_name: [{timestamp, value}, ...]} for
    each requested indicator. Missing indicators return empty lists.
    """
    repo = IndicatorRepository()
    indicator_names = [n.strip() for n in names.split(",")]
    result: dict[str, list] = {}

    for name in indicator_names:
        series = repo.get_indicator(symbol.upper(), timeframe, name, start=start, end=end)
        if not series.empty:
            result[name] = [
                {"timestamp": str(ts), "value": v}
                for ts, v in series.items()
            ]
        else:
            result[name] = []

    return {
        "symbol": symbol.upper(),
        "timeframe": timeframe,
        "indicators": result,
    }


@router.get("/{symbol}/available")
def list_available(
    symbol: str,
    timeframe: str = Query("1d", description="Bar interval"),
):
    """List all indicator names that have been computed for a symbol/timeframe."""
    repo = IndicatorRepository()
    names = repo.get_available_indicators(symbol.upper(), timeframe)
    return {"symbol": symbol.upper(), "timeframe": timeframe, "indicators": names}
