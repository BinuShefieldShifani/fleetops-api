"""
main.py — FleetOps API entry point
====================================
Run with:  uvicorn main:app --reload
Docs at:   http://127.0.0.1:8000/docs
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import APP_TITLE, APP_DESCRIPTION, APP_VERSION
from database import init_db
from routers import auth, assets, telemetry, alerts

# ── App ───────────────────────────────────────────────────────────────────

app = FastAPI(
    title=APP_TITLE,
    description=APP_DESCRIPTION,
    version=APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ──────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Startup ───────────────────────────────────────────────────────────────

@app.on_event("startup")
def on_startup():
    init_db()
    print(f"\n FleetOps API running")
    print(f" Docs → http://127.0.0.1:8000/docs\n")

# ── Routers ───────────────────────────────────────────────────────────────

app.include_router(auth.router)
app.include_router(assets.router)
app.include_router(telemetry.router)
app.include_router(alerts.router)

# ── Health check ──────────────────────────────────────────────────────────

@app.get("/health", tags=["System"])
def health():
    """Simple health check — returns 200 if the API is running."""
    return {"status": "ok", "version": APP_VERSION}
