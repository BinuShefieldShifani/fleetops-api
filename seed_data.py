"""
seed_data.py — Populate database with realistic test data
===========================================================
Run once after init:  python seed_data.py
Safe to re-run — skips already-existing records.
"""

import uuid
import json
import random
from datetime import datetime, timezone, timedelta

from database import get_db, init_db
from services.auth_service import hash_password
from services.health_service import process_telemetry_reading

# ── Seed Users ────────────────────────────────────────────────────────────

USERS = [
    {"username": "admin",    "email": "admin@fleetops.se",    "password": "admin123",  "role": "admin"},
    {"username": "engineer", "email": "engineer@fleetops.se", "password": "eng123",    "role": "engineer"},
    {"username": "viewer",   "email": "viewer@fleetops.se",   "password": "view123",   "role": "viewer"},
]

# ── Seed Assets ───────────────────────────────────────────────────────────

ASSETS = [
    {"name": "Volvo FH 500 #A01",     "asset_type": "truck",          "serial_number": "VFH500-2021-001", "location": "Gothenburg Depot",    "manufacturer": "Volvo Trucks",  "model": "FH 500"},
    {"name": "Volvo FH 500 #A02",     "asset_type": "truck",          "serial_number": "VFH500-2021-002", "location": "Stockholm Hub",       "manufacturer": "Volvo Trucks",  "model": "FH 500"},
    {"name": "Volvo EC480F Excavator","asset_type": "excavator",       "serial_number": "VEC480-2020-001", "location": "Malmö Construction",  "manufacturer": "Volvo CE",      "model": "EC480F"},
    {"name": "GKN Engine Nacelle #1", "asset_type": "aircraft_engine", "serial_number": "GKN-NAC-2019-001","location": "Bristol Facility",    "manufacturer": "GKN Aerospace", "model": "A320 Nacelle"},
    {"name": "GKN Engine Nacelle #2", "asset_type": "aircraft_engine", "serial_number": "GKN-NAC-2019-002","location": "Trollhättan Plant",   "manufacturer": "GKN Aerospace", "model": "A320 Nacelle"},
    {"name": "Ericsson Tower Crane",  "asset_type": "crane",           "serial_number": "ERC-CRN-2022-001","location": "Stockholm Site B",    "manufacturer": "Liebherr",      "model": "LTM 1100"},
    {"name": "Site Generator Alpha",  "asset_type": "generator",       "serial_number": "GEN-ALF-2020-001","location": "Uppsala Data Centre", "manufacturer": "Caterpillar",   "model": "C18"},
    {"name": "Site Generator Beta",   "asset_type": "generator",       "serial_number": "GEN-BET-2020-002","location": "Västerås Facility",   "manufacturer": "Caterpillar",   "model": "C18"},
    {"name": "Compressor Unit #1",    "asset_type": "compressor",      "serial_number": "CMP-001-2021",    "location": "Linköping Plant",     "manufacturer": "Atlas Copco",   "model": "GA 160"},
    {"name": "Compressor Unit #2",    "asset_type": "compressor",      "serial_number": "CMP-002-2021",    "location": "Linköping Plant",     "manufacturer": "Atlas Copco",   "model": "GA 160"},
]

# ── Telemetry scenarios ───────────────────────────────────────────────────
# (sensor_type, base_value, unit, noise_pct)
SENSOR_PROFILES = {
    "truck":          [("temperature", 78.0, "°C", 5), ("vibration", 4.5, "mm/s", 15), ("fuel_level", 65.0, "%", 2)],
    "excavator":      [("temperature", 82.0, "°C", 5), ("pressure",  3.8, "bar", 8),   ("rpm", 2100.0, "RPM", 10)],
    "aircraft_engine":[("temperature", 88.0, "°C", 3), ("vibration", 5.0, "mm/s", 10), ("pressure", 4.1, "bar", 5)],
    "crane":          [("temperature", 65.0, "°C", 5), ("vibration", 3.0, "mm/s", 12)],
    "generator":      [("temperature", 76.0, "°C", 4), ("rpm", 1500.0, "RPM", 3),       ("fuel_level", 80.0, "%", 1)],
    "compressor":     [("pressure", 3.5, "bar", 6),    ("temperature", 72.0, "°C", 5),  ("vibration", 4.0, "mm/s", 8)],
}


