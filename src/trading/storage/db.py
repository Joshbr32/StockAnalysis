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
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
    )


@lru_cache
def get_session_factory() -> sessionmaker:
    return sessionmaker(bind=get_engine())


@contextmanager
def get_session():
    """Yield a SQLAlchemy session with automatic commit/rollback."""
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
    """Run the schema DDL to create all tables and hypertables."""
    engine = get_engine()
    sql = SCHEMA_PATH.read_text()

    # Split on semicolons and execute each statement individually
    # (TimescaleDB functions like create_hypertable need separate execution)
    statements = [s.strip() for s in sql.split(";") if s.strip()]

    with engine.connect() as conn:
        for stmt in statements:
            try:
                conn.execute(text(stmt))
            except Exception as e:
                # Skip errors for IF NOT EXISTS / already-exists cases
                if "already exists" in str(e) or "already a hypertable" in str(e):
                    logger.debug("schema_skip", statement=stmt[:60], reason=str(e))
                else:
                    raise
        conn.commit()

    logger.info("database_initialized")
