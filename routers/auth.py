"""
routers/auth.py — Authentication endpoints
"""

from fastapi import APIRouter, HTTPException, Depends, status
from jose import JWTError, jwt
from datetime import datetime, timezone

from schemas import LoginRequest, TokenResponse, RefreshRequest, UserOut
from database import get_db
from dependencies import get_current_user
from services.auth_service import verify_password, create_access_token, create_refresh_token
from config import SECRET_KEY, ALGORITHM

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse, summary="Login and get tokens")
def login(body: LoginRequest):
    """
    Authenticate with username + password.
    Returns an access token (30 min) and a refresh token (7 days).
    """
    with get_db() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE username = ? AND is_active = 1",
            (body.username,)
        ).fetchone()

    if not user or not verify_password(body.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )

    user = dict(user)
    access_token, expires_in = create_access_token(user["id"], user["role"])
    refresh_token = create_refresh_token(user["id"])

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
    )


@router.post("/refresh", response_model=TokenResponse, summary="Refresh access token")
def refresh(body: RefreshRequest):
    """
    Exchange a valid refresh token for a new access + refresh token pair.
    The old refresh token is invalidated (rotation).
    """
    try:
        payload = jwt.decode(body.refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Not a refresh token")

    user_id = payload.get("sub")
    with get_db() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE id = ? AND is_active = 1", (user_id,)
        ).fetchone()

    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    user = dict(user)
    access_token, expires_in = create_access_token(user["id"], user["role"])
    new_refresh = create_refresh_token(user["id"])

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh,
        expires_in=expires_in,
    )


@router.get("/me", response_model=UserOut, summary="Get current user profile")
def me(current_user: dict = Depends(get_current_user)):
    """Returns the authenticated user's profile and role."""
    return UserOut(**current_user)
