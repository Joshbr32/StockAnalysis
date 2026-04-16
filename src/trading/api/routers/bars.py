from datetime import datetime

from fastapi import APIRouter, Query

from trading.storage.repositories.bars import BarRepository

router = APIRouter()


@router.get("/{symbol}")
def get_bars(
    symbol: str,
    timeframe: str = Query("1d", description="Bar timeframe: 1min, 5min, 15min, 1h, 1d"),
    start: datetime | None = Query(None),
    end: datetime | None = Query(None),
    limit: int | None = Query(None, le=10000),
):
    repo = BarRepository()
    df = repo.get_bars(symbol.upper(), timeframe, start=start, end=end, limit=limit)

    if df.empty:
        return {"symbol": symbol, "timeframe": timeframe, "bars": []}

    bars = []
    for ts, row in df.iterrows():
        bars.append({
            "timestamp": str(ts),
            "open": row["open"],
            "high": row["high"],
            "low": row["low"],
            "close": row["close"],
            "volume": int(row["volume"]),
        })

    return {
        "symbol": symbol.upper(),
        "timeframe": timeframe,
        "count": len(bars),
        "bars": bars,
    }


@router.get("/{symbol}/latest")
def get_latest_bar(symbol: str, timeframe: str = "1d"):
    repo = BarRepository()
    df = repo.get_bars(symbol.upper(), timeframe, limit=1)

    if df.empty:
        return {"symbol": symbol.upper(), "bar": None}

    row = df.iloc[-1]
    return {
        "symbol": symbol.upper(),
        "bar": {
            "timestamp": str(df.index[-1]),
            "open": row["open"],
            "high": row["high"],
            "low": row["low"],
            "close": row["close"],
            "volume": int(row["volume"]),
        },
    }


@router.get("/")
def list_symbols():
    repo = BarRepository()
    symbols = repo.get_symbols()
    return {"symbols": symbols}
