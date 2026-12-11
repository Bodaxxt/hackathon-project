import asyncio
import json
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import redis.asyncio as aioredis
from sqlalchemy import desc, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import get_settings
from core.logging import get_logger
from modules.farms.models import Farm, FarmCrop
from modules.weather.grid import FarmLocation, grid_key, group_farms_by_grid
from modules.weather.metrics import (
    weather_circuit_open,
    weather_fetch_duration_seconds,
    weather_fetch_total,
    weather_snapshots_valid_total,
)
from modules.weather.models import ProviderHealth, WeatherFetchLog, WeatherSnapshot
from modules.weather.providers.base import (
    ProviderError,
    RateLimitError,
    WeatherDay,
    WeatherProvider,
)
from modules.weather.providers.open_meteo import OpenMeteoProvider
from modules.weather.providers.open_weather_map import OpenWeatherMapProvider
from modules.weather.schemas import (
    FarmWeatherResponse,
    LastIngestSummary,
    ProviderHealthOut,
    WeatherDayOut,
    WeatherHealthResponse,
)
from shared.exceptions import AppError

logger = get_logger(__name__)


@dataclass
class IngestResult:
    """Outcome of ingesting weather data for a single farm."""

    farm_id: UUID
    provider: str | None
    records_ingested: int
    success: bool
    error_message: str | None = None


@dataclass
class BatchResult:
    """Outcome of ingesting weather data across all active farms."""

    total_farms: int
    unique_grids: int
    success: int
    failed: int
    duration_ms: int


def validate_weather_day(
    day: WeatherDay,
    today: date | None = None,
) -> tuple[bool, str | None]:
    """Validate normalized WeatherDay against physical and temporal sanity bounds."""
    ref_today = today or datetime.now(tz=UTC).date()
    reasons: list[str] = []

    if day.temp_max_c is not None and (day.temp_max_c > 60.0 or day.temp_max_c < -20.0):
        reasons.append(f"temp_max_c out of range: {day.temp_max_c}")

    if (
        day.temp_max_c is not None
        and day.temp_min_c is not None
        and day.temp_max_c < day.temp_min_c
    ):
        reasons.append(f"temp_max_c ({day.temp_max_c}) < temp_min_c ({day.temp_min_c})")

    if day.humidity_pct is not None and (day.humidity_pct > 100.0 or day.humidity_pct < 0.0):
        reasons.append(f"humidity_pct out of range: {day.humidity_pct}")

    if day.wind_speed_ms is not None and (day.wind_speed_ms > 50.0 or day.wind_speed_ms < 0.0):
        reasons.append(f"wind_speed_ms out of range: {day.wind_speed_ms}")

    if day.solar_rad_mj is not None and (day.solar_rad_mj > 40.0 or day.solar_rad_mj < 0.0):
        reasons.append(f"solar_rad_mj out of range: {day.solar_rad_mj}")

    if day.precip_prob_pct is not None and (day.precip_prob_pct > 100 or day.precip_prob_pct < 0):
        reasons.append(f"precip_prob_pct out of range: {day.precip_prob_pct}")

    if day.precip_mm is not None and (day.precip_mm > 200.0 or day.precip_mm < 0.0):
        reasons.append(f"precip_mm out of range: {day.precip_mm}")

    if day.forecast_date < ref_today - timedelta(
        days=7
    ) or day.forecast_date > ref_today + timedelta(days=14):
        reasons.append(f"forecast_date out of window: {day.forecast_date.isoformat()}")

    if reasons:
        return False, "; ".join(reasons)
    return True, None


def _default_providers() -> list[WeatherProvider]:
    return [OpenMeteoProvider(), OpenWeatherMapProvider()]


async def _get_or_create_health(db: AsyncSession, provider_name: str) -> ProviderHealth:
    res = await db.execute(select(ProviderHealth).where(ProviderHealth.provider == provider_name))
    health = res.scalar_one_or_none()
    if health is None:
        health = ProviderHealth(
            provider=provider_name,
            consecutive_failures=0,
            is_circuit_open=False,
        )
        db.add(health)
        await db.commit()
    return health


