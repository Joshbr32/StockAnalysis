"""Symbol detail page — interactive candlestick chart with indicator overlays.

Layout:
  Sidebar: symbol selector, timeframe, lookback period, indicator toggles.
  Main:    summary metrics, Plotly candlestick chart with volume + overlays,
           optional RSI and MACD subplots, raw data expander.

Indicators are loaded from the database when available. If not yet
computed, they're calculated on-the-fly from bar data using pandas-ta
so the chart always renders regardless of compute pipeline state.
"""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pandas_ta as ta
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from trading.config import get_settings
from trading.storage.repositories.bars import BarRepository
from trading.storage.repositories.indicators import IndicatorRepository

# -- Chart colors (consistent across all views) --
COLOR_BULLISH = "#26a69a"   # Green — close >= open
COLOR_BEARISH = "#ef5350"   # Red — close < open
COLOR_EMA20 = "#ffa726"     # Orange
COLOR_EMA50 = "#42a5f5"     # Blue
COLOR_SMA200 = "#ab47bc"    # Purple
COLOR_BBANDS = "rgba(128,128,128,0.5)"
COLOR_MACD_LINE = "#42a5f5"
COLOR_MACD_SIGNAL = "#ffa726"

# Lookback presets for the sidebar selector
_LOOKBACK_OPTIONS: dict[str, int | None] = {
    "1 Week": 7,
    "1 Month": 30,
    "3 Months": 90,
    "6 Months": 180,
    "1 Year": 365,
    "2 Years": 730,
    "All": None,
}


def render_symbol_detail():
    """Render the full symbol detail page with interactive chart."""
    settings = get_settings()
    bar_repo = BarRepository()
    ind_repo = IndicatorRepository()

    # ---- Sidebar controls ----
    symbols = bar_repo.get_symbols() or settings.watchlist
    symbol = st.sidebar.selectbox("Symbol", symbols, index=0)
    timeframe = st.sidebar.selectbox("Timeframe", ["1d", "1h", "15min", "5min", "1min"], index=0)

    lookback_label = st.sidebar.selectbox("Lookback", list(_LOOKBACK_OPTIONS.keys()), index=2)
    lookback_days = _LOOKBACK_OPTIONS[lookback_label]

    st.sidebar.markdown("---")
    st.sidebar.subheader("Indicators")
    show_ema20 = st.sidebar.checkbox("EMA 20", value=True)
    show_ema50 = st.sidebar.checkbox("EMA 50", value=True)
    show_sma200 = st.sidebar.checkbox("SMA 200", value=True)
    show_bbands = st.sidebar.checkbox("Bollinger Bands", value=False)
    show_rsi = st.sidebar.checkbox("RSI (14)", value=False)
    show_macd = st.sidebar.checkbox("MACD", value=False)
    show_volume = st.sidebar.checkbox("Volume", value=True)

    # ---- Load bar data ----
    start = datetime.now(timezone.utc) - timedelta(days=lookback_days) if lookback_days else None
    df = bar_repo.get_bars(symbol, timeframe, start=start)

    if df.empty:
        st.warning(f"No bar data for {symbol} ({timeframe}). Run backfill first.")
        return

    # ---- Header metrics ----
    st.header(f"{symbol} — {timeframe.upper()}")
    _render_metrics(df)

    # ---- Build Plotly chart ----
    fig = _build_chart(
        df, ind_repo, symbol, timeframe,
        show_ema20=show_ema20, show_ema50=show_ema50, show_sma200=show_sma200,
        show_bbands=show_bbands, show_rsi=show_rsi, show_macd=show_macd,
        show_volume=show_volume,
    )
    st.plotly_chart(fig, use_container_width=True)

    # ---- Raw data expander ----
    with st.expander("Raw Data"):
        st.dataframe(df.tail(50).sort_index(ascending=False), use_container_width=True)


# ======================================================================
# Metrics
# ======================================================================

def _render_metrics(df: pd.DataFrame):
    """Display price summary metrics in a 4-column layout."""
    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else latest
    change = latest["close"] - prev["close"]
    change_pct = (change / prev["close"]) * 100 if prev["close"] else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Close", f"${latest['close']:.2f}", f"{change:+.2f} ({change_pct:+.2f}%)")
    col2.metric("High", f"${latest['high']:.2f}")
    col3.metric("Low", f"${latest['low']:.2f}")
    col4.metric("Volume", f"{int(latest['volume']):,}")


# ======================================================================
# Chart construction
# ======================================================================

