"""
services/health_service.py — Async background health scoring
=============================================================
This is the key async component that runs AFTER the API returns 202.

When a telemetry reading is ingested:
  1. API returns 202 Accepted immediately (fast response to caller)
  2. This service runs in the background:
     a. Checks reading against thresholds → creates alerts if breached
     b. Fetches last 10 readings for that sensor → computes rolling health score
     c. Updates the asset's health_score in the database
     d. Marks the telemetry record as processed

This pattern is exactly how Volvo's real telematics backend works —
the truck doesn't wait for analysis, it just fires and forgets.
"""

import sqlite3
from datetime import datetime, timezone
import uuid
import statistics

from config import THRESHOLDS
from database import get_db


def process_telemetry_reading(telemetry_id: str, asset_id: str):
    """
    Background task — called by FastAPI BackgroundTasks after 202 response.
    Runs synchronously in a thread pool (FastAPI handles this automatically).
    """
    with get_db() as conn:
        # ── 1. Load the reading ───────────────────────────────────────────
        row = conn.execute(
            "SELECT * FROM telemetry WHERE id = ?", (telemetry_id,)
        ).fetchone()
        if not row:
            return
        reading = dict(row)

        sensor_type = reading["sensor_type"]
        value       = reading["value"]

        # ── 2. Threshold check → create alert if breached ────────────────
        thresholds = THRESHOLDS.get(sensor_type, {})
        alert_created = False

        if thresholds:
            severity = _check_threshold(sensor_type, value, thresholds)
            if severity:
                alert_id = str(uuid.uuid4())
                threshold_val = thresholds.get(severity, 0)
                message = _build_alert_message(sensor_type, value, severity, threshold_val)

                # Only create alert if no active alert already exists for this sensor
                existing = conn.execute(
                    """SELECT id FROM alerts
                       WHERE asset_id = ? AND sensor_type = ? AND status = 'active'
                       LIMIT 1""",
                    (asset_id, sensor_type)
                ).fetchone()

                if not existing:
                    conn.execute(
                        """INSERT INTO alerts
                           (id, asset_id, telemetry_id, severity, sensor_type,
                            message, value, threshold, status, created_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)""",
                        (alert_id, asset_id, telemetry_id, severity, sensor_type,
                         message, value, threshold_val,
                         datetime.now(timezone.utc).isoformat())
                    )
                    alert_created = True

        # ── 3. Rolling health score from last 10 readings ────────────────
        recent = conn.execute(
            """SELECT value FROM telemetry
               WHERE asset_id = ? AND sensor_type = ?
               ORDER BY recorded_at DESC LIMIT 10""",
            (asset_id, sensor_type)
        ).fetchall()

        recent_values = [r["value"] for r in recent]
        health_score  = _compute_health_score(sensor_type, recent_values, thresholds)

        # ── 4. Update asset health score ──────────────────────────────────
        conn.execute(
            """UPDATE assets SET health_score = ?, updated_at = ?
               WHERE id = ?""",
            (health_score, datetime.now(timezone.utc).isoformat(), asset_id)
        )

        # ── 5. Mark as processed ──────────────────────────────────────────
        conn.execute(
            "UPDATE telemetry SET processed = 1 WHERE id = ?",
            (telemetry_id,)
        )


def _check_threshold(sensor_type: str, value: float, thresholds: dict) -> str | None:
    """
    Returns 'critical', 'warning', or None.
    Fuel level is inverse (low is bad), everything else high is bad.
    """
    is_inverse = (sensor_type == "fuel_level")

    if is_inverse:
        if value <= thresholds.get("critical", 0):
            return "critical"
        if value <= thresholds.get("warning", 0):
            return "warning"
    else:
        if value >= thresholds.get("critical", float("inf")):
            return "critical"
        if value >= thresholds.get("warning", float("inf")):
            return "warning"
    return None


def _compute_health_score(
    sensor_type: str, values: list[float], thresholds: dict
) -> float:
    """
    Maps the current reading to a 0–100 health score.
    100 = fully healthy, 0 = at failure threshold.

    Uses linear interpolation between nominal (100) and critical (0).
    """
    if not values or not thresholds:
        return 100.0

    current    = values[0]
    warning    = thresholds.get("warning", None)
    critical   = thresholds.get("critical", None)
    is_inverse = (sensor_type == "fuel_level")

    if warning is None or critical is None:
        return 100.0

    if is_inverse:
        # Low = bad: fuel_level. Score 100 at warning*2, 0 at critical
        nominal = warning * 2
        if current >= nominal:
            score = 100.0
        elif current <= critical:
            score = 0.0
        else:
            score = (current - critical) / (nominal - critical) * 100
    else:
        # High = bad: temp, pressure, vibration, rpm
        nominal = warning * 0.7
        if current <= nominal:
            score = 100.0
        elif current >= critical:
            score = 0.0
        else:
            score = (critical - current) / (critical - nominal) * 100

    # Slight adjustment based on trend (last 5 readings)
    if len(values) >= 3:
        trend = _compute_trend(values[:5])
        if trend == "degrading":
            score = max(score - 5, 0)
        elif trend == "improving":
            score = min(score + 3, 100)

    return round(max(0.0, min(100.0, score)), 2)


def _compute_trend(values: list[float]) -> str:
    """Compares recent mean vs older mean to determine trend direction."""
    if len(values) < 3:
        return "stable"
    mid   = len(values) // 2
    newer = statistics.mean(values[:mid])
    older = statistics.mean(values[mid:])
    diff  = newer - older
    if abs(diff) < 0.5:
        return "stable"
    return "degrading" if diff > 0 else "improving"


def _build_alert_message(
    sensor_type: str, value: float, severity: str, threshold: float
) -> str:
    direction = "below" if sensor_type == "fuel_level" else "above"
    return (
        f"{severity.upper()}: {sensor_type.replace('_', ' ').title()} "
        f"reading {value:.2f} is {direction} {severity} threshold of {threshold:.2f}"
    )


def get_trend_for_asset_sensor(asset_id: str, sensor_type: str) -> str:
    """Used by the /latest endpoint to show trend direction."""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT value FROM telemetry
               WHERE asset_id = ? AND sensor_type = ?
               ORDER BY recorded_at DESC LIMIT 5""",
            (asset_id, sensor_type)
        ).fetchall()
    values = [r["value"] for r in rows]
    return _compute_trend(values)
