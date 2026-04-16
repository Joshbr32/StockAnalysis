"""FastAPI application — the REST API backing the Streamlit UI.

Responsibilities:
  - Serves bar data and indicator values via JSON endpoints.
  - Initializes the database schema on startup.
  - Starts the APScheduler background jobs (price refresh, indicator
    recomputation, nightly reconciliation).
  - Provides a health check endpoint for monitoring.

The API is not intended for external consumption — it exists to
serve the Streamlit UI and support future programmatic access.
"""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from trading.api.routers import bars, indicators
from trading.scheduler.jobs import shutdown_scheduler, start_scheduler
from trading.storage.db import init_db

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage startup/shutdown lifecycle for the FastAPI app.

    Startup:  Initialize DB schema, start the background scheduler.
    Shutdown: Gracefully stop the scheduler.
    """
    logger.info("app_starting")
    init_db()
    start_scheduler()
    yield
    shutdown_scheduler()
    logger.info("app_shutdown")


app = FastAPI(
    title="Trading Analysis Platform",
    description="Personal stock analysis API — serves the Streamlit dashboard.",
    version="0.1.0",
    lifespan=lifespan,
)

# Mount endpoint routers
app.include_router(bars.router, prefix="/api/bars", tags=["bars"])
app.include_router(indicators.router, prefix="/api/indicators", tags=["indicators"])


@app.get("/api/health")
def health():
    """Liveness check — returns 200 if the app is running."""
    return {"status": "ok"}


@app.get("/api/watchlist")
def watchlist():
    """Return the configured watchlist symbols."""
    from trading.config import get_settings
    return {"symbols": get_settings().watchlist}
