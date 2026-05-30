"""
routers/alerts.py — Alert management endpoints
"""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query

from schemas import AlertOut, AlertListResponse, AlertSummaryOut, AcknowledgeRequest
from database import get_db
from dependencies import get_current_user, engineer_or_admin

router = APIRouter(prefix="/api/v1/alerts", tags=["Alerts"])


@router.get("", response_model=AlertListResponse, summary="List alerts")
def list_alerts(
    severity:  str | None = Query(None, description="warning or critical"),
    status:    str | None = Query(None, description="active, acknowledged, resolved"),
    asset_id:  str | None = Query(None),
    page:      int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
):
    """
    List alerts with optional filters.
    Defaults to showing all statuses — filter by status='active' for live dashboard.
    """
    conditions, params = [], []

    if severity:
        conditions.append("severity = ?");  params.append(severity)
    if status:
        conditions.append("status = ?");    params.append(status)
    if asset_id:
        conditions.append("asset_id = ?");  params.append(asset_id)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    with get_db() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM alerts {where}", params
        ).fetchone()[0]

        active = conn.execute(
            "SELECT COUNT(*) FROM alerts WHERE status = 'active'"
        ).fetchone()[0]

        critical = conn.execute(
            "SELECT COUNT(*) FROM alerts WHERE status = 'active' AND severity = 'critical'"
        ).fetchone()[0]

        offset = (page - 1) * page_size
        rows = conn.execute(
            f"SELECT * FROM alerts {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            params + [page_size, offset]
        ).fetchall()

    items = [AlertOut(**dict(r)) for r in rows]
    return AlertListResponse(items=items, total=total, active=active, critical=critical)


@router.patch(
    "/{alert_id}/acknowledge",
    response_model=AlertOut,
    summary="Acknowledge an alert",
)
def acknowledge_alert(
    alert_id: str,
    body: AcknowledgeRequest,
    current_user: dict = Depends(engineer_or_admin),
):
    """
    Mark an alert as acknowledged. **Engineer or admin only.**
    Records who acknowledged it and when.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM alerts WHERE id = ?", (alert_id,)
        ).fetchone()

        if not row:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="Alert not found")

        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """UPDATE alerts
               SET status = 'acknowledged', acknowledged_by = ?,
                   acknowledged_at = ?
               WHERE id = ?""",
            (current_user["username"], now, alert_id)
        )
        row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()

    return AlertOut(**dict(row))


@router.get("/summary", response_model=AlertSummaryOut, summary="Fleet-wide alert summary")
def alert_summary(current_user: dict = Depends(get_current_user)):
    """
    Returns a fleet-wide summary of active alerts.
    Useful for a dashboard header or monitoring widget.
    """
    with get_db() as conn:
        total_active = conn.execute(
            "SELECT COUNT(*) FROM alerts WHERE status = 'active'"
        ).fetchone()[0]

        critical_count = conn.execute(
            "SELECT COUNT(*) FROM alerts WHERE status = 'active' AND severity = 'critical'"
        ).fetchone()[0]

        warning_count = conn.execute(
            "SELECT COUNT(*) FROM alerts WHERE status = 'active' AND severity = 'warning'"
        ).fetchone()[0]

        assets_affected = conn.execute(
            "SELECT COUNT(DISTINCT asset_id) FROM alerts WHERE status = 'active'"
        ).fetchone()[0]

        most_affected = conn.execute(
            """SELECT asset_id, COUNT(*) as cnt FROM alerts
               WHERE status = 'active'
               GROUP BY asset_id ORDER BY cnt DESC LIMIT 1"""
        ).fetchone()

    return AlertSummaryOut(
        total_active=total_active,
        critical_count=critical_count,
        warning_count=warning_count,
        assets_affected=assets_affected,
        most_affected_asset=most_affected["asset_id"] if most_affected else None,
    )
