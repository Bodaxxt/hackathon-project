import asyncio
import time
from datetime import UTC, datetime
from uuid import UUID

from celery import Task, shared_task
from sqlalchemy import and_, delete, or_

from core.db import async_session_factory
from core.logging import get_logger
from modules.weather.models import WeatherSnapshot
from modules.weather.providers.base import ProviderError
from modules.weather.providers.open_meteo import OpenMeteoProvider
from modules.weather.providers.open_weather_map import OpenWeatherMapProvider
from modules.weather.service import (
    _record_provider_failure,
    _record_provider_success,
    ingest_all_active_farms,
    ingest_farm,
)
from worker.beat_schedule import cutoff_timestamps

logger = get_logger(__name__)


async def _run_ingest_all() -> dict[str, int]:
    async with async_session_factory() as db:
        result = await ingest_all_active_farms(db)
        return {
            "total_farms": result.total_farms,
            "unique_grids": result.unique_grids,
            "success": result.success,
            "failed": result.failed,
            "duration_ms": result.duration_ms,
        }


async def _run_ingest_single(farm_id: str) -> dict[str, object]:
    async with async_session_factory() as db:
        result = await ingest_farm(db, UUID(farm_id))
        return {
            "farm_id": str(result.farm_id),
            "provider": result.provider,
            "records_ingested": result.records_ingested,
            "success": result.success,
        }


async def _run_cleanup_snapshots(days: int = 30) -> int:
    valid_cutoff, invalid_cutoff = cutoff_timestamps(days=days)
    async with async_session_factory() as db:
        stmt = delete(WeatherSnapshot).where(
            or_(
                and_(
                    WeatherSnapshot.is_valid.is_(True),
                    WeatherSnapshot.fetched_at < valid_cutoff,
                ),
                and_(
                    WeatherSnapshot.is_valid.is_(False),
                    WeatherSnapshot.fetched_at < invalid_cutoff,
                ),
            )
        )
        res = await db.execute(stmt)
        await db.commit()
        return int(getattr(res, "rowcount", 0) or 0)


async def _run_provider_health_check() -> dict[str, bool]:
    # Cairo reference point for lightweight 1-day forecast health probe
    lat, lon = 29.9792, 31.1342
    outcomes: dict[str, bool] = {}
    async with async_session_factory() as db:
        for provider in (OpenMeteoProvider(), OpenWeatherMapProvider()):
            started = time.perf_counter()
            now = datetime.now(tz=UTC)
            try:
                await provider.fetch_forecast(lat, lon, days=1)
                latency_ms = int((time.perf_counter() - started) * 1000)
                await _record_provider_success(db, provider.name, latency_ms, now)
                outcomes[provider.name] = True
            except ProviderError:
                await _record_provider_failure(db, provider.name, now)
                outcomes[provider.name] = False
    return outcomes


@shared_task(
    bind=True,
    max_retries=3,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=300,
)
def ingest_all_farms_task(self: Task) -> dict[str, int]:
    """Ingest weather forecasts and observations for all active farms."""
    _ = self
    return asyncio.run(_run_ingest_all())


@shared_task(bind=True, max_retries=2)
def ingest_single_farm_task(self: Task, farm_id: str) -> dict[str, object]:
    """Ingest weather for a single farm by UUID string."""
    try:
        return asyncio.run(_run_ingest_single(farm_id))
    except Exception as exc:
        logger.exception("ingest_single_farm_task_failed farm_id=%s", farm_id)
        raise self.retry(exc=exc, countdown=30) from exc


@shared_task
def cleanup_old_snapshots_task(days: int = 30) -> int:
    """Delete weather_snapshots older than 30d (valid) or 7d (invalid)."""
    return asyncio.run(_run_cleanup_snapshots(days=days))


@shared_task
def provider_health_check_task() -> dict[str, bool]:
    """Probe each weather provider and update provider_health state."""
    return asyncio.run(_run_provider_health_check())
