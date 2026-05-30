"""
routers/assets.py — Asset registry endpoints
"""

import uuid
import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status

from schemas import AssetCreate, AssetUpdate, AssetOut, AssetListResponse
from database import get_db
from dependencies import get_current_user, admin_only, engineer_or_admin, get_asset_or_404

router = APIRouter(prefix="/api/v1/assets", tags=["Assets"])


def _row_to_asset(row: dict) -> AssetOut:
    row["metadata"] = json.loads(row.get("metadata") or "{}")
    return AssetOut(**row)


@router.get("", response_model=AssetListResponse, summary="List all assets")
def list_assets(
    page:      int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status:    str | None = Query(None, description="Filter by status"),
    asset_type: str | None = Query(None, description="Filter by type"),
    location:  str | None = Query(None, description="Filter by location (partial match)"),
    current_user: dict = Depends(get_current_user),
):
    """
    Paginated list of all fleet assets.
    Supports filtering by status, type, and location.
    """
    conditions, params = [], []

    if status:
        conditions.append("status = ?")
        params.append(status)
    if asset_type:
        conditions.append("asset_type = ?")
        params.append(asset_type)
    if location:
        conditions.append("location LIKE ?")
        params.append(f"%{location}%")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    with get_db() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM assets {where}", params
        ).fetchone()[0]

        offset = (page - 1) * page_size
        rows = conn.execute(
            f"SELECT * FROM assets {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            params + [page_size, offset]
        ).fetchall()

    items = [_row_to_asset(dict(r)) for r in rows]
    pages = max(1, (total + page_size - 1) // page_size)

    return AssetListResponse(items=items, total=total, page=page, page_size=page_size, pages=pages)


@router.get("/{asset_id}", response_model=AssetOut, summary="Get asset by ID")
def get_asset(
    asset_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Retrieve a single asset with its latest health score."""
    asset = get_asset_or_404(asset_id)
    return _row_to_asset(asset)


@router.post("", response_model=AssetOut, status_code=201, summary="Register new asset")
def create_asset(
    body: AssetCreate,
    current_user: dict = Depends(admin_only),
):
    """
    Register a new fleet asset. **Admin only.**
    Serial number must be unique across the fleet.
    """
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM assets WHERE serial_number = ?", (body.serial_number,)
        ).fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Asset with serial number '{body.serial_number}' already exists",
            )

        now = datetime.now(timezone.utc).isoformat()
        asset_id = str(uuid.uuid4())

        conn.execute(
            """INSERT INTO assets
               (id, name, asset_type, serial_number, location, status,
                health_score, manufacturer, model, commissioned_at,
                metadata, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'operational', 100.0, ?, ?, ?, ?, ?, ?)""",
            (asset_id, body.name, body.asset_type, body.serial_number,
             body.location, body.manufacturer, body.model,
             body.commissioned_at, json.dumps(body.metadata), now, now)
        )

        row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()

    return _row_to_asset(dict(row))


@router.patch("/{asset_id}", response_model=AssetOut, summary="Update asset")
def update_asset(
    asset_id: str,
    body: AssetUpdate,
    current_user: dict = Depends(engineer_or_admin),
):
    """
    Update asset metadata, location, or status.
    **Engineer or admin only.**
    """
    asset = get_asset_or_404(asset_id)

    updates, params = [], []
    if body.name is not None:
        updates.append("name = ?");     params.append(body.name)
    if body.location is not None:
        updates.append("location = ?"); params.append(body.location)
    if body.status is not None:
        updates.append("status = ?");   params.append(body.status)
    if body.metadata is not None:
        updates.append("metadata = ?"); params.append(json.dumps(body.metadata))

    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    updates.append("updated_at = ?")
    params.append(datetime.now(timezone.utc).isoformat())
    params.append(asset_id)

    with get_db() as conn:
        conn.execute(
            f"UPDATE assets SET {', '.join(updates)} WHERE id = ?", params
        )
        row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()

    return _row_to_asset(dict(row))


@router.delete("/{asset_id}", status_code=204, summary="Decommission asset")
def delete_asset(
    asset_id: str,
    current_user: dict = Depends(admin_only),
):
    """
    Decommission an asset (sets status to 'decommissioned'). **Admin only.**
    Does not hard-delete to preserve telemetry history.
    """
    get_asset_or_404(asset_id)
    now = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        conn.execute(
            "UPDATE assets SET status = 'decommissioned', updated_at = ? WHERE id = ?",
            (now, asset_id)
        )
