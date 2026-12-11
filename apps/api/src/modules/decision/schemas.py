from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class AdvisoryOut(BaseModel):
    """Serialized daily irrigation advisory."""

    id: UUID
    farm_id: UUID
    farm_crop_id: UUID | None
    advisory_date: date
    generated_at: datetime
    et0_mm: float
    kc: float
    etc_mm: float
    effective_rain_mm: float
    net_irrigation_mm: float
    area_ha: float
    water_liters: int
    action: str
    time_window: str | None
    reason_code: str
    reason_ar: str
    reason_en: str
    override_applied: str | None
    # Override context snapshot varies by rule.
    override_details: dict[str, Any] | None
    engine_version: str
    weather_snapshot_ids: list[UUID]

    model_config = {"from_attributes": True}


class AdvisoryHistoryResponse(BaseModel):
    """Paginated historical advisories for a farm."""

    items: list[AdvisoryOut]
    total: int
    page: int
    page_size: int


class AdvisoryExplainResponse(BaseModel):
    """Full traceability breakdown for the UI 'Why?' explanation drawer."""

    advisory_id: UUID
    farm_id: UUID
    advisory_date: date
    engine_version: str
    et0_mm: float
    et0_breakdown: dict[str, float]
    kc: float
    crop_stage: str | None
    days_since_plant: int | None
    etc_mm: float
    effective_rain_mm: float
    net_irrigation_mm: float
    area_ha: float
    water_liters: int
    action: str
    time_window: str | None
    override_applied: str | None
    override_details: dict[str, Any] | None
    weather_snapshot_ids: list[UUID]
    reason_ar: str
    reason_en: str


class AdminGenerateResponse(BaseModel):
    """Response for admin manual advisory generation."""

    target_date: date
    total: int
    success: int
    failed: int
    duration_ms: int
    failure_reasons: dict[str, int] = Field(default_factory=dict)


class AdminAdvisoryStatsResponse(BaseModel):
    """Aggregate advisory statistics for a date range."""

    total: int
    by_action: dict[str, int]
    avg_water_liters: float
