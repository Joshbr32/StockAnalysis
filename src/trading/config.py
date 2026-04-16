"""Application settings loaded from environment variables and .env file.

Uses pydantic-settings for type-safe configuration with automatic
.env file parsing. All sensitive values (API keys) default to empty
strings so the app can start without them for local development.

Usage:
    from trading.config import get_settings
    settings = get_settings()
    print(settings.watchlist)
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the trading platform.

    Values are loaded in order of precedence:
      1. Environment variables (highest priority)
      2. .env file
      3. Default values defined here (lowest priority)
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # -- Alpaca Markets (primary data source) --
    alpaca_api_key: str = Field(
        default="",
        description="Alpaca API key from https://alpaca.markets (paper-trading credentials work)",
    )
    alpaca_secret_key: str = Field(
        default="",
        description="Alpaca secret key — paired with the API key above",
    )

    # -- Database --
    database_url: str = Field(
        default="postgresql://trading:trading@localhost:5432/trading",
        description="PostgreSQL/TimescaleDB connection string",
    )

    # -- Watchlist --
    watchlist: list[str] = Field(
        default=[
            "NVDA", "NFLX", "RDDT", "NCLH", "CCL", "ORCL",
            "SRPT", "BA", "AMD", "WM", "WMT", "PYPL",
        ],
        description="Fixed set of ticker symbols tracked by the platform",
    )

    # -- FRED (macro data) --
    fred_api_key: str = Field(
        default="",
        description="FRED API key from https://fred.stlouisfed.org/docs/api/api_key.html",
    )

    # -- Notifications --
    discord_webhook_url: str = Field(
        default="",
        description="Discord webhook URL for job failure / data quality alerts",
    )

    # -- Scheduling --
    price_refresh_minutes: int = Field(
        default=5,
        description="Minutes between intraday price refreshes during market hours",
    )
    news_refresh_minutes: int = Field(
        default=15,
        description="Minutes between news/event fetches",
    )


@lru_cache
def get_settings() -> Settings:
    """Return the singleton Settings instance (cached after first call)."""
    return Settings()
