"""Indicator computation engine — pandas-ta wrappers with a dispatch table.

Design:
  - Each indicator type has a dedicated compute function registered in
    _COMPUTE_DISPATCH. Adding a new indicator = writing one function +
    one registry entry. The engine never needs to be modified.
  - Compute functions are pure: (DataFrame, params, name) -> dict[str, Series].
    Most return a single series; multi-output indicators (MACD, BBands, Stoch)
    return multiple named series.
  - Results are persisted to the indicators hypertable via IndicatorRepository.
  - The engine is invoked by the scheduler after each bar close and can
    also be triggered manually for backfills.
"""

from typing import Callable

import pandas as pd
import pandas_ta as ta
import structlog

from trading.indicators.registry import INDICATOR_DEFS, IndicatorDef, get_indicator_def
from trading.storage.repositories.bars import BarRepository
from trading.storage.repositories.indicators import IndicatorRepository

logger = structlog.get_logger()

# Minimum number of bars required before indicators are meaningful
_MIN_BARS = 30

# Type alias for compute functions:
#   (df, params, name) -> {output_name: series}
ComputeFn = Callable[[pd.DataFrame, dict, str], dict[str, pd.Series]]


# ======================================================================
# Compute functions — one per indicator type
# ======================================================================

def _compute_ema(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """Exponential Moving Average of close prices."""
    result = ta.ema(df["close"], length=params["length"])
    return {name: result} if result is not None else {}


def _compute_sma(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """Simple Moving Average of close prices."""
    result = ta.sma(df["close"], length=params["length"])
    return {name: result} if result is not None else {}


def _compute_rsi(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """Relative Strength Index (0-100 momentum oscillator)."""
    result = ta.rsi(df["close"], length=params["length"])
    return {name: result} if result is not None else {}


def _compute_macd(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """MACD: returns three series — MACD line, signal line, histogram."""
    macd_df = ta.macd(df["close"], fast=params["fast"], slow=params["slow"], signal=params["signal"])
    if macd_df is None:
        return {}
    outputs = {}
    for col in macd_df.columns:
        if "MACDh" in col:
            outputs["macd_histogram"] = macd_df[col]
        elif "MACDs" in col:
            outputs["macd_signal"] = macd_df[col]
        else:
            outputs["macd_line"] = macd_df[col]
    return outputs


def _compute_atr(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """Average True Range (volatility measure)."""
    result = ta.atr(df["high"], df["low"], df["close"], length=params["length"])
    return {name: result} if result is not None else {}


def _compute_bbands(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """Bollinger Bands: returns upper, mid, and lower bands."""
    bb_df = ta.bbands(df["close"], length=params["length"], std=params["std"])
    if bb_df is None:
        return {}
    outputs = {}
    for col in bb_df.columns:
        if "BBU" in col:
            outputs["bbands_upper"] = bb_df[col]
        elif "BBM" in col:
            outputs["bbands_mid"] = bb_df[col]
        elif "BBL" in col:
            outputs["bbands_lower"] = bb_df[col]
    return outputs


def _compute_stoch(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """Stochastic Oscillator: returns %K and %D lines."""
    stoch_df = ta.stoch(
        df["high"], df["low"], df["close"],
        k=params["k"], d=params["d"], smooth_k=params["smooth_k"],
    )
    if stoch_df is None:
        return {}
    outputs = {}
    for col in stoch_df.columns:
        if "STOCHk" in col:
            outputs["stoch_k"] = stoch_df[col]
        elif "STOCHd" in col:
            outputs["stoch_d"] = stoch_df[col]
    return outputs


def _compute_roc(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """Rate of Change (momentum as percentage)."""
    result = ta.roc(df["close"], length=params["length"])
    return {name: result} if result is not None else {}


def _compute_willr(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """Williams %R (momentum oscillator, -100 to 0)."""
    result = ta.willr(df["high"], df["low"], df["close"], length=params["length"])
    return {name: result} if result is not None else {}


def _compute_obv(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """On-Balance Volume (cumulative volume flow)."""
    result = ta.obv(df["close"], df["volume"])
    return {name: result} if result is not None else {}


def _compute_vwap(df: pd.DataFrame, params: dict, name: str) -> dict[str, pd.Series]:
    """Volume Weighted Average Price."""
    result = ta.vwap(df["high"], df["low"], df["close"], df["volume"])
    return {name: result} if result is not None else {}


# ======================================================================
# Dispatch table — maps function keys to compute callables.
# To add a new indicator: write a function above, add it here.
# ======================================================================

_COMPUTE_DISPATCH: dict[str, ComputeFn] = {
    "ema":    _compute_ema,
    "sma":    _compute_sma,
    "rsi":    _compute_rsi,
    "macd":   _compute_macd,
    "atr":    _compute_atr,
    "bbands": _compute_bbands,
    "stoch":  _compute_stoch,
    "roc":    _compute_roc,
    "willr":  _compute_willr,
    "obv":    _compute_obv,
    "vwap":   _compute_vwap,
}


# ======================================================================
# Public API
# ======================================================================

def compute_indicator(df: pd.DataFrame, indicator_def: IndicatorDef) -> dict[str, pd.Series]:
    """Compute a single indicator on a bar DataFrame.

    Looks up the compute function from the dispatch table and calls it.
    Returns a dict of {output_name: series} — most indicators produce
    one series, but MACD/BBands/Stoch produce multiple.

    Args:
        df:            Bar DataFrame with columns [open, high, low, close, volume].
        indicator_def: Definition from the indicator registry.

    Returns:
        Dict mapping output name(s) to computed pd.Series.
        Empty dict if the function key is not in the dispatch table.
    """
    compute_fn = _COMPUTE_DISPATCH.get(indicator_def.function)
    if compute_fn is None:
        logger.error("unknown_indicator_function", function=indicator_def.function)
        return {}
    return compute_fn(df, indicator_def.default_params, indicator_def.name)


def compute_all_indicators(
    symbol: str,
    timeframe: str,
    bar_repo: BarRepository | None = None,
    ind_repo: IndicatorRepository | None = None,
) -> int:
    """Compute and persist ALL registered indicators for a symbol/timeframe.

    Reads bars once, then iterates through the indicator registry,
    computing and upserting each. Errors on individual indicators are
    logged and skipped — partial success is fine.

    Args:
        symbol:    Ticker symbol.
        timeframe: Bar interval, e.g. "1d".
        bar_repo:  Bar repository (created if None).
        ind_repo:  Indicator repository (created if None).

    Returns:
        Total number of indicator values stored across all indicators.
    """
    bar_repo = bar_repo or BarRepository()
    ind_repo = ind_repo or IndicatorRepository()

    # Load bars once — all indicators share the same input
    df = bar_repo.get_bars(symbol, timeframe)
    if df.empty or len(df) < _MIN_BARS:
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
                    params=indicator_def.default_params,
                )
                total += count
        except Exception as e:
            logger.error(
                "indicator_compute_failed",
                symbol=symbol,
                indicator=indicator_def.name,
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
    """Compute and persist a single named indicator.

    Args:
        symbol:         Ticker symbol.
        timeframe:      Bar interval.
        indicator_name: Must match an IndicatorDef.name in the registry.
        bar_repo:       Bar repository (created if None).
        ind_repo:       Indicator repository (created if None).

    Returns:
        Number of indicator values stored.

    Raises:
        ValueError: If indicator_name is not in the registry.
    """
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
            params=indicator_def.default_params,
        )
    return total
