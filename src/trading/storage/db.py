"""Database connection management and schema initialization.

Provides a singleton SQLAlchemy engine (connection-pooled) and a
context-managed session factory. The init_db() function runs the
DDL in schema.sql to create all tables and TimescaleDB hypertables.

Architecture note: all DB access in the app goes through repositories
(storage/repositories/), which use the engine from this module.
Direct session usage is reserved for transactional operations that
span multiple repositories.
"""

from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import structlog
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from trading.config import get_settings

logger = structlog.get_logger()

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


@lru_cache
def get_engine() -> Engine:
    """Return the singleton SQLAlchemy engine (created once, cached).

    Pool settings:
      - pool_size=5:     5 persistent connections in the pool
      - max_overflow=10:  up to 10 additional connections under load
      - pool_pre_ping:    test connections before checkout (handles DB restarts)
    """
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
    )


@lru_cache
def get_session_factory() -> sessionmaker:
    """Return a sessionmaker bound to the singleton engine."""
    return sessionmaker(bind=get_engine())


@contextmanager
def get_session():
    """Yield a SQLAlchemy session with automatic commit/rollback.

    Usage:
        with get_session() as session:
            session.execute(text("SELECT 1"))
        # Auto-commits on clean exit, auto-rollbacks on exception.
    """
    factory = get_session_factory()
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Execute schema.sql to create all tables and hypertables.

    Safe to run repeatedly — all CREATE statements use IF NOT EXISTS,
    and hypertable creation errors are silently skipped if the table
    is already a hypertable.
    """
    engine = get_engine()
    sql = SCHEMA_PATH.read_text()

    # TimescaleDB functions (e.g. create_hypertable) must be executed
    # as individual statements, so we split on semicolons.
    statements = [s.strip() for s in sql.split(";") if s.strip()]

    with engine.connect() as conn:
        for stmt in statements:
            try:
                conn.execute(text(stmt))
            except Exception as e:
                error_msg = str(e).lower()
                # Expected errors when re-running on an existing database
                if "already exists" in error_msg or "already a hypertable" in error_msg:
                    logger.debug("schema_skip_existing", statement=stmt[:60])
                else:
                    raise
        conn.commit()

    logger.info("database_initialized")
