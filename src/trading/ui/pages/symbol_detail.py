"""Symbol detail page — interactive candlestick chart with indicator overlays."""

from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from trading.config import get_settings
from trading.storage.repositories.bars import BarRepository
from trading.storage.repositories.indicators import IndicatorRepository


def render_symbol_detail():
    settings = get_settings()
    bar_repo = BarRepository()
    ind_repo = IndicatorRepository()

    # ---- Sidebar controls ----
    symbols = bar_repo.get_symbols() or settings.watchlist
    symbol = st.sidebar.selectbox("Symbol", symbols, index=0)

    timeframe = st.sidebar.selectbox(
        "Timeframe",
        ["1d", "1h", "15min", "5min", "1min"],
        index=0,
    )

    lookback_options = {
        "1 Week": 7,
        "1 Month": 30,
        "3 Months": 90,
        "6 Months": 180,
        "1 Year": 365,
        "2 Years": 730,
        "All": None,
    }
    lookback_label = st.sidebar.selectbox("Lookback", list(lookback_options.keys()), index=2)
    lookback_days = lookback_options[lookback_label]

    st.sidebar.markdown("---")
    st.sidebar.subheader("Indicators")

    show_ema20 = st.sidebar.checkbox("EMA 20", value=True)
    show_ema50 = st.sidebar.checkbox("EMA 50", value=True)
    show_sma200 = st.sidebar.checkbox("SMA 200", value=True)
    show_bbands = st.sidebar.checkbox("Bollinger Bands", value=False)
    show_rsi = st.sidebar.checkbox("RSI (14)", value=False)
    show_macd = st.sidebar.checkbox("MACD", value=False)
    show_volume = st.sidebar.checkbox("Volume", value=True)

    # ---- Load data ----
    start = None
    if lookback_days:
        start = datetime.now(timezone.utc) - timedelta(days=lookback_days)

    df = bar_repo.get_bars(symbol, timeframe, start=start)

    if df.empty:
        st.warning(f"No bar data for {symbol} ({timeframe}). Run backfill first.")
        return

    st.header(f"{symbol} — {timeframe.upper()}")

    # Summary metrics
    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else latest
    change = latest["close"] - prev["close"]
    change_pct = (change / prev["close"]) * 100 if prev["close"] else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Close", f"${latest['close']:.2f}", f"{change:+.2f} ({change_pct:+.2f}%)")
    col2.metric("High", f"${latest['high']:.2f}")
    col3.metric("Low", f"${latest['low']:.2f}")
    col4.metric("Volume", f"{int(latest['volume']):,}")

    # ---- Build chart ----
    n_rows = 1
    row_heights = [0.7]
    if show_rsi:
        n_rows += 1
        row_heights.append(0.15)
    if show_macd:
        n_rows += 1
        row_heights.append(0.15)

    fig = make_subplots(
        rows=n_rows,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=row_heights,
    )

    # Candlestick
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name="Price",
            increasing_line_color="#26a69a",
            decreasing_line_color="#ef5350",
        ),
        row=1, col=1,
    )

    # Volume as bar chart on primary axis (secondary y)
    if show_volume:
        colors = [
            "#26a69a" if c >= o else "#ef5350"
            for o, c in zip(df["open"], df["close"])
        ]
        fig.add_trace(
            go.Bar(
                x=df.index,
                y=df["volume"],
                name="Volume",
                marker_color=colors,
                opacity=0.3,
                yaxis="y2",
            ),
            row=1, col=1,
        )

    # Indicator overlays
    overlay_colors = {
        "ema_20": "#ffa726",
        "ema_50": "#42a5f5",
        "sma_200": "#ab47bc",
    }

    if show_ema20:
        _add_indicator_trace(fig, ind_repo, symbol, timeframe, "ema_20", overlay_colors["ema_20"], df, 1)
    if show_ema50:
        _add_indicator_trace(fig, ind_repo, symbol, timeframe, "ema_50", overlay_colors["ema_50"], df, 1)
    if show_sma200:
        _add_indicator_trace(fig, ind_repo, symbol, timeframe, "sma_200", overlay_colors["sma_200"], df, 1)

    if show_bbands:
        _add_bbands(fig, ind_repo, symbol, timeframe, df, 1)

    # RSI subplot
    current_row = 2
    if show_rsi:
        _add_rsi(fig, ind_repo, symbol, timeframe, df, current_row)
        current_row += 1

    # MACD subplot
    if show_macd:
        _add_macd(fig, ind_repo, symbol, timeframe, df, current_row)

    # Layout
    fig.update_layout(
        height=700 + (n_rows - 1) * 150,
        template="plotly_dark",
        xaxis_rangeslider_visible=False,
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=60, r=20, t=40, b=40),
        yaxis2=dict(
            overlaying="y",
            side="right",
            showgrid=False,
            showticklabels=False,
            range=[0, df["volume"].max() * 4],
        ) if show_volume else {},
    )

    fig.update_xaxes(
        type="date",
        rangebreaks=[
            dict(bounds=["sat", "mon"]),  # Hide weekends
        ],
    )

    st.plotly_chart(fig, use_container_width=True)

    # Data table
    with st.expander("Raw Data"):
        st.dataframe(df.tail(50).sort_index(ascending=False), use_container_width=True)


