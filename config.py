"""
config.py — All application settings in one place
"""

# ── JWT ───────────────────────────────────────────────────────────────────
SECRET_KEY      = "fleetops-super-secret-key-change-in-production-32chars"
ALGORITHM       = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES  = 30
REFRESH_TOKEN_EXPIRE_DAYS    = 7

# ── Database ──────────────────────────────────────────────────────────────
DATABASE_FILE = "fleetops.db"   # SQLite file — created automatically on first run

# ── Alert Thresholds ──────────────────────────────────────────────────────
THRESHOLDS = {
    "temperature":  {"warning": 85.0,  "critical": 95.0},   # °C
    "pressure":     {"warning": 4.5,   "critical": 5.0},    # bar
    "vibration":    {"warning": 7.0,   "critical": 10.0},   # mm/s
    "fuel_level":   {"warning": 15.0,  "critical": 5.0},    # % (low = bad)
    "rpm":          {"warning": 3200.0,"critical": 3600.0},  # RPM
}

# ── Roles ─────────────────────────────────────────────────────────────────
ROLES = ["admin", "engineer", "viewer"]

# ── Pagination ────────────────────────────────────────────────────────────
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE     = 100

# ── App metadata ──────────────────────────────────────────────────────────
APP_TITLE       = "FleetOps API"
APP_DESCRIPTION = """
Industrial fleet asset management backend.

## Features
- **JWT authentication** with role-based access control (admin / engineer / viewer)
- **Asset registry** — register, update, and track industrial machines/vehicles
- **Telemetry ingestion** — POST sensor readings, get async health scoring
- **Alert engine** — automatic threshold breach detection via background tasks

## Roles
| Role     | Assets | Telemetry | Alerts | Users |
|----------|--------|-----------|--------|-------|
| viewer   | read   | read      | read   | —     |
| engineer | read   | write     | ack    | —     |
| admin    | full   | write     | full   | full  |

## Test credentials (seeded)
| Username | Password  | Role     |
|----------|-----------|----------|
| admin    | admin123  | admin    |
| engineer | eng123    | engineer |
| viewer   | view123   | viewer   |
"""
APP_VERSION = "1.0.0"