def _is_circuit_allowing_request(health: ProviderHealth, now: datetime) -> bool:
    """Return True if circuit is closed or 30-min open window has elapsed (half-open)."""
    if not health.is_circuit_open:
        return True
    if health.circuit_opened_at is None:
        return True
    open_minutes = get_settings().weather_circuit_open_minutes
    return (now - health.circuit_opened_at) >= timedelta(minutes=open_minutes)


async def _record_provider_success(
    db: AsyncSession,
    provider_name: str,
    latency_ms: int,
    now: datetime,
) -> None:
    health = await _get_or_create_health(db, provider_name)
    health.last_success_at = now
    health.consecutive_failures = 0
    health.is_circuit_open = False
    health.circuit_opened_at = None
    if health.avg_latency_ms is None:
        health.avg_latency_ms = latency_ms
    else:
        health.avg_latency_ms = int((health.avg_latency_ms * 0.7) + (latency_ms * 0.3))
    weather_circuit_open.labels(provider=provider_name).set(0)
    await db.commit()


async def _record_provider_failure(
    db: AsyncSession,
    provider_name: str,
    now: datetime,
) -> None:
    threshold = get_settings().weather_circuit_failure_threshold
    health = await _get_or_create_health(db, provider_name)
    health.last_failure_at = now
    health.consecutive_failures += 1
    if health.consecutive_failures >= threshold:
        health.is_circuit_open = True
        health.circuit_opened_at = now
        weather_circuit_open.labels(provider=provider_name).set(1)
    await db.commit()


def _to_decimal(val: float | None) -> Decimal | None:
    if val is None:
        return None
    return Decimal(str(round(val, 2)))


async def _upsert_snapshots(
    db: AsyncSession,
    farm_id: UUID,
    provider_name: str,
    days: list[WeatherDay],
    fetched_at: datetime,
) -> int:
    """Upsert normalized WeatherDay rows into weather_snapshots."""
    if not days:
        return 0

    rows: list[dict[str, Any]] = []
    valid_count = 0
    for day in days:
        is_valid, notes = validate_weather_day(day, today=fetched_at.date())
        if is_valid:
            valid_count += 1
        rows.append(
            {
                "id": uuid4(),
                "farm_id": farm_id,
                "provider": provider_name,
                "fetched_at": fetched_at,
                "forecast_date": day.forecast_date,
                "data_type": day.data_type,
                "temp_max_c": _to_decimal(day.temp_max_c),
                "temp_min_c": _to_decimal(day.temp_min_c),
                "temp_avg_c": _to_decimal(day.temp_avg_c),
                "humidity_pct": _to_decimal(day.humidity_pct),
                "wind_speed_ms": _to_decimal(day.wind_speed_ms),
                "solar_rad_mj": _to_decimal(day.solar_rad_mj),
                "precip_prob_pct": day.precip_prob_pct,
                "precip_mm": _to_decimal(day.precip_mm),
                "raw_payload": day.raw,
                "is_valid": is_valid,
                "validation_notes": notes,
            }
        )

    stmt = pg_insert(WeatherSnapshot).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_weather_snapshots_farm_date_provider_type",
        set_={
            "fetched_at": stmt.excluded.fetched_at,
            "temp_max_c": stmt.excluded.temp_max_c,
            "temp_min_c": stmt.excluded.temp_min_c,
            "temp_avg_c": stmt.excluded.temp_avg_c,
            "humidity_pct": stmt.excluded.humidity_pct,
            "wind_speed_ms": stmt.excluded.wind_speed_ms,
            "solar_rad_mj": stmt.excluded.solar_rad_mj,
            "precip_prob_pct": stmt.excluded.precip_prob_pct,
            "precip_mm": stmt.excluded.precip_mm,
            "raw_payload": stmt.excluded.raw_payload,
            "is_valid": stmt.excluded.is_valid,
            "validation_notes": stmt.excluded.validation_notes,
        },
    )
    await db.execute(stmt)
    await db.commit()

    if valid_count > 0:
        weather_snapshots_valid_total.inc(valid_count)
    return len(rows)


