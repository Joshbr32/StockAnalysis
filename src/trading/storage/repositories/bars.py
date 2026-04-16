from datetime import datetime

import pandas as pd
import structlog
from sqlalchemy import text
from sqlalchemy.engine import Engine

from trading.storage.db import get_engine

logger = structlog.get_logger()


class BarRepository:
    def __init__(self, engine: Engine | None = None):
        self._engine = engine or get_engine()

    def upsert_bars(self, symbol: str, timeframe: str, df: pd.DataFrame) -> int:
        """Upsert a DataFrame of bars into the bars table.

        df must have a DatetimeIndex named 'timestamp' and columns:
        open, high, low, close, volume.
        Returns the number of rows upserted.
        """
        if df.empty:
            return 0

        rows = []
        for ts, row in df.iterrows():
            rows.append({
                "symbol": symbol,
                "timeframe": timeframe,
                "ts": ts,
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": int(row["volume"]),
                "adjusted_close": float(row.get("adjusted_close", row["close"])),
            })

        upsert_sql = text("""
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

        with self._engine.connect() as conn:
            conn.execute(upsert_sql, rows)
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
        """Read bars from the database, returned as a DataFrame with DatetimeIndex."""
        conditions = ["symbol = :symbol", "timeframe = :timeframe"]
        params: dict = {"symbol": symbol, "timeframe": timeframe}

        if start:
            conditions.append("ts >= :start")
            params["start"] = start
        if end:
            conditions.append("ts <= :end")
            params["end"] = end

        where = " AND ".join(conditions)
        query = f"SELECT ts, open, high, low, close, volume, adjusted_close FROM bars WHERE {where} ORDER BY ts"

        if limit:
            query += f" LIMIT {limit}"

        with self._engine.connect() as conn:
            df = pd.read_sql(text(query), conn, params=params, index_col="ts", parse_dates=["ts"])

        df.index.name = "timestamp"
        return df

    def get_latest_timestamp(self, symbol: str, timeframe: str) -> datetime | None:
        """Get the most recent bar timestamp for a symbol/timeframe."""
        query = text("""
            SELECT MAX(ts) as latest
            FROM bars
            WHERE symbol = :symbol AND timeframe = :timeframe
        """)

        with self._engine.connect() as conn:
            result = conn.execute(query, {"symbol": symbol, "timeframe": timeframe}).fetchone()

        return result[0] if result and result[0] else None

    def get_symbols(self) -> list[str]:
        """Return all distinct symbols in the bars table."""
        query = text("SELECT DISTINCT symbol FROM bars ORDER BY symbol")
        with self._engine.connect() as conn:
            rows = conn.execute(query).fetchall()
        return [row[0] for row in rows]

    def get_bar_count(self, symbol: str, timeframe: str) -> int:
        """Return the total number of bars for a symbol/timeframe."""
        query = text("""
            SELECT COUNT(*) FROM bars
            WHERE symbol = :symbol AND timeframe = :timeframe
        """)
        with self._engine.connect() as conn:
            result = conn.execute(query, {"symbol": symbol, "timeframe": timeframe}).fetchone()
        return result[0] if result else 0
