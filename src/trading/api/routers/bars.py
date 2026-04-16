"""REST endpoints for OHLCV bar data.

Provides read access to the bars hypertable. Used by the Streamlit UI
and available for any programmatic consumer.

Endpoints:
  GET /api/bars/              — List all symbols with bar data.
  GET /api/bars/{symbol}      — Fetch bars with optional time/limit filters.
  GET /api/bars/{symbol}/latest — Fetch the most recent bar for a symbol.
"""

from datetime import datetime

from fastapi import APIRouter, Query

from trading.storage.repositories.bars import BarRepository

router = APIRouter()


@router.get("/")
def list_symbols():
    """Return all symbols that have bar data in the database."""
    repo = BarRepository()
    return {"symbols": repo.get_symbols()}


@router.get("/{symbol}")
def get_bars(
    symbol: str,
    timeframe: str = Query("1d", description="Bar interval: 1min, 5min, 15min, 1h, 1d"),
    start: datetime | None = Query(None, description="Inclusive start time (ISO 8601)"),
    end: datetime | None = Query(None, description="Inclusive end time (ISO 8601)"),
    limit: int | None = Query(None, le=10000, description="Max rows to return"),
):
    """Fetch OHLCV bars for a symbol with optional time range and row limit."""
    repo = BarRepository()
    df = repo.get_bars(symbol.upper(), timeframe, start=start, end=end, limit=limit)

    if df.empty:
        return {"symbol": symbol.upper(), "timeframe": timeframe, "count": 0, "bars": []}

    # Vectorized serialization — reset_index + to_dict is ~50x faster than iterrows
    records = df.reset_index()
    records["timestamp"] = records["timestamp"].astype(str)
    records["volume"] = records["volume"].astype(int)
    bars = records[["timestamp", "open", "high", "low", "close", "volume"]].to_dict("records")

    return {
        "symbol": symbol.upper(),
        "timeframe": timeframe,
        "count": len(bars),
        "bars": bars,
    }


@router.get("/{symbol}/latest")
def get_latest_bar(
    symbol: str,
    timeframe: str = Query("1d", description="Bar interval"),
):
    """Fetch the single most recent bar for a symbol."""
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
