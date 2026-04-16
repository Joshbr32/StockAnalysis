"""Repository for computed indicator values (the indicators hypertable).

Indicators are keyed by (symbol, timeframe, timestamp, name, params_hash)
so multiple parameterizations of the same indicator type can coexist
(e.g. EMA(20) and EMA(50) are both "ema" with different params_hash).
"""

import hashlib
import json
from datetime import datetime

import pandas as pd
import structlog
from sqlalchemy import text
from sqlalchemy.engine import Engine

from trading.storage.db import get_engine

logger = structlog.get_logger()

# Parameterized upsert for indicator values.
_UPSERT_SQL = text("""
    INSERT INTO indicators (symbol, timeframe, ts, name, value, params_hash)
    VALUES (:symbol, :timeframe, :ts, :name, :value, :params_hash)
    ON CONFLICT (symbol, timeframe, ts, name, params_hash)
    DO UPDATE SET value = EXCLUDED.value
""")


def compute_params_hash(params: dict) -> str:
    """Create a deterministic 12-char hash of indicator parameters.

    Used as a cache key so that changing parameters (e.g. EMA length
    from 20 to 50) produces a different hash, avoiding collisions in
    the indicators table.

    Args:
        params: Indicator parameter dict, e.g. {"length": 20}.

    Returns:
        12-character hex string derived from SHA-256.
    """
    serialized = json.dumps(params, sort_keys=True)
    return hashlib.sha256(serialized.encode()).hexdigest()[:12]


class IndicatorRepository:
    """Data access layer for the indicators hypertable.

    Stores and retrieves time-indexed indicator values (e.g. RSI, EMA).
    Each indicator is identified by (name, params_hash) so multiple
    configurations of the same indicator type are independent.
    """

    def __init__(self, engine: Engine | None = None):
        self._engine = engine or get_engine()

    def upsert_indicators(
        self,
        symbol: str,
        timeframe: str,
        name: str,
        series: pd.Series,
        params: dict | None = None,
    ) -> int:
        """Bulk upsert a pd.Series of indicator values.

        Args:
            symbol:    Ticker symbol.
            timeframe: Bar interval the indicator was computed on.
            name:      Indicator name, e.g. "ema_20", "rsi_14".
            series:    pd.Series with DatetimeIndex — NaN values are skipped.
            params:    Indicator parameters used for cache-key hashing.

        Returns:
            Number of non-NaN values upserted.
        """
        if series.empty:
            return 0

        params_hash = compute_params_hash(params or {})

        # Drop NaN values before building rows (indicators produce NaN
        # for the warm-up period at the start of the series).
        clean = series.dropna()
        if clean.empty:
            return 0

        rows = [
            {
                "symbol": symbol,
                "timeframe": timeframe,
                "ts": ts,
                "name": name,
                "value": float(value),
                "params_hash": params_hash,
            }
            for ts, value in clean.items()
        ]

        with self._engine.connect() as conn:
            conn.execute(_UPSERT_SQL, rows)
            conn.commit()

        logger.info(
            "indicators_upserted",
            symbol=symbol,
            timeframe=timeframe,
            name=name,
            count=len(rows),
        )
        return len(rows)

    def get_indicator(
        self,
        symbol: str,
        timeframe: str,
        name: str,
        start: datetime | None = None,
        end: datetime | None = None,
        params: dict | None = None,
    ) -> pd.Series:
        """Read a single indicator series from the database.

        Args:
            symbol:    Ticker symbol.
            timeframe: Bar interval.
            name:      Indicator name, e.g. "ema_20".
            start:     Optional inclusive start time filter.
            end:       Optional inclusive end time filter.
            params:    If provided, filters by params_hash for exact match.

        Returns:
            pd.Series with DatetimeIndex named "timestamp".
            Empty Series (dtype=float) if no data found.
        """
        conditions = ["symbol = :symbol", "timeframe = :timeframe", "name = :name"]
        query_params: dict = {"symbol": symbol, "timeframe": timeframe, "name": name}

        if params:
            conditions.append("params_hash = :params_hash")
            query_params["params_hash"] = compute_params_hash(params)
        if start:
            conditions.append("ts >= :start")
            query_params["start"] = start
        if end:
            conditions.append("ts <= :end")
            query_params["end"] = end

        where = " AND ".join(conditions)
        query = f"SELECT ts, value FROM indicators WHERE {where} ORDER BY ts"

        with self._engine.connect() as conn:
            df = pd.read_sql(
                text(query), conn, params=query_params, index_col="ts", parse_dates=["ts"]
            )

        if df.empty:
            return pd.Series(dtype=float)

        series = df["value"]
        series.index.name = "timestamp"
        return series

    def get_available_indicators(self, symbol: str, timeframe: str) -> list[str]:
        """List all indicator names stored for a given symbol/timeframe.

        Returns:
            Sorted list of indicator name strings, e.g. ["ema_20", "rsi_14"].
        """
        query = text("""
            SELECT DISTINCT name FROM indicators
            WHERE symbol = :symbol AND timeframe = :timeframe
            ORDER BY name
        """)
        with self._engine.connect() as conn:
            rows = conn.execute(query, {"symbol": symbol, "timeframe": timeframe}).fetchall()
        return [row[0] for row in rows]