async def _fetch_grid_weather(
    provider: WeatherProvider,
    lat: float,
    lon: float,
) -> tuple[list[WeatherDay], int]:
    """Fetch forecast (7d) + observed (1d) from a provider and return (days, latency_ms)."""
    started = time.perf_counter()
    forecast = await provider.fetch_forecast(lat, lon, days=7)
    try:
        observed = await provider.fetch_observed(lat, lon, days_back=1)
    except ProviderError:
        observed = []
    latency_ms = int((time.perf_counter() - started) * 1000)
    return [*observed, *forecast], latency_ms


async def _get_farm_centroid(db: AsyncSession, farm_id: UUID) -> tuple[float, float]:
    """Load farm centroid (lat, lon) from PostGIS."""
    stmt = select(
        func.ST_Y(func.ST_GeomFromWKB(func.ST_AsBinary(Farm.centroid))).label("lat"),
        func.ST_X(func.ST_GeomFromWKB(func.ST_AsBinary(Farm.centroid))).label("lon"),
    ).where(Farm.id == farm_id, Farm.deleted_at.is_(None))
    row = (await db.execute(stmt)).one_or_none()
    if row is None:
        raise AppError(message="Farm not found.", code="farm_not_found", status_code=404)
    return float(row.lat), float(row.lon)


async def ingest_farm(
    db: AsyncSession,
    farm_id: UUID,
    providers: list[WeatherProvider] | None = None,
    trace_id: str | None = None,
) -> IngestResult:
    """Ingest forecast + observed weather for a single farm with circuit breaker & fallback."""
    run_trace = trace_id or str(uuid4())
    lat, lon = await _get_farm_centroid(db, farm_id)
    provider_list = providers or _default_providers()
    now = datetime.now(tz=UTC)

    for provider in provider_list:
        health = await _get_or_create_health(db, provider.name)
        if not _is_circuit_allowing_request(health, now):
            logger.info(
                "weather_circuit_skipped provider=%s farm_id=%s trace_id=%s",
                provider.name,
                farm_id,
                run_trace,
            )
            continue

        started_at = datetime.now(tz=UTC)
        try:
            days, latency_ms = await _fetch_grid_weather(provider, lat, lon)
            ingested = await _upsert_snapshots(db, farm_id, provider.name, days, started_at)
            await _record_provider_success(db, provider.name, latency_ms, started_at)

            weather_fetch_total.labels(provider=provider.name, status="success").inc()
            weather_fetch_duration_seconds.labels(provider=provider.name).observe(
                latency_ms / 1000.0
            )
            db.add(
                WeatherFetchLog(
                    provider=provider.name,
                    farm_id=farm_id,
                    started_at=started_at,
                    finished_at=datetime.now(tz=UTC),
                    status="success",
                    http_status=200,
                    duration_ms=latency_ms,
                    records_ingested=ingested,
                )
            )
            await db.commit()
            return IngestResult(
                farm_id=farm_id,
                provider=provider.name,
                records_ingested=ingested,
                success=True,
            )
        except RateLimitError as exc:
            await _record_provider_failure(db, provider.name, datetime.now(tz=UTC))
            weather_fetch_total.labels(provider=provider.name, status="rate_limited").inc()
            db.add(
                WeatherFetchLog(
                    provider=provider.name,
                    farm_id=farm_id,
                    started_at=started_at,
                    finished_at=datetime.now(tz=UTC),
                    status="rate_limited",
                    http_status=429,
                    error_message=exc.message,
                    records_ingested=0,
                )
            )
            await db.commit()
        except ProviderError as exc:
            await _record_provider_failure(db, provider.name, datetime.now(tz=UTC))
            weather_fetch_total.labels(provider=provider.name, status="failed").inc()
            db.add(
                WeatherFetchLog(
                    provider=provider.name,
                    farm_id=farm_id,
                    started_at=started_at,
                    finished_at=datetime.now(tz=UTC),
                    status="failed",
                    http_status=exc.http_status,
                    error_message=exc.message,
                    records_ingested=0,
                )
            )
            await db.commit()

    return IngestResult(
        farm_id=farm_id,
        provider=None,
        records_ingested=0,
        success=False,
        error_message="All weather providers failed or have open circuits.",
    )


