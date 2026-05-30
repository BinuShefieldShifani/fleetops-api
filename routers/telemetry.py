"""
routers/telemetry.py — Telemetry ingestion and query endpoints
"""

import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, BackgroundTasks, Query, HTTPException

from schemas import (
    TelemetryCreate, TelemetryOut, TelemetryIngestResponse,
    TelemetryListResponse, LatestReadingOut
)
from database import get_db
from dependencies import get_current_user, engineer_or_admin, get_asset_or_404
from services.health_service import process_telemetry_reading, get_trend_for_asset_sensor

router = APIRouter(prefix="/api/v1/telemetry", tags=["Telemetry"])


@router.post(
    "/{asset_id}",
    response_model=TelemetryIngestResponse,
    status_code=202,
    summary="Ingest sensor reading",
)
def ingest_reading(
    asset_id: str,
    body: TelemetryCreate,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(engineer_or_admin),
):
    """
    Ingest a sensor reading for an asset.

    **Returns 202 Accepted immediately** — health scoring and alert evaluation
    run as a background task so the caller isn't blocked.

    This is the async pattern: fire-and-forget with background processing.
    Typical use: an IoT gateway POSTs readings every 30 seconds per asset.
    """
    get_asset_or_404(asset_id)

    recorded_at = body.recorded_at or datetime.now(timezone.utc).isoformat()
    telemetry_id = str(uuid.uuid4())

    with get_db() as conn:
        conn.execute(
            """INSERT INTO telemetry
               (id, asset_id, sensor_type, value, unit, recorded_at, processed)
               VALUES (?, ?, ?, ?, ?, ?, 0)""",
            (telemetry_id, asset_id, body.sensor_type,
             body.value, body.unit, recorded_at)
        )

    # ← This runs AFTER the 202 response is sent to the caller
    background_tasks.add_task(
        process_telemetry_reading, telemetry_id, asset_id
    )

    return TelemetryIngestResponse(
        telemetry_id=telemetry_id,
        asset_id=asset_id,
    )


@router.get(
    "/{asset_id}",
    response_model=TelemetryListResponse,
    summary="Query telemetry history",
)
def get_telemetry(
    asset_id: str,
    sensor_type: str | None = Query(None, description="Filter by sensor type"),
    from_dt:    str | None = Query(None, alias="from", description="ISO datetime start"),
    to_dt:      str | None = Query(None, alias="to",   description="ISO datetime end"),
    limit:      int = Query(100, ge=1, le=1000),
    current_user: dict = Depends(get_current_user),
):
    """
    Query sensor reading history for an asset.
    Supports filtering by sensor type and time range.
    """
    get_asset_or_404(asset_id)

    conditions = ["asset_id = ?"]
    params     = [asset_id]

    if sensor_type:
        conditions.append("sensor_type = ?")
        params.append(sensor_type)
    if from_dt:
        conditions.append("recorded_at >= ?")
        params.append(from_dt)
    if to_dt:
        conditions.append("recorded_at <= ?")
        params.append(to_dt)

    where = "WHERE " + " AND ".join(conditions)

    with get_db() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM telemetry {where}", params
        ).fetchone()[0]

        rows = conn.execute(
            f"SELECT * FROM telemetry {where} ORDER BY recorded_at DESC LIMIT ?",
            params + [limit]
        ).fetchall()

    items = [TelemetryOut(**dict(r), processed=bool(dict(r)["processed"])) for r in rows]
    return TelemetryListResponse(items=items, total=total, asset_id=asset_id)


@router.get(
    "/{asset_id}/latest",
    response_model=LatestReadingOut,
    summary="Get latest reading + health score",
)
def get_latest(
    asset_id: str,
    sensor_type: str = Query(..., description="Sensor type to query"),
    current_user: dict = Depends(get_current_user),
):
    """
    Returns the most recent reading for a sensor, plus the computed health score
    and trend direction (stable / degrading / improving).
    """
    get_asset_or_404(asset_id)

    with get_db() as conn:
        row = conn.execute(
            """SELECT t.*, a.health_score FROM telemetry t
               JOIN assets a ON t.asset_id = a.id
               WHERE t.asset_id = ? AND t.sensor_type = ?
               ORDER BY t.recorded_at DESC LIMIT 1""",
            (asset_id, sensor_type)
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"No {sensor_type} readings found for asset {asset_id}"
        )

    row = dict(row)
    active_alert = False

    with get_db() as conn:
        alert = conn.execute(
            """SELECT id FROM alerts
               WHERE asset_id = ? AND sensor_type = ? AND status = 'active' LIMIT 1""",
            (asset_id, sensor_type)
        ).fetchone()
        active_alert = alert is not None

    trend = get_trend_for_asset_sensor(asset_id, sensor_type)

    return LatestReadingOut(
        asset_id=asset_id,
        sensor_type=row["sensor_type"],
        value=row["value"],
        unit=row["unit"],
        recorded_at=row["recorded_at"],
        health_score=row["health_score"],
        trend=trend,
        alert_active=active_alert,
    )