def _add_indicator_trace(
    fig, ind_repo: IndicatorRepository, symbol: str, timeframe: str,
    name: str, color: str, df: pd.DataFrame, row: int,
):
    """Add a line indicator overlay. Falls back to in-memory computation."""
    series = ind_repo.get_indicator(symbol, timeframe, name)

    if series.empty:
        # Compute on the fly from bar data
        import pandas_ta as ta
        if "ema" in name:
            length = int(name.split("_")[1])
            series = ta.ema(df["close"], length=length)
        elif "sma" in name:
            length = int(name.split("_")[1])
            series = ta.sma(df["close"], length=length)
        if series is None:
            return

    # Align to bar data range
    series = series.reindex(df.index)

    fig.add_trace(
        go.Scatter(
            x=series.index,
            y=series.values,
            name=name.upper().replace("_", " "),
            line=dict(color=color, width=1.5),
        ),
        row=row, col=1,
    )


def _add_bbands(
    fig, ind_repo: IndicatorRepository, symbol: str, timeframe: str,
    df: pd.DataFrame, row: int,
):
    """Add Bollinger Bands overlay."""
    upper = ind_repo.get_indicator(symbol, timeframe, "bbands_upper")
    lower = ind_repo.get_indicator(symbol, timeframe, "bbands_lower")
    mid = ind_repo.get_indicator(symbol, timeframe, "bbands_mid")

    if upper.empty or lower.empty:
        import pandas_ta as ta
        bb = ta.bbands(df["close"], length=20, std=2)
        if bb is not None:
            for col in bb.columns:
                if "BBU" in col:
                    upper = bb[col]
                elif "BBL" in col:
                    lower = bb[col]
                elif "BBM" in col:
                    mid = bb[col]

    for s, name, color in [
        (upper, "BB Upper", "rgba(128,128,128,0.5)"),
        (mid, "BB Mid", "rgba(128,128,128,0.3)"),
        (lower, "BB Lower", "rgba(128,128,128,0.5)"),
    ]:
        if s is not None and not (isinstance(s, pd.Series) and s.empty):
            fig.add_trace(
                go.Scatter(
                    x=s.index, y=s.values, name=name,
                    line=dict(color=color, width=1, dash="dot"),
                    showlegend=False,
                ),
                row=row, col=1,
            )


def _add_rsi(
    fig, ind_repo: IndicatorRepository, symbol: str, timeframe: str,
    df: pd.DataFrame, row: int,
):
    """Add RSI subplot."""
    series = ind_repo.get_indicator(symbol, timeframe, "rsi_14")

    if series.empty:
        import pandas_ta as ta
        series = ta.rsi(df["close"], length=14)
        if series is None:
            return

    series = series.reindex(df.index)

    fig.add_trace(
        go.Scatter(
            x=series.index, y=series.values, name="RSI(14)",
            line=dict(color="#ffa726", width=1.5),
        ),
        row=row, col=1,
    )

    # Overbought/oversold lines
    fig.add_hline(y=70, line_dash="dash", line_color="red", opacity=0.5, row=row, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="green", opacity=0.5, row=row, col=1)
    fig.update_yaxes(title_text="RSI", range=[0, 100], row=row, col=1)


def _add_macd(
    fig, ind_repo: IndicatorRepository, symbol: str, timeframe: str,
    df: pd.DataFrame, row: int,
):
    """Add MACD subplot."""
    macd_line = ind_repo.get_indicator(symbol, timeframe, "macd_macd")
    signal_line = ind_repo.get_indicator(symbol, timeframe, "macd_macds")
    histogram = ind_repo.get_indicator(symbol, timeframe, "macd_macdh")

    if macd_line.empty:
        import pandas_ta as ta
        macd_df = ta.macd(df["close"], fast=12, slow=26, signal=9)
        if macd_df is None:
            return
        for col in macd_df.columns:
            if "MACD_12" in col and "s" not in col.lower() and "h" not in col.lower():
                macd_line = macd_df[col]
            elif "MACDs" in col:
                signal_line = macd_df[col]
            elif "MACDh" in col:
                histogram = macd_df[col]

    for s in [macd_line, signal_line, histogram]:
        if isinstance(s, pd.Series):
            s = s.reindex(df.index)

    if isinstance(histogram, pd.Series) and not histogram.empty:
        colors = ["#26a69a" if v >= 0 else "#ef5350" for v in histogram.values]
        fig.add_trace(
            go.Bar(x=histogram.index, y=histogram.values, name="MACD Hist",
                   marker_color=colors, opacity=0.5),
            row=row, col=1,
        )

    if isinstance(macd_line, pd.Series) and not macd_line.empty:
        fig.add_trace(
            go.Scatter(x=macd_line.index, y=macd_line.values, name="MACD",
                       line=dict(color="#42a5f5", width=1.5)),
            row=row, col=1,
        )

    if isinstance(signal_line, pd.Series) and not signal_line.empty:
        fig.add_trace(
            go.Scatter(x=signal_line.index, y=signal_line.values, name="Signal",
                       line=dict(color="#ffa726", width=1.5)),
            row=row, col=1,
        )

    fig.update_yaxes(title_text="MACD", row=row, col=1)
