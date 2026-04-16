"""Indicator computation engine — pandas-ta wrappers with persistence.

Pure functions over bar DataFrames. Results are cached by
(symbol, timeframe, indicator_name, params_hash).
"""

import pandas as pd
import pandas_ta as ta
import structlog

from trading.indicators.registry import INDICATOR_DEFS, get_indicator_def
from trading.storage.repositories.bars import BarRepository
from trading.storage.repositories.indicators import IndicatorRepository

logger = structlog.get_logger()


def compute_indicator(df: pd.DataFrame, indicator_def: dict) -> dict[str, pd.Series]:
    """Compute a single indicator on a bar DataFrame.

    Returns a dict of {name: series} — most indicators produce one series,
    but MACD/BBands/Stoch produce multiple.
    """
    func_name = indicator_def["function"]
    params = indicator_def["default_params"]
    name = indicator_def["name"]

    results = {}

    if func_name == "ema":
        series = ta.ema(df["close"], length=params["length"])
        if series is not None:
            results[name] = series

    elif func_name == "sma":
        series = ta.sma(df["close"], length=params["length"])
        if series is not None:
            results[name] = series

    elif func_name == "rsi":
        series = ta.rsi(df["close"], length=params["length"])
        if series is not None:
            results[name] = series

    elif func_name == "macd":
        macd_df = ta.macd(df["close"], fast=params["fast"], slow=params["slow"], signal=params["signal"])
        if macd_df is not None:
            for col in macd_df.columns:
                suffix = col.split("_")[0].lower()
                results[f"macd_{suffix}"] = macd_df[col]

    elif func_name == "atr":
        series = ta.atr(df["high"], df["low"], df["close"], length=params["length"])
        if series is not None:
            results[name] = series

    elif func_name == "bbands":
        bb_df = ta.bbands(df["close"], length=params["length"], std=params["std"])
        if bb_df is not None:
            for col in bb_df.columns:
                if "BBL" in col:
                    results["bbands_lower"] = bb_df[col]
                elif "BBM" in col:
                    results["bbands_mid"] = bb_df[col]
                elif "BBU" in col:
                    results["bbands_upper"] = bb_df[col]

    elif func_name == "stoch":
        stoch_df = ta.stoch(df["high"], df["low"], df["close"], k=params["k"], d=params["d"], smooth_k=params["smooth_k"])
        if stoch_df is not None:
            for col in stoch_df.columns:
                if "STOCHk" in col:
                    results["stoch_k"] = stoch_df[col]
                elif "STOCHd" in col:
                    results["stoch_d"] = stoch_df[col]

    elif func_name == "roc":
        series = ta.roc(df["close"], length=params["length"])
        if series is not None:
            results[name] = series

    elif func_name == "willr":
        series = ta.willr(df["high"], df["low"], df["close"], length=params["length"])
        if series is not None:
            results[name] = series

    elif func_name == "obv":
        series = ta.obv(df["close"], df["volume"])
        if series is not None:
            results[name] = series

    elif func_name == "vwap":
        series = ta.vwap(df["high"], df["low"], df["close"], df["volume"])
        if series is not None:
            results[name] = series

    return results


def compute_all_indicators(
    symbol: str,
    timeframe: str,
    bar_repo: BarRepository | None = None,
    ind_repo: IndicatorRepository | None = None,
) -> int:
    """Compute and persist all registered indicators for a symbol/timeframe.

    Returns total number of indicator values stored.
    """
    bar_repo = bar_repo or BarRepository()
    ind_repo = ind_repo or IndicatorRepository()

    df = bar_repo.get_bars(symbol, timeframe)
    if df.empty or len(df) < 30:
        logger.warning("insufficient_bars", symbol=symbol, timeframe=timeframe, count=len(df))
        return 0

    total = 0
    for indicator_def in INDICATOR_DEFS:
        try:
            results = compute_indicator(df, indicator_def)
            for ind_name, series in results.items():
                count = ind_repo.upsert_indicators(
                    symbol=symbol,
                    timeframe=timeframe,
                    name=ind_name,
                    series=series,
                    params=indicator_def["default_params"],
                )
                total += count
        except Exception as e:
            logger.error(
                "indicator_compute_failed",
                symbol=symbol,
                indicator=indicator_def["name"],
                error=str(e),
            )

    logger.info("indicators_computed", symbol=symbol, timeframe=timeframe, total_values=total)
    return total


def compute_single_indicator(
    symbol: str,
    timeframe: str,
    indicator_name: str,
    bar_repo: BarRepository | None = None,
    ind_repo: IndicatorRepository | None = None,
) -> int:
    """Compute and persist a single indicator for a symbol/timeframe."""
    bar_repo = bar_repo or BarRepository()
    ind_repo = ind_repo or IndicatorRepository()

    indicator_def = get_indicator_def(indicator_name)
    if indicator_def is None:
        raise ValueError(f"Unknown indicator: {indicator_name}")

    df = bar_repo.get_bars(symbol, timeframe)
    if df.empty:
        return 0

    results = compute_indicator(df, indicator_def)
    total = 0
    for ind_name, series in results.items():
        total += ind_repo.upsert_indicators(
            symbol=symbol,
            timeframe=timeframe,
            name=ind_name,
            series=series,
            params=indicator_def["default_params"],
        )
    return total
