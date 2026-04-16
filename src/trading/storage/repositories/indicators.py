import hashlib
import json
from datetime import datetime

import pandas as pd
import structlog
from sqlalchemy import text
from sqlalchemy.engine import Engine

from trading.storage.db import get_engine

logger = structlog.get_logger()


def compute_params_hash(params: dict) -> str:
    """Deterministic hash of indicator parameters for cache keying."""
    serialized = json.dumps(params, sort_keys=True)
    return hashlib.sha256(serialized.encode()).hexdigest()[:12]


class IndicatorRepository:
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
        """Upsert a pd.Series of indicator values.

        series must have a DatetimeIndex.
        """
        if series.empty:
            return 0

        params_hash = compute_params_hash(params or {})
        rows = []
        for ts, value in series.items():
            if pd.notna(value):
                rows.append({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "ts": ts,
                    "name": name,
                    "value": float(value),
                    "params_hash": params_hash,
                })

        if not rows:
            return 0

        upsert_sql = text("""
            INSERT INTO indicators (symbol, timeframe, ts, name, value, params_hash)
            VALUES (:symbol, :timeframe, :ts, :name, :value, :params_hash)
            ON CONFLICT (symbol, timeframe, ts, name, params_hash)
            DO UPDATE SET value = EXCLUDED.value
        """)

        with self._engine.connect() as conn:
            conn.execute(upsert_sql, rows)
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
        """Read a single indicator series from the database."""
        conditions = [
            "symbol = :symbol",
            "timeframe = :timeframe",
            "name = :name",
        ]
        query_params: dict = {
            "symbol": symbol,
            "timeframe": timeframe,
            "name": name,
        }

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
            df = pd.read_sql(text(query), conn, params=query_params, index_col="ts", parse_dates=["ts"])

        if df.empty:
            return pd.Series(dtype=float)

        series = df["value"]
        series.index.name = "timestamp"
        return series

    def get_available_indicators(self, symbol: str, timeframe: str) -> list[str]:
        """List distinct indicator names stored for a symbol/timeframe."""
        query = text("""
            SELECT DISTINCT name FROM indicators
            WHERE symbol = :symbol AND timeframe = :timeframe
            ORDER BY name
        """)
        with self._engine.connect() as conn:
            rows = conn.execute(query, {"symbol": symbol, "timeframe": timeframe}).fetchall()
        return [row[0] for row in rows]
