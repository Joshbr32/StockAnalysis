from datetime import datetime

from fastapi import APIRouter, Query

from trading.storage.repositories.indicators import IndicatorRepository

router = APIRouter()


@router.get("/{symbol}")
def get_indicators(
    symbol: str,
    timeframe: str = Query("1d"),
    names: str = Query("ema_20", description="Comma-separated indicator names"),
    start: datetime | None = Query(None),
    end: datetime | None = Query(None),
):
    repo = IndicatorRepository()
    indicator_names = [n.strip() for n in names.split(",")]
    result = {}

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
def list_available(symbol: str, timeframe: str = "1d"):
    repo = IndicatorRepository()
    names = repo.get_available_indicators(symbol.upper(), timeframe)
    return {"symbol": symbol.upper(), "timeframe": timeframe, "indicators": names}
