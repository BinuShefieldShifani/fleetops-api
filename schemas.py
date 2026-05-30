"""
schemas.py — Pydantic v2 request/response models
==================================================
Pydantic handles: input validation, serialisation, and OpenAPI schema generation.
"""

from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional, List, Literal
from datetime import datetime


# ── Auth ──────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6)

class TokenResponse(BaseModel):
    access_token:  str
    refresh_token: str
    token_type:    str = "bearer"
    expires_in:    int  # seconds

class RefreshRequest(BaseModel):
    refresh_token: str

class UserOut(BaseModel):
    id:         str
    username:   str
    email:      str
    role:       str
    is_active:  bool
    created_at: str


# ── Assets ────────────────────────────────────────────────────────────────

AssetStatus = Literal["operational", "maintenance", "offline", "decommissioned"]
AssetType   = Literal["truck", "excavator", "crane", "aircraft_engine", "generator", "compressor"]

class AssetCreate(BaseModel):
    name:           str = Field(..., min_length=2, max_length=100)
    asset_type:     AssetType
    serial_number:  str = Field(..., min_length=4, max_length=50)
    location:       str = Field(..., min_length=2, max_length=100)
    manufacturer:   Optional[str] = None
    model:          Optional[str] = None
    commissioned_at: Optional[str] = None
    metadata:       dict = Field(default_factory=dict)

class AssetUpdate(BaseModel):
    name:       Optional[str] = None
    location:   Optional[str] = None
    status:     Optional[AssetStatus] = None
    metadata:   Optional[dict] = None

class AssetOut(BaseModel):
    id:             str
    name:           str
    asset_type:     str
    serial_number:  str
    location:       str
    status:         str
    health_score:   float
    manufacturer:   Optional[str]
    model:          Optional[str]
    commissioned_at: Optional[str]
    metadata:       dict
    created_at:     str
    updated_at:     str

class AssetListResponse(BaseModel):
    items:      List[AssetOut]
    total:      int
    page:       int
    page_size:  int
    pages:      int


# ── Telemetry ─────────────────────────────────────────────────────────────

SensorType = Literal["temperature", "pressure", "vibration", "fuel_level", "rpm"]

class TelemetryCreate(BaseModel):
    sensor_type: SensorType
    value:       float = Field(..., description="Sensor reading value")
    unit:        str   = Field(..., min_length=1, max_length=20)
    recorded_at: Optional[str] = None  # ISO string; defaults to now if omitted

    @field_validator("value")
    @classmethod
    def value_must_be_finite(cls, v):
        import math
        if math.isnan(v) or math.isinf(v):
            raise ValueError("value must be a finite number")
        return v

class TelemetryOut(BaseModel):
    id:          str
    asset_id:    str
    sensor_type: str
    value:       float
    unit:        str
    recorded_at: str
    processed:   bool

class TelemetryIngestResponse(BaseModel):
    message:        str = "Reading accepted — health analysis running in background"
    telemetry_id:   str
    asset_id:       str

class TelemetryListResponse(BaseModel):
    items:      List[TelemetryOut]
    total:      int
    asset_id:   str

class LatestReadingOut(BaseModel):
    asset_id:       str
    sensor_type:    str
    value:          float
    unit:           str
    recorded_at:    str
    health_score:   float
    trend:          str     # "stable" | "degrading" | "improving"
    alert_active:   bool


# ── Alerts ────────────────────────────────────────────────────────────────

AlertSeverity = Literal["warning", "critical"]
AlertStatus   = Literal["active", "acknowledged", "resolved"]

class AlertOut(BaseModel):
    id:              str
    asset_id:        str
    severity:        str
    sensor_type:     str
    message:         str
    value:           float
    threshold:       float
    status:          str
    acknowledged_by: Optional[str]
    acknowledged_at: Optional[str]
    created_at:      str

class AlertListResponse(BaseModel):
    items:      List[AlertOut]
    total:      int
    active:     int
    critical:   int

class AlertSummaryOut(BaseModel):
    total_active:    int
    critical_count:  int
    warning_count:   int
    assets_affected: int
    most_affected_asset: Optional[str]

class AcknowledgeRequest(BaseModel):
    note: Optional[str] = Field(None, max_length=500)


# ── Pagination helper ─────────────────────────────────────────────────────

class PaginationParams(BaseModel):
    page:      int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)