async def _load_active_farm_locations(db: AsyncSession) -> list[FarmLocation]:
    """Query farms that have at least one active crop."""
    stmt = (
        select(
            Farm.id,
            func.ST_Y(func.ST_GeomFromWKB(func.ST_AsBinary(Farm.centroid))).label("lat"),
            func.ST_X(func.ST_GeomFromWKB(func.ST_AsBinary(Farm.centroid))).label("lon"),
        )
        .join(FarmCrop, FarmCrop.farm_id == Farm.id)
        .where(Farm.deleted_at.is_(None), FarmCrop.is_active.is_(True))
        .distinct()
    )
    rows = (await db.execute(stmt)).all()
    return [FarmLocation(farm_id=r.id, lat=float(r.lat), lon=float(r.lon)) for r in rows]


async def ingest_all_active_farms(
    db: AsyncSession,
    providers: list[WeatherProvider] | None = None,
    trace_id: str | None = None,
) -> BatchResult:
    """Ingest weather for all active farms in batches of 50 with grid deduplication."""
    run_trace = trace_id or str(uuid4())
    started = time.perf_counter()
    locations = await _load_active_farm_locations(db)
    if not locations:
        return BatchResult(
            total_farms=0,
            unique_grids=0,
            success=0,
            failed=0,
            duration_ms=0,
        )

    grouped = group_farms_by_grid(locations)
    provider_list = providers or _default_providers()
    semaphore = asyncio.Semaphore(5)

    success_count = 0
    failed_count = 0
    grid_items = list(grouped.items())

    for offset in range(0, len(grid_items), 50):
        batch = grid_items[offset : offset + 50]

        async def _fetch_one_grid(
            g_key: str,
            farms_in_grid: list[FarmLocation],
        ) -> tuple[str, list[FarmLocation], str | None, list[WeatherDay], int, str | None]:
            async with semaphore:
                rep = farms_in_grid[0]
                now = datetime.now(tz=UTC)
                for provider in provider_list:
                    health = await _get_or_create_health(db, provider.name)
                    if not _is_circuit_allowing_request(health, now):
                        continue
                    try:
                        days, lat_ms = await _fetch_grid_weather(provider, rep.lat, rep.lon)
                        return g_key, farms_in_grid, provider.name, days, lat_ms, None
                    except ProviderError as exc:
                        await _record_provider_failure(db, provider.name, datetime.now(tz=UTC))
                        weather_fetch_total.labels(
                            provider=provider.name,
                            status="rate_limited" if isinstance(exc, RateLimitError) else "failed",
                        ).inc()
                return (
                    g_key,
                    farms_in_grid,
                    None,
                    [],
                    0,
                    "All providers failed for grid cell",
                )

        results = await asyncio.gather(*[_fetch_one_grid(gk, fl) for gk, fl in batch])

        for _g_key, farms_in_grid, prov_name, days, lat_ms, err in results:
            now_dt = datetime.now(tz=UTC)
            if prov_name is None:
                failed_count += len(farms_in_grid)
                db.add(
                    WeatherFetchLog(
                        provider=provider_list[0].name,
                        farm_id=farms_in_grid[0].farm_id,
                        started_at=now_dt,
                        finished_at=datetime.now(tz=UTC),
                        status="failed",
                        error_message=err,
                        records_ingested=0,
                    )
                )
                await db.commit()
                continue

            await _record_provider_success(db, prov_name, lat_ms, now_dt)
            weather_fetch_total.labels(provider=prov_name, status="success").inc()
            weather_fetch_duration_seconds.labels(provider=prov_name).observe(lat_ms / 1000.0)

            total_records = 0
            for loc in farms_in_grid:
                total_records += await _upsert_snapshots(db, loc.farm_id, prov_name, days, now_dt)
                success_count += 1

            db.add(
                WeatherFetchLog(
                    provider=prov_name,
                    farm_id=farms_in_grid[0].farm_id,
                    started_at=now_dt,
                    finished_at=datetime.now(tz=UTC),
                    status="success",
                    http_status=200,
                    duration_ms=lat_ms,
                    records_ingested=total_records,
                )
            )
            await db.commit()

    duration_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "weather_batch_ingest_complete trace_id=%s total_farms=%d "
        "unique_grids=%d success=%d failed=%d duration_ms=%d",
        run_trace,
        len(locations),
        len(grouped),
        success_count,
        failed_count,
        duration_ms,
    )
    return BatchResult(
        total_farms=len(locations),
        unique_grids=len(grouped),
        success=success_count,
        failed=failed_count,
        duration_ms=duration_ms,
    )


