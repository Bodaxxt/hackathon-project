from uuid import UUID

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.redis import get_redis_client
from modules.auth.dependencies import get_current_user, require_admin
from modules.auth.models import User
from modules.farms.service import get_owned_farm
from modules.weather.schemas import (
    FarmWeatherResponse,
    IngestTriggerResponse,
    WeatherHealthResponse,
)
from modules.weather.service import get_farm_forecast, get_weather_health
from worker.tasks.weather import ingest_all_farms_task, ingest_single_farm_task

router = APIRouter(prefix="/api/v1", tags=["weather"])


@router.post("/admin/weather/ingest", response_model=IngestTriggerResponse)
async def trigger_full_ingest(
    _admin: User = Depends(require_admin),
) -> IngestTriggerResponse:
    """Enqueue full weather ingest across all active farms (admin-only)."""
    task = ingest_all_farms_task.delay()
    return IngestTriggerResponse(
        status="queued",
        task_id=str(task.id),
        scope="all_active_farms",
    )


@router.post("/admin/weather/ingest/{farm_id}", response_model=IngestTriggerResponse)
async def trigger_farm_ingest(
    farm_id: UUID,
    _admin: User = Depends(require_admin),
) -> IngestTriggerResponse:
    """Enqueue weather ingest for a single farm (admin-only)."""
    task = ingest_single_farm_task.delay(str(farm_id))
    return IngestTriggerResponse(
        status="queued",
        task_id=str(task.id),
        scope=f"farm:{farm_id}",
    )


@router.get("/admin/weather/health", response_model=WeatherHealthResponse)
async def admin_weather_health(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> WeatherHealthResponse:
    """Return weather provider circuit-breaker status and recent ingest stats."""
    return await get_weather_health(db)


@router.get("/health/weather", response_model=WeatherHealthResponse)
async def observability_weather_health(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> WeatherHealthResponse:
    """Observability endpoint returning weather provider health (admin-only)."""
    return await get_weather_health(db)


@router.get(
    "/admin/weather/farms/{farm_id}/forecast",
    response_model=FarmWeatherResponse,
)
async def admin_farm_forecast(
    farm_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis_client),
) -> FarmWeatherResponse:
    """Return normalized 7-day forecast for any farm for QA/debugging (admin-only)."""
    return await get_farm_forecast(db, redis, farm_id, use_cache=False)


@router.get("/farms/{farm_id}/weather", response_model=FarmWeatherResponse)
async def farmer_farm_weather(
    farm_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis_client),
) -> FarmWeatherResponse:
    """Return 7-day weather forecast for an owned farm (1h Redis cache by grid)."""
    await get_owned_farm(db, farm_id, current_user.id)
    return await get_farm_forecast(db, redis, farm_id, use_cache=True)
