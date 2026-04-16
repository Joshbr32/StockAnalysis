"""Watchlist dashboard page — at-a-glance view of all tracked symbols.

Displays:
  - Summary table: price, change, high/low, volume for each symbol.
  - 30-day sparkline charts with percentage-change metrics.
  - Prompt to run backfill if no data exists yet.
"""

import pandas as pd
import streamlit as st

from trading.storage.repositories.bars import BarRepository


def render_dashboard():
    """Render the watchlist dashboard page."""
    repo = BarRepository()

    st.header("Watchlist")

    symbols = repo.get_symbols()
    if not symbols:
        st.warning(
            "No data yet. Run the backfill to populate the database:\n\n"
            "```bash\npython scripts/seed_backfill.py\n```"
        )
        return

    _render_summary_table(symbols, repo)
    _render_sparklines(symbols, repo)


def _render_summary_table(symbols: list[str], repo: BarRepository):
    """Build and display the price summary table for all symbols."""
    rows = []
    for symbol in symbols:
        df = repo.get_bars(symbol, "1d", limit=5)
        if df.empty:
            continue

        latest = df.iloc[-1]
        prev = df.iloc[-2] if len(df) >= 2 else latest

        price = latest["close"]
        change = price - prev["close"]
        change_pct = (change / prev["close"]) * 100 if prev["close"] else 0

        rows.append({
            "Symbol": symbol,
            "Price": f"${price:.2f}",
            "Change": f"{change:+.2f}",
            "Change %": f"{change_pct:+.2f}%",
            "High": f"${latest['high']:.2f}",
            "Low": f"${latest['low']:.2f}",
            "Volume": f"{int(latest['volume']):,}",
        })

    if rows:
        st.dataframe(
            pd.DataFrame(rows),
            use_container_width=True,
            hide_index=True,
            column_config={
                "Symbol": st.column_config.TextColumn("Symbol", width="small"),
                "Change %": st.column_config.TextColumn("Change %", width="small"),
            },
        )


def _render_sparklines(symbols: list[str], repo: BarRepository):
    """Render 30-day mini charts with percentage-change metrics."""
    st.subheader("30-Day Price Action")

    # Display up to 4 symbols per row
    cols_per_row = min(4, len(symbols))
    cols = st.columns(cols_per_row)

    for i, symbol in enumerate(symbols):
        col = cols[i % cols_per_row]
        df = repo.get_bars(symbol, "1d", limit=30)
        if df.empty:
            continue

        # Compute 30-day return percentage
        delta = None
        if len(df) > 1:
            pct_change = ((df.iloc[-1]["close"] / df.iloc[0]["close"]) - 1) * 100
            delta = f"{pct_change:.1f}%"

        col.metric(label=symbol, value=f"${df.iloc[-1]['close']:.2f}", delta=delta)
        col.line_chart(df["close"], height=100)
