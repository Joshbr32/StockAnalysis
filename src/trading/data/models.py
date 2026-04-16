from datetime import datetime

from pydantic import BaseModel


class BarData(BaseModel):
    symbol: str
    timeframe: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    adjusted_close: float | None = None


class NewsArticle(BaseModel):
    id: str
    timestamp: datetime
    headline: str
    summary: str = ""
    source: str = ""
    url: str = ""
    symbols: list[str] = []
    sentiment: float | None = None


class CorporateAction(BaseModel):
    symbol: str
    timestamp: datetime
    action_type: str  # split, dividend, merger
    details: dict = {}


class EarningsEvent(BaseModel):
    symbol: str
    report_date: datetime
    fiscal_quarter: str = ""
    eps_estimate: float | None = None
    eps_actual: float | None = None
    revenue_estimate: float | None = None
    revenue_actual: float | None = None
    surprise_pct: float | None = None
