"""Streamlit entry point — the main dashboard application.

This is the file you run with:
    streamlit run src/trading/ui/app.py

Pages are defined in trading.ui.pages and rendered based on
the sidebar navigation selection. Each page is imported lazily
to keep startup fast.
"""

import streamlit as st

st.set_page_config(
    page_title="Stock Analysis Platform",
    page_icon="$",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("Stock Analysis Platform")
st.caption("Personal analytical tool — not financial advice.")

# -- Sidebar navigation --
page = st.sidebar.radio(
    "Navigate",
    ["Watchlist Dashboard", "Symbol Detail"],
    index=0,
)

# Lazy-import pages to avoid loading all dependencies on startup
if page == "Watchlist Dashboard":
    from trading.ui.pages.dashboard import render_dashboard
    render_dashboard()
elif page == "Symbol Detail":
    from trading.ui.pages.symbol_detail import render_symbol_detail
    render_symbol_detail()
