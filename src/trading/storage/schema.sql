-- Trading Platform Schema — TimescaleDB
-- Run via: psql -U trading -d trading -f schema.sql

CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- ============================================================
-- Price data (hypertable)
-- ============================================================
CREATE TABLE IF NOT EXISTS bars (
    symbol       TEXT             NOT NULL,
    timeframe    TEXT             NOT NULL,
    ts           TIMESTAMPTZ      NOT NULL,
    open         DOUBLE PRECISION NOT NULL,
    high         DOUBLE PRECISION NOT NULL,
    low          DOUBLE PRECISION NOT NULL,
    close        DOUBLE PRECISION NOT NULL,
    volume       BIGINT           NOT NULL,
    adjusted_close DOUBLE PRECISION,
    PRIMARY KEY (symbol, timeframe, ts)
);

SELECT create_hypertable('bars', 'ts', if_not_exists => TRUE);

CREATE INDEX IF NOT EXISTS idx_bars_symbol_tf ON bars (symbol, timeframe, ts DESC);

-- ============================================================
-- Computed indicators (hypertable)
-- ============================================================
CREATE TABLE IF NOT EXISTS indicators (
    symbol       TEXT             NOT NULL,
    timeframe    TEXT             NOT NULL,
    ts           TIMESTAMPTZ      NOT NULL,
    name         TEXT             NOT NULL,
    value        DOUBLE PRECISION NOT NULL,
    params_hash  TEXT             NOT NULL DEFAULT '',
    PRIMARY KEY (symbol, timeframe, ts, name, params_hash)
);

SELECT create_hypertable('indicators', 'ts', if_not_exists => TRUE);

-- ============================================================
-- Detected patterns
-- ============================================================
CREATE TABLE IF NOT EXISTS patterns (
    id            BIGSERIAL PRIMARY KEY,
    symbol        TEXT NOT NULL,
    timeframe     TEXT NOT NULL,
    start_ts      TIMESTAMPTZ NOT NULL,
    end_ts        TIMESTAMPTZ NOT NULL,
    pattern_type  TEXT NOT NULL,
    confidence    DOUBLE PRECISION,
    meta          JSONB DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_patterns_symbol ON patterns (symbol, timeframe, end_ts DESC);

-- ============================================================
-- Support/resistance levels
-- ============================================================
CREATE TABLE IF NOT EXISTS sr_levels (
    id            BIGSERIAL PRIMARY KEY,
    symbol        TEXT NOT NULL,
    price         DOUBLE PRECISION NOT NULL,
    strength      DOUBLE PRECISION NOT NULL DEFAULT 0,
    last_touch_ts TIMESTAMPTZ,
    touch_count   INT NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_sr_symbol ON sr_levels (symbol);

-- ============================================================
-- Regime classification
-- ============================================================
CREATE TABLE IF NOT EXISTS regimes (
    symbol     TEXT        NOT NULL,
    timeframe  TEXT        NOT NULL,
    ts         TIMESTAMPTZ NOT NULL,
    label      TEXT        NOT NULL,
    confidence DOUBLE PRECISION,
    PRIMARY KEY (symbol, timeframe, ts)
);

-- ============================================================
-- Events (news, earnings, filings, macro)
-- ============================================================
CREATE TABLE IF NOT EXISTS events (
    id        BIGSERIAL PRIMARY KEY,
    symbol    TEXT,
    ts        TIMESTAMPTZ NOT NULL,
    type      TEXT NOT NULL,
    headline  TEXT,
    sentiment DOUBLE PRECISION,
    payload   JSONB DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_events_symbol_ts ON events (symbol, ts DESC);
CREATE INDEX IF NOT EXISTS idx_events_type ON events (type, ts DESC);

-- ============================================================
-- Per-event price response windows
-- ============================================================
CREATE TABLE IF NOT EXISTS event_responses (
    event_id     BIGINT NOT NULL REFERENCES events(id),
    horizon_days INT    NOT NULL,
    return       DOUBLE PRECISION,
    vol_ratio    DOUBLE PRECISION,
    drift        DOUBLE PRECISION,
    PRIMARY KEY (event_id, horizon_days)
);

-- ============================================================
-- Forecasts
-- ============================================================
CREATE TABLE IF NOT EXISTS forecasts (
    id            BIGSERIAL PRIMARY KEY,
    symbol        TEXT NOT NULL,
    as_of         TIMESTAMPTZ NOT NULL,
    horizon       TEXT NOT NULL,
    quantiles     JSONB NOT NULL,
    confidence    DOUBLE PRECISION,
    model_version TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_forecasts_symbol ON forecasts (symbol, as_of DESC);

-- ============================================================
-- Embedding index metadata
-- ============================================================
CREATE TABLE IF NOT EXISTS embeddings (
    symbol         TEXT        NOT NULL,
    timeframe      TEXT        NOT NULL,
    window_end_ts  TIMESTAMPTZ NOT NULL,
    vector_id      BIGINT      NOT NULL,
    PRIMARY KEY (symbol, timeframe, window_end_ts)
);

-- ============================================================
-- Model registry
-- ============================================================
CREATE TABLE IF NOT EXISTS model_registry (
    model_id      TEXT PRIMARY KEY,
    version       TEXT NOT NULL,
    family        TEXT NOT NULL,
    trained_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metrics       JSONB DEFAULT '{}',
    artifact_path TEXT
);
