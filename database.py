"""
database.py — SQLite database layer
====================================
Uses Python's built-in sqlite3 — zero external dependencies.
Tables are created on first run automatically.
"""

import sqlite3
import json
from contextlib import contextmanager
from config import DATABASE_FILE


# ── Connection ────────────────────────────────────────────────────────────

@contextmanager
def get_db():
    """Context manager that provides a database connection."""
    conn = sqlite3.connect(DATABASE_FILE)
    conn.row_factory = sqlite3.Row      # rows behave like dicts
    conn.execute("PRAGMA journal_mode=WAL")  # better concurrent read performance
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Schema ────────────────────────────────────────────────────────────────

SCHEMA = """

CREATE TABLE IF NOT EXISTS users (
    id          TEXT PRIMARY KEY,
    username    TEXT UNIQUE NOT NULL,
    email       TEXT UNIQUE NOT NULL,
    hashed_password TEXT NOT NULL,
    role        TEXT NOT NULL DEFAULT 'viewer',
    is_active   INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assets (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    asset_type      TEXT NOT NULL,
    serial_number   TEXT UNIQUE NOT NULL,
    location        TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'operational',
    health_score    REAL DEFAULT 100.0,
    manufacturer    TEXT,
    model           TEXT,
    commissioned_at TEXT,
    metadata        TEXT DEFAULT '{}',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS telemetry (
    id          TEXT PRIMARY KEY,
    asset_id    TEXT NOT NULL,
    sensor_type TEXT NOT NULL,
    value       REAL NOT NULL,
    unit        TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    processed   INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (asset_id) REFERENCES assets(id)
);

CREATE TABLE IF NOT EXISTS alerts (
    id              TEXT PRIMARY KEY,
    asset_id        TEXT NOT NULL,
    telemetry_id    TEXT,
    severity        TEXT NOT NULL,
    sensor_type     TEXT NOT NULL,
    message         TEXT NOT NULL,
    value           REAL NOT NULL,
    threshold       REAL NOT NULL,
    status          TEXT NOT NULL DEFAULT 'active',
    acknowledged_by TEXT,
    acknowledged_at TEXT,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (asset_id) REFERENCES assets(id)
);

CREATE INDEX IF NOT EXISTS idx_telemetry_asset    ON telemetry(asset_id);
CREATE INDEX IF NOT EXISTS idx_telemetry_recorded ON telemetry(recorded_at);
CREATE INDEX IF NOT EXISTS idx_alerts_asset       ON alerts(asset_id);
CREATE INDEX IF NOT EXISTS idx_alerts_status      ON alerts(status);
"""


def init_db():
    """Create all tables. Safe to call multiple times — uses IF NOT EXISTS."""
    with get_db() as conn:
        conn.executescript(SCHEMA)
    print(f"Database initialised → {DATABASE_FILE}")
