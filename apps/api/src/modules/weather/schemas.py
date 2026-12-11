from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel


class WeatherDayOut(BaseModel):
    """Normalized daily weather item returned to API consumers."""

    forecast_date: date
    data_type: str
    provider: str
    temp_max_c: float | None
    temp_min_c: float | None
    temp_avg_c: float | None
    humidity_pct: float | None
    wind_speed_ms: float | None
    solar_rad_mj: float | None
    precip_prob_pct: int | None
    precip_mm: float | None
    is_valid: bool
    fetched_at: datetime


class FarmWeatherResponse(BaseModel):
    """7-day forecast response for a farm."""

    farm_id: UUID
    grid_key: str
    cached: bool
    days: list[WeatherDayOut]


class ProviderHealthOut(BaseModel):
    """Provider circuit-breaker and health summary."""

    name: str
    circuit_open: bool
    last_success: datetime | None
    last_failure: datetime | None
    consecutive_failures: int
    avg_latency_ms: int | None


class LastIngestSummary(BaseModel):
    """Summary of the most recent weather ingestion run."""

    at: datetime | None
    farms_processed: int
    success_rate: float


class WeatherHealthResponse(BaseModel):
    """Admin weather subsystem health payload."""

    providers: list[ProviderHealthOut]
    last_ingest: LastIngestSummary


class IngestTriggerResponse(BaseModel):
    """Response returned when enqueuing a background weather ingest job."""

    status: str
    task_id: str
    scope: str
