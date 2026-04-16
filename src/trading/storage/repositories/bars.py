"""Repository for OHLCV bar data (the bars hypertable).

Handles all reads and writes for price bars. Uses bulk upserts with
executemany for performance — avoids iterrows() which is orders of
magnitude slower on large DataFrames.

Usage:
    repo = BarRepository()
    df = alpaca_client.get_bars("NVDA", "1d", start, end)
    repo.upsert_bars("NVDA", "1d", df)

    # Read back
    bars = repo.get_bars("NVDA", "1d", limit=100)
"""

from datetime import datetime

import pandas as pd
import structlog
from sqlalchemy import text
from sqlalchemy.engine import Engine

from trading.storage.db import get_engine

logger = structlog.get_logger()

# Parameterized upsert — ON CONFLICT updates all price fields.
# Uses executemany (batch) for performance.
_UPSERT_SQL = text("""
    INSERT INTO bars (symbol, timeframe, ts, open, high, low, close, volume, adjusted_close)
    VALUES (:symbol, :timeframe, :ts, :open, :high, :low, :close, :volume, :adjusted_close)
    ON CONFLICT (symbol, timeframe, ts)
    DO UPDATE SET
        open = EXCLUDED.open,
        high = EXCLUDED.high,
        low = EXCLUDED.low,
        close = EXCLUDED.close,
        volume = EXCLUDED.volume,
        adjusted_close = EXCLUDED.adjusted_close
""")


class BarRepository:
    """Data access layer for the bars hypertable.

    Each instance holds a reference to a SQLAlchemy Engine.
    Default engine is the app-wide singleton; inject a different
    one for testing.
    """

    def __init__(self, engine: Engine | None = None):
        self._engine = engine or get_engine()

    def upsert_bars(self, symbol: str, timeframe: str, df: pd.DataFrame) -> int:
        """Bulk upsert a DataFrame of bars into the database.

        Args:
            symbol:    Ticker symbol, e.g. "NVDA".
            timeframe: Bar interval, e.g. "1d", "1min".
            df:        DataFrame with DatetimeIndex named "timestamp" and
                       columns [open, high, low, close, volume].

        Returns:
            Number of rows upserted.

        Performance:
            Uses vectorized DataFrame operations to build the row dicts
            instead of iterrows(), then executemany for a single round-trip.
        """
        if df.empty:
            return 0

        # Build row list using vectorized reset_index + to_dict (10-50x faster than iterrows)
        records = df.reset_index().rename(columns={df.index.name or "index": "ts"})
        records["symbol"] = symbol
        records["timeframe"] = timeframe
        records["adjusted_close"] = records.get("adjusted_close", records["close"])

        # Ensure correct types for the DB driver
        records["volume"] = records["volume"].astype(int)
        rows = records[
            ["symbol", "timeframe", "ts", "open", "high", "low", "close", "volume", "adjusted_close"]
        ].to_dict("records")

        with self._engine.connect() as conn:
            conn.execute(_UPSERT_SQL, rows)
            conn.commit()

        logger.info("bars_upserted", symbol=symbol, timeframe=timeframe, count=len(rows))
        return len(rows)

    def get_bars(
        self,
        symbol: str,
        timeframe: str,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int | None = None,
    ) -> pd.DataFrame:
        """Read bars from the database.

        Args:
            symbol:    Ticker symbol.
            timeframe: Bar interval.
            start:     Optional inclusive start time filter.
            end:       Optional inclusive end time filter.
            limit:     Optional max rows to return (applied after ORDER BY ts).

        Returns:
            DataFrame with columns [open, high, low, close, volume, adjusted_close],
            DatetimeIndex named "timestamp". Empty DataFrame if no data.
        """
        conditions = ["symbol = :symbol", "timeframe = :timeframe"]
        params: dict = {"symbol": symbol, "timeframe": timeframe}

        if start:
            conditions.append("ts >= :start")
            params["start"] = start
        if end:
            conditions.append("ts <= :end")
            params["end"] = end

        where = " AND ".join(conditions)
        query = (
            f"SELECT ts, open, high, low, close, volume, adjusted_close "
            f"FROM bars WHERE {where} ORDER BY ts"
        )
        if limit:
            query += f" LIMIT {limit}"

        with self._engine.connect() as conn:
            df = pd.read_sql(text(query), conn, params=params, index_col="ts", parse_dates=["ts"])

        df.index.name = "timestamp"
        return df

    def get_latest_timestamp(self, symbol: str, timeframe: str) -> datetime | None:
        """Return the most recent bar timestamp, or None if no data exists."""
        query = text(
            "SELECT MAX(ts) FROM bars WHERE symbol = :symbol AND timeframe = :timeframe"
        )
        with self._engine.connect() as conn:
            result = conn.execute(query, {"symbol": symbol, "timeframe": timeframe}).scalar()
        return result

    def get_symbols(self) -> list[str]:
        """Return all distinct symbols that have bar data, sorted alphabetically."""
        query = text("SELECT DISTINCT symbol FROM bars ORDER BY symbol")
        with self._engine.connect() as conn:
            rows = conn.execute(query).fetchall()
        return [row[0] for row in rows]

    def get_bar_count(self, symbol: str, timeframe: str) -> int:
        """Return total bar count for a symbol/timeframe pair."""
        query = text(
            "SELECT COUNT(*) FROM bars WHERE symbol = :symbol AND timeframe = :timeframe"
        )
        with self._engine.connect() as conn:
            return conn.execute(query, {"symbol": symbol, "timeframe": timeframe}).scalar() or 0
