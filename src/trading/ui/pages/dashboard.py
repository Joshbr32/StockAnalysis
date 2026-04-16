"""Watchlist dashboard — one row per symbol with key metrics."""

import streamlit as st

from trading.config import get_settings
from trading.storage.repositories.bars import BarRepository


def render_dashboard():
    settings = get_settings()
    repo = BarRepository()

    st.header("Watchlist")

    symbols = repo.get_symbols()
    if not symbols:
        st.warning(
            "No data yet. Run the backfill to populate the database:\n\n"
            "```bash\npython scripts/seed_backfill.py\n```"
        )
        return

    # Build summary table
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
        volume = int(latest["volume"])
        high = latest["high"]
        low = latest["low"]

        rows.append({
            "Symbol": symbol,
            "Price": f"${price:.2f}",
            "Change": f"{'+'if change >= 0 else ''}{change:.2f}",
            "Change %": f"{'+'if change_pct >= 0 else ''}{change_pct:.2f}%",
            "High": f"${high:.2f}",
            "Low": f"${low:.2f}",
            "Volume": f"{volume:,}",
        })

    if rows:
        import pandas as pd
        summary_df = pd.DataFrame(rows)
        st.dataframe(
            summary_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Symbol": st.column_config.TextColumn("Symbol", width="small"),
                "Change %": st.column_config.TextColumn("Change %", width="small"),
            },
        )

    # Mini sparkline charts
    st.subheader("30-Day Price Action")
    cols = st.columns(min(4, len(symbols)))
    for i, symbol in enumerate(symbols):
        col = cols[i % len(cols)]
        df = repo.get_bars(symbol, "1d", limit=30)
        if not df.empty:
            col.metric(
                label=symbol,
                value=f"${df.iloc[-1]['close']:.2f}",
                delta=f"{((df.iloc[-1]['close'] / df.iloc[0]['close']) - 1) * 100:.1f}%"
                if len(df) > 1 else None,
            )
            col.line_chart(df["close"], height=100)
