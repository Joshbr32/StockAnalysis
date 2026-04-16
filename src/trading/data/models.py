"""Pydantic data models shared across the data layer.

These models define the canonical shape of market data flowing between
data clients, the ingestion pipeline, and the storage layer. Each model
maps to a logical concept (not a DB row) so they remain vendor-agnostic.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class BarData(BaseModel):
    """A single OHLCV price bar for one symbol and timeframe.

    Represents the canonical bar format used internally. Data clients
    return DataFrames (for bulk efficiency), but this model is used
    for validation and individual-bar operations.
    """

    symbol: str = Field(description="Ticker symbol, e.g. 'NVDA'")
    timeframe: str = Field(description="Bar interval: '1min', '5min', '1h', '1d', etc.")
    timestamp: datetime = Field(description="Bar open time in UTC")
    open: float
    high: float
    low: float
    close: float
    volume: int
    adjusted_close: float | None = Field(
        default=None,
        description="Split/dividend-adjusted close. None if not available.",
    )


class NewsArticle(BaseModel):
    """A single news article linked to one or more symbols.

    Sourced from Alpaca (Benzinga) in Phase 1. Sentiment is populated
    by the event correlator in Phase 2.
    """

    id: str = Field(description="Vendor-assigned unique article ID")
    timestamp: datetime = Field(description="Article publication time in UTC")
    headline: str
    summary: str = ""
    source: str = Field(default="", description="Publisher name, e.g. 'Benzinga'")
    url: str = ""
    symbols: list[str] = Field(default=[], description="Tickers mentioned in the article")
    sentiment: float | None = Field(
        default=None,
        description="Sentiment score [-1.0 bearish .. +1.0 bullish], None if unscored",
    )


class CorporateAction(BaseModel):
    """A stock split, dividend, merger, or other corporate event.

    Used by the reconciliation pipeline to verify adjusted prices
    and detect data gaps caused by corporate actions.
    """

    symbol: str
    timestamp: datetime = Field(description="Effective date of the action")
    action_type: str = Field(description="One of: 'split', 'dividend', 'merger', 'spinoff'")
    details: dict = Field(
        default={},
        description="Action-specific payload, e.g. {'ratio': '4:1'} for splits",
    )


class EarningsEvent(BaseModel):
    """An earnings report for a single quarter.

    Populated from Alpaca or yfinance. The event correlator computes
    post-earnings price responses and stores them in event_responses.
    """

    symbol: str
    report_date: datetime = Field(description="Date the earnings were reported")
    fiscal_quarter: str = Field(default="", description="e.g. 'Q3 2025'")
    eps_estimate: float | None = None
    eps_actual: float | None = None
    revenue_estimate: float | None = None
    revenue_actual: float | None = None
    surprise_pct: float | None = Field(
        default=None,
        description="EPS surprise as percentage: (actual - estimate) / |estimate| * 100",
    )