def _build_chart(
    df: pd.DataFrame,
    ind_repo: IndicatorRepository,
    symbol: str,
    timeframe: str,
    *,
    show_ema20: bool,
    show_ema50: bool,
    show_sma200: bool,
    show_bbands: bool,
    show_rsi: bool,
    show_macd: bool,
    show_volume: bool,
) -> go.Figure:
    """Assemble the full multi-subplot Plotly figure.

    The chart always has a main candlestick subplot. RSI and MACD are
    added as additional rows below when toggled on.
    """
    # Determine subplot layout
    n_rows = 1 + int(show_rsi) + int(show_macd)
    row_heights = [0.7] + [0.15] * (n_rows - 1)

    fig = make_subplots(
        rows=n_rows, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=row_heights,
    )

    # -- Primary candlestick --
    fig.add_trace(
        go.Candlestick(
            x=df.index, open=df["open"], high=df["high"],
            low=df["low"], close=df["close"], name="Price",
            increasing_line_color=COLOR_BULLISH,
            decreasing_line_color=COLOR_BEARISH,
        ),
        row=1, col=1,
    )

    # -- Volume overlay (secondary y-axis, faded bars) --
    if show_volume:
        bar_colors = [
            COLOR_BULLISH if c >= o else COLOR_BEARISH
            for o, c in zip(df["open"], df["close"])
        ]
        fig.add_trace(
            go.Bar(
                x=df.index, y=df["volume"], name="Volume",
                marker_color=bar_colors, opacity=0.3, yaxis="y2",
            ),
            row=1, col=1,
        )

    # -- Moving average overlays --
    if show_ema20:
        _add_line_overlay(fig, ind_repo, df, symbol, timeframe, "ema_20", COLOR_EMA20, 1)
    if show_ema50:
        _add_line_overlay(fig, ind_repo, df, symbol, timeframe, "ema_50", COLOR_EMA50, 1)
    if show_sma200:
        _add_line_overlay(fig, ind_repo, df, symbol, timeframe, "sma_200", COLOR_SMA200, 1)
    if show_bbands:
        _add_bbands_overlay(fig, ind_repo, df, symbol, timeframe, 1)

    # -- Subplots --
    subplot_row = 2
    if show_rsi:
        _add_rsi_subplot(fig, ind_repo, df, symbol, timeframe, subplot_row)
        subplot_row += 1
    if show_macd:
        _add_macd_subplot(fig, ind_repo, df, symbol, timeframe, subplot_row)

    # -- Layout styling --
    fig.update_layout(
        height=700 + (n_rows - 1) * 150,
        template="plotly_dark",
        xaxis_rangeslider_visible=False,
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=60, r=20, t=40, b=40),
        yaxis2=dict(
            overlaying="y", side="right",
            showgrid=False, showticklabels=False,
            range=[0, df["volume"].max() * 4],  # Scale volume to ~25% of chart height
        ) if show_volume else {},
    )

    # Hide weekend gaps on daily charts
    fig.update_xaxes(type="date", rangebreaks=[dict(bounds=["sat", "mon"])])

    return fig


# ======================================================================
# Indicator overlay helpers
# ======================================================================

def _load_or_compute(
    ind_repo: IndicatorRepository,
    df: pd.DataFrame,
    symbol: str,
    timeframe: str,
    name: str,
) -> pd.Series | None:
    """Load an indicator from the DB, falling back to on-the-fly computation.

    This ensures the chart always renders even if the indicator compute
    pipeline hasn't run yet (e.g. right after a fresh backfill).
    """
    series = ind_repo.get_indicator(symbol, timeframe, name)
    if not series.empty:
        return series.reindex(df.index)

    # Fallback: compute from bar data directly
    if "ema" in name:
        length = int(name.split("_")[1])
        result = ta.ema(df["close"], length=length)
    elif "sma" in name:
        length = int(name.split("_")[1])
        result = ta.sma(df["close"], length=length)
    elif name == "rsi_14":
        result = ta.rsi(df["close"], length=14)
    else:
        return None

    return result


def _add_line_overlay(
    fig: go.Figure,
    ind_repo: IndicatorRepository,
    df: pd.DataFrame,
    symbol: str,
    timeframe: str,
    name: str,
    color: str,
    row: int,
):
    """Add a single-line indicator overlay (EMA, SMA) to the chart."""
    series = _load_or_compute(ind_repo, df, symbol, timeframe, name)
    if series is None:
        return
    fig.add_trace(
        go.Scatter(
            x=series.index, y=series.values,
            name=name.upper().replace("_", " "),
            line=dict(color=color, width=1.5),
        ),
        row=row, col=1,
    )


