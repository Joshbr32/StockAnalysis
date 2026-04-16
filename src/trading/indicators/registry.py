"""Versioned indicator definitions — the single source of truth for what gets computed.

Each indicator is defined as an IndicatorDef dataclass with:
  - name:           Unique identifier used in the DB and UI (e.g. "ema_20").
  - category:       Grouping for UI display (trend, momentum, volatility, volume).
  - function:       Key into the dispatch table in compute.py.
  - default_params: Default parameter dict passed to the compute function.
  - version:        Bumped when computation logic changes — invalidates cached results.

Adding a new indicator:
  1. Add an IndicatorDef to INDICATOR_DEFS below.
  2. Add a compute function in compute.py and register it in _COMPUTE_DISPATCH.
  3. Bump version if you change an existing indicator's math.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class IndicatorDef:
    """Immutable definition of a technical indicator."""

    name: str
    category: str  # "trend" | "momentum" | "volatility" | "volume"
    function: str  # Key into compute._COMPUTE_DISPATCH
    default_params: dict = field(default_factory=dict)
    version: str = "1"


# ======================================================================
# Indicator Registry — add new indicators here
# ======================================================================

INDICATOR_DEFS: list[IndicatorDef] = [
    # ---- Trend ----
    IndicatorDef(name="ema_20",  category="trend", function="ema",  default_params={"length": 20}),
    IndicatorDef(name="ema_50",  category="trend", function="ema",  default_params={"length": 50}),
    IndicatorDef(name="sma_200", category="trend", function="sma",  default_params={"length": 200}),
    IndicatorDef(name="macd",    category="trend", function="macd", default_params={"fast": 12, "slow": 26, "signal": 9}),

    # ---- Momentum ----
    IndicatorDef(name="rsi_14",  category="momentum", function="rsi",   default_params={"length": 14}),
    IndicatorDef(name="stoch",   category="momentum", function="stoch", default_params={"k": 14, "d": 3, "smooth_k": 3}),
    IndicatorDef(name="roc_10",  category="momentum", function="roc",   default_params={"length": 10}),
    IndicatorDef(name="willr_14", category="momentum", function="willr", default_params={"length": 14}),

    # ---- Volatility ----
    IndicatorDef(name="atr_14",    category="volatility", function="atr",    default_params={"length": 14}),
    IndicatorDef(name="bbands_20", category="volatility", function="bbands", default_params={"length": 20, "std": 2}),

    # ---- Volume ----
    IndicatorDef(name="obv",  category="volume", function="obv"),
    IndicatorDef(name="vwap", category="volume", function="vwap"),
]

# Pre-built lookup index for O(1) access by name
_DEFS_BY_NAME: dict[str, IndicatorDef] = {d.name: d for d in INDICATOR_DEFS}


def get_indicator_def(name: str) -> IndicatorDef | None:
    """Look up an indicator definition by name. Returns None if not found."""
    return _DEFS_BY_NAME.get(name)


def get_indicators_by_category(category: str) -> list[IndicatorDef]:
    """Return all indicator definitions in a given category."""
    return [d for d in INDICATOR_DEFS if d.category == category]
