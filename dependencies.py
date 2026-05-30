"""
dependencies.py — FastAPI dependency injection
================================================
JWT decoding, current user extraction, and role enforcement
all live here as reusable FastAPI dependencies.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from datetime import datetime, timezone

from config import SECRET_KEY, ALGORITHM
from database import get_db

security = HTTPBearer()


# ── Token decoding ────────────────────────────────────────────────────────

def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ── Current user dependency ───────────────────────────────────────────────

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    payload = decode_token(credentials.credentials)

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token cannot be used for API access",
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE id = ? AND is_active = 1", (user_id,)
        ).fetchone()

    if not row:
        raise HTTPException(status_code=401, detail="User not found or deactivated")

    return dict(row)


# ── Role enforcement ──────────────────────────────────────────────────────

def require_role(*allowed_roles: str):
    """
    Factory that returns a dependency enforcing role membership.

    Usage:
        @router.post("/assets", dependencies=[Depends(require_role("admin"))])
    """
    def _check(current_user: dict = Depends(get_current_user)):
        if current_user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required role: {' or '.join(allowed_roles)}. "
                       f"Your role: {current_user['role']}",
            )
        return current_user
    return _check


# ── Convenience role shortcuts ────────────────────────────────────────────

def admin_only(current_user: dict = Depends(require_role("admin"))):
    return current_user

def engineer_or_admin(current_user: dict = Depends(require_role("engineer", "admin"))):
    return current_user

def any_authenticated(current_user: dict = Depends(get_current_user)):
    return current_user


# ── Asset existence check ─────────────────────────────────────────────────

def get_asset_or_404(asset_id: str):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM assets WHERE id = ?", (asset_id,)
        ).fetchone()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Asset '{asset_id}' not found",
        )
    return dict(row)
