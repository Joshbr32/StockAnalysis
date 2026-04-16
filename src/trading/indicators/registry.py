"""Versioned indicator definitions.

Each indicator is defined as a dict with:
  - name: unique identifier
  - category: trend, momentum, volatility, volume, structure
  - function: callable(df, **params) -> pd.Series or pd.DataFrame
  - default_params: default parameters
  - version: bumped when logic changes (invalidates cached results)
"""

INDICATOR_DEFS = [
    # ---- Trend ----
    {
        "name": "ema_20",
        "category": "trend",
        "function": "ema",
        "default_params": {"length": 20},
        "version": "1",
    },
    {
        "name": "ema_50",
        "category": "trend",
        "function": "ema",
        "default_params": {"length": 50},
        "version": "1",
    },
    {
        "name": "sma_200",
        "category": "trend",
        "function": "sma",
        "default_params": {"length": 200},
        "version": "1",
    },
    {
        "name": "macd",
        "category": "trend",
        "function": "macd",
        "default_params": {"fast": 12, "slow": 26, "signal": 9},
        "version": "1",
    },
    # ---- Momentum ----
    {
        "name": "rsi_14",
        "category": "momentum",
        "function": "rsi",
        "default_params": {"length": 14},
        "version": "1",
    },
    {
        "name": "stoch",
        "category": "momentum",
        "function": "stoch",
        "default_params": {"k": 14, "d": 3, "smooth_k": 3},
        "version": "1",
    },
    {
        "name": "roc_10",
        "category": "momentum",
        "function": "roc",
        "default_params": {"length": 10},
        "version": "1",
    },
    {
        "name": "willr_14",
        "category": "momentum",
        "function": "willr",
        "default_params": {"length": 14},
        "version": "1",
    },
    # ---- Volatility ----
    {
        "name": "atr_14",
        "category": "volatility",
        "function": "atr",
        "default_params": {"length": 14},
        "version": "1",
    },
    {
        "name": "bbands_20",
        "category": "volatility",
        "function": "bbands",
        "default_params": {"length": 20, "std": 2},
        "version": "1",
    },
    # ---- Volume ----
    {
        "name": "obv",
        "category": "volume",
        "function": "obv",
        "default_params": {},
        "version": "1",
    },
    {
        "name": "vwap",
        "category": "volume",
        "function": "vwap",
        "default_params": {},
        "version": "1",
    },
]


def get_indicators_by_category(category: str) -> list[dict]:
    return [d for d in INDICATOR_DEFS if d["category"] == category]


def get_indicator_def(name: str) -> dict | None:
    for d in INDICATOR_DEFS:
        if d["name"] == name:
            return d
    return None