def _add_bbands_overlay(
    fig: go.Figure,
    ind_repo: IndicatorRepository,
    df: pd.DataFrame,
    symbol: str,
    timeframe: str,
    row: int,
):
    """Add Bollinger Bands (upper, mid, lower) as dotted overlays."""
    upper = ind_repo.get_indicator(symbol, timeframe, "bbands_upper")
    lower = ind_repo.get_indicator(symbol, timeframe, "bbands_lower")
    mid = ind_repo.get_indicator(symbol, timeframe, "bbands_mid")

    # Fallback: compute on-the-fly
    if upper.empty or lower.empty:
        bb = ta.bbands(df["close"], length=20, std=2)
        if bb is None:
            return
        for col in bb.columns:
            if "BBU" in col:
                upper = bb[col]
            elif "BBL" in col:
                lower = bb[col]
            elif "BBM" in col:
                mid = bb[col]

    for series, label in [(upper, "BB Upper"), (mid, "BB Mid"), (lower, "BB Lower")]:
        if isinstance(series, pd.Series) and not series.empty:
            fig.add_trace(
                go.Scatter(
                    x=series.index, y=series.values, name=label,
                    line=dict(color=COLOR_BBANDS, width=1, dash="dot"),
                    showlegend=False,
                ),
                row=row, col=1,
            )


def _add_rsi_subplot(
    fig: go.Figure,
    ind_repo: IndicatorRepository,
    df: pd.DataFrame,
    symbol: str,
    timeframe: str,
    row: int,
):
    """Add an RSI subplot with overbought (70) and oversold (30) lines."""
    series = _load_or_compute(ind_repo, df, symbol, timeframe, "rsi_14")
    if series is None:
        return

    fig.add_trace(
        go.Scatter(
            x=series.index, y=series.values, name="RSI(14)",
            line=dict(color=COLOR_EMA20, width=1.5),
        ),
        row=row, col=1,
    )
    fig.add_hline(y=70, line_dash="dash", line_color="red", opacity=0.5, row=row, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="green", opacity=0.5, row=row, col=1)
    fig.update_yaxes(title_text="RSI", range=[0, 100], row=row, col=1)


def _add_macd_subplot(
    fig: go.Figure,
    ind_repo: IndicatorRepository,
    df: pd.DataFrame,
    symbol: str,
    timeframe: str,
    row: int,
):
    """Add a MACD subplot with histogram, MACD line, and signal line."""
    macd_line = ind_repo.get_indicator(symbol, timeframe, "macd_line")
    signal_line = ind_repo.get_indicator(symbol, timeframe, "macd_signal")
    histogram = ind_repo.get_indicator(symbol, timeframe, "macd_histogram")

    # Fallback: compute on-the-fly
    if macd_line.empty:
        macd_df = ta.macd(df["close"], fast=12, slow=26, signal=9)
        if macd_df is None:
            return
        for col in macd_df.columns:
            if "MACDh" in col:
                histogram = macd_df[col]
            elif "MACDs" in col:
                signal_line = macd_df[col]
            else:
                macd_line = macd_df[col]

    # Reindex all series to match bar data range
    for s in [macd_line, signal_line, histogram]:
        if isinstance(s, pd.Series):
            s = s.reindex(df.index)

    # Histogram bars (green/red)
    if isinstance(histogram, pd.Series) and not histogram.empty:
        colors = [COLOR_BULLISH if v >= 0 else COLOR_BEARISH for v in histogram.values]
        fig.add_trace(
            go.Bar(x=histogram.index, y=histogram.values, name="MACD Hist",
                   marker_color=colors, opacity=0.5),
            row=row, col=1,
        )

    # MACD and signal lines
    if isinstance(macd_line, pd.Series) and not macd_line.empty:
        fig.add_trace(
            go.Scatter(x=macd_line.index, y=macd_line.values, name="MACD",
                       line=dict(color=COLOR_MACD_LINE, width=1.5)),
            row=row, col=1,
        )
    if isinstance(signal_line, pd.Series) and not signal_line.empty:
        fig.add_trace(
            go.Scatter(x=signal_line.index, y=signal_line.values, name="Signal",
                       line=dict(color=COLOR_MACD_SIGNAL, width=1.5)),
            row=row, col=1,
        )
    fig.update_yaxes(title_text="MACD", row=row, col=1)