async def get_farm_forecast(
    db: AsyncSession,
    redis: aioredis.Redis,
    farm_id: UUID,
    use_cache: bool = True,
) -> FarmWeatherResponse:
    """Return 7-day forecast for a farm from weather_snapshots, cached 1h by grid_key."""
    lat, lon = await _get_farm_centroid(db, farm_id)
    g_key = grid_key(lat, lon)
    cache_key = f"weather:forecast:{g_key}"

    if use_cache:
        cached_raw = await redis.get(cache_key)
        if cached_raw:
            payload = json.loads(cached_raw)
            return FarmWeatherResponse(
                farm_id=farm_id,
                grid_key=g_key,
                cached=True,
                days=[WeatherDayOut.model_validate(item) for item in payload],
            )

    today = datetime.now(tz=UTC).date()
    stmt = (
        select(WeatherSnapshot)
        .where(
            WeatherSnapshot.farm_id == farm_id,
            WeatherSnapshot.data_type == "forecast",
            WeatherSnapshot.forecast_date >= today,
            WeatherSnapshot.is_valid.is_(True),
        )
        .order_by(WeatherSnapshot.forecast_date.asc(), desc(WeatherSnapshot.fetched_at))
    )
    rows = (await db.execute(stmt)).scalars().all()

    seen_dates: set[date] = set()
    days_out: list[WeatherDayOut] = []
    for row in rows:
        if row.forecast_date in seen_dates:
            continue
        seen_dates.add(row.forecast_date)
        days_out.append(
            WeatherDayOut(
                forecast_date=row.forecast_date,
                data_type=row.data_type,
                provider=row.provider,
                temp_max_c=float(row.temp_max_c) if row.temp_max_c is not None else None,
                temp_min_c=float(row.temp_min_c) if row.temp_min_c is not None else None,
                temp_avg_c=float(row.temp_avg_c) if row.temp_avg_c is not None else None,
                humidity_pct=float(row.humidity_pct) if row.humidity_pct is not None else None,
                wind_speed_ms=(float(row.wind_speed_ms) if row.wind_speed_ms is not None else None),
                solar_rad_mj=float(row.solar_rad_mj) if row.solar_rad_mj is not None else None,
                precip_prob_pct=row.precip_prob_pct,
                precip_mm=float(row.precip_mm) if row.precip_mm is not None else None,
                is_valid=row.is_valid,
                fetched_at=row.fetched_at,
            )
        )
        if len(days_out) >= 7:
            break

    if use_cache and days_out:
        ttl = get_settings().weather_cache_ttl_seconds
        await redis.setex(
            cache_key,
            ttl,
            json.dumps([d.model_dump(mode="json") for d in days_out]),
        )

    return FarmWeatherResponse(
        farm_id=farm_id,
        grid_key=g_key,
        cached=False,
        days=days_out,
    )


async def get_weather_health(db: AsyncSession) -> WeatherHealthResponse:
    """Return provider circuit-breaker status and most recent ingest summary."""
    providers_rows = (await db.execute(select(ProviderHealth))).scalars().all()
    providers_out = [
        ProviderHealthOut(
            name=row.provider,
            circuit_open=row.is_circuit_open,
            last_success=row.last_success_at,
            last_failure=row.last_failure_at,
            consecutive_failures=row.consecutive_failures,
            avg_latency_ms=row.avg_latency_ms,
        )
        for row in providers_rows
    ]

    logs = (
        (
            await db.execute(
                select(WeatherFetchLog).order_by(desc(WeatherFetchLog.started_at)).limit(50)
            )
        )
        .scalars()
        .all()
    )
    if not logs:
        last_ingest = LastIngestSummary(at=None, farms_processed=0, success_rate=0.0)
    else:
        success_logs = sum(1 for item in logs if item.status == "success")
        last_ingest = LastIngestSummary(
            at=logs[0].started_at,
            farms_processed=len(logs),
            success_rate=round(success_logs / len(logs), 4),
        )

    return WeatherHealthResponse(providers=providers_out, last_ingest=last_ingest)
