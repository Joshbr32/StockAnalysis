from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from trading.api.routers import bars, indicators
from trading.scheduler.jobs import start_scheduler, shutdown_scheduler
from trading.storage.db import init_db

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("app_starting")
    init_db()
    start_scheduler()
    yield
    shutdown_scheduler()
    logger.info("app_shutdown")


app = FastAPI(
    title="Trading Analysis Platform",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(bars.router, prefix="/api/bars", tags=["bars"])
app.include_router(indicators.router, prefix="/api/indicators", tags=["indicators"])


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/watchlist")
def watchlist():
    from trading.config import get_settings
    return {"symbols": get_settings().watchlist}