def seed():
    print("Initialising database...")
    init_db()

    now = datetime.now(timezone.utc)

    # ── Users ─────────────────────────────────────────────────────────────
    print("\nSeeding users...")
    with get_db() as conn:
        for u in USERS:
            existing = conn.execute(
                "SELECT id FROM users WHERE username = ?", (u["username"],)
            ).fetchone()
            if existing:
                print(f"  ↳ {u['username']} already exists — skipping")
                continue
            conn.execute(
                """INSERT INTO users (id, username, email, hashed_password, role, is_active, created_at)
                   VALUES (?, ?, ?, ?, ?, 1, ?)""",
                (str(uuid.uuid4()), u["username"], u["email"],
                 hash_password(u["password"]), u["role"], now.isoformat())
            )
            print(f"  ✓ {u['username']} ({u['role']})")

    # ── Assets ────────────────────────────────────────────────────────────
    print("\nSeeding assets...")
    asset_ids = {}
    with get_db() as conn:
        for a in ASSETS:
            existing = conn.execute(
                "SELECT id FROM assets WHERE serial_number = ?", (a["serial_number"],)
            ).fetchone()
            if existing:
                asset_ids[a["serial_number"]] = existing["id"]
                print(f"  ↳ {a['name']} already exists — skipping")
                continue
            asset_id = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO assets
                   (id, name, asset_type, serial_number, location, status,
                    health_score, manufacturer, model, commissioned_at, metadata, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'operational', 100.0, ?, ?, ?, '{}', ?, ?)""",
                (asset_id, a["name"], a["asset_type"], a["serial_number"],
                 a["location"], a["manufacturer"], a["model"],
                 (now - timedelta(days=random.randint(180, 730))).isoformat(),
                 now.isoformat(), now.isoformat())
            )
            asset_ids[a["serial_number"]] = asset_id
            print(f"  ✓ {a['name']}")

    # ── Telemetry (20 readings per asset per sensor, last 24 hours) ───────
    print("\nSeeding telemetry readings...")
    for asset in ASSETS:
        aid = asset_ids.get(asset["serial_number"])
        if not aid:
            continue
        profile = SENSOR_PROFILES.get(asset["asset_type"], [])
        for sensor_type, base, unit, noise_pct in profile:
            for i in range(20):
                ts = now - timedelta(hours=24 - i * 1.2)
                noise = base * (noise_pct / 100) * random.uniform(-1, 1)
                # Slight upward drift for last 5 readings on aircraft engines
                drift = (i * 0.3) if (asset["asset_type"] == "aircraft_engine" and i > 15) else 0
                value = round(base + noise + drift, 2)
                tel_id = str(uuid.uuid4())
                with get_db() as conn:
                    conn.execute(
                        """INSERT OR IGNORE INTO telemetry
                           (id, asset_id, sensor_type, value, unit, recorded_at, processed)
                           VALUES (?, ?, ?, ?, ?, ?, 0)""",
                        (tel_id, aid, sensor_type, value, unit, ts.isoformat())
                    )
                process_telemetry_reading(tel_id, aid)

    print("\n✓ Seed complete.")
    print("\nTest credentials:")
    print("  admin    / admin123  (full access)")
    print("  engineer / eng123    (read + write telemetry + ack alerts)")
    print("  viewer   / view123   (read only)")
    print(f"\nSwagger UI → http://127.0.0.1:8000/docs")


if __name__ == "__main__":
    seed()
