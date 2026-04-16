from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Alpaca
    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""

    # Database
    database_url: str = "postgresql://trading:trading@localhost:5432/trading"

    # Watchlist
    watchlist: list[str] = [
        "NVDA", "NFLX", "RDDT", "NCLH", "CCL", "ORCL",
        "SRPT", "BA", "AMD", "WM", "WMT", "PYPL",
    ]

    # FRED
    fred_api_key: str = ""

    # Notifications
    discord_webhook_url: str = ""

    # Scheduling
    price_refresh_minutes: int = 5
    news_refresh_minutes: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
