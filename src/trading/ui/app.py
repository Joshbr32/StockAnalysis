"""Streamlit entry point — Stock Analysis Platform dashboard."""

import streamlit as st

st.set_page_config(
    page_title="Stock Analysis Platform",
    page_icon="$",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("Stock Analysis Platform")
st.caption("Personal analytical tool — not financial advice.")

# Navigation
page = st.sidebar.radio(
    "Navigate",
    ["Watchlist Dashboard", "Symbol Detail"],
    index=0,
)

if page == "Watchlist Dashboard":
    from trading.ui.pages.dashboard import render_dashboard
    render_dashboard()
elif page == "Symbol Detail":
    from trading.ui.pages.symbol_detail import render_symbol_detail
    render_symbol_detail()
