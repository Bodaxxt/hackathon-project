import asyncio
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import desc, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.logging import get_logger
from modules.decision.et0 import Et0Breakdown, compute_et0_breakdown
from modules.decision.kc import resolve_stage
from modules.decision.metrics import advisories_generated_total
from modules.decision.models import Advisory, AdvisoryOverride, CropStageLog
from modules.decision.overrides import OverrideMatch, evaluate_overrides
from modules.decision.rain import effective_rain_mm
from modules.decision.schemas import (
    AdminAdvisoryStatsResponse,
    AdvisoryExplainResponse,
    AdvisoryOut,
)
from modules.farms.models import Farm, FarmCrop
from modules.weather.models import WeatherSnapshot
from shared.exceptions import AppError

logger = get_logger(__name__)

ENGINE_VERSION = "1.0.0"
DEFAULT_ELEVATION_M = 25.0  # Nile Delta / Valley baseline elevation when terrain DEM is absent


class NoWeatherDataError(AppError):
    """Raised when no valid weather snapshot exists for the target farm and date."""

    def __init__(self, farm_id: UUID, target_date: date) -> None:
        super().__init__(
            message=(
                f"No valid weather snapshot found for farm {farm_id} on "
                f"{target_date.isoformat()}."
            ),
            code="no_weather_data",
            status_code=422,
        )


@dataclass
class DecisionBatchResult:
    """Summary of batch advisory generation across all active farm crops."""

    total: int
    success: int
    failed: int
    duration_ms: int
    failure_reasons: dict[str, int] = field(default_factory=dict)


def _build_reasons(
    *,
    action: str,
    water_liters: int,
    crop_name_ar: str,
    crop_name_en: str,
    override_match: OverrideMatch | None,
) -> tuple[str, str, str]:
    """Return (reason_code, reason_ar, reason_en)."""
    if override_match is not None:
        if override_match.rule_id in {"rain_heavy_48h", "rain_light_48h"}:
            reason_code = "rain_expected"
        elif override_match.rule_id == "heat_stress":
            reason_code = "heat_stress"
        else:
            reason_code = "normal"

        if action == "postpone":
            return (
                reason_code,
                f"{override_match.name_ar} — لا حاجة للري اليوم لمحصول {crop_name_ar}.",
                f"{override_match.name_en} — no irrigation needed today for {crop_name_en}.",
            )
        if action == "reduce":
            return (
                reason_code,
                f"{override_match.name_ar} — يُنصح بري {water_liters} لتر لمحصول {crop_name_ar}.",
                f"{override_match.name_en} — apply {water_liters} L for {crop_name_en}.",
            )
        return (
            reason_code,
            f"{override_match.name_ar} — يُنصح بري {water_liters} لتر لمحصول {crop_name_ar}.",
            f"{override_match.name_en} — apply {water_liters} L for {crop_name_en}.",
        )

    if action == "skip":
        return (
            "normal",
            f"الأمطار المتوقعة تغطي احتياج محصول {crop_name_ar} اليوم.",
            f"Expected rainfall covers today's water demand for {crop_name_en}.",
        )

    return (
        "normal",
        f"احتياج محصول {crop_name_ar} اليوم هو {water_liters} لتر.",
        f"Today's irrigation requirement for {crop_name_en} is {water_liters} L.",
    )


async def _get_farm_lat_lon(db: AsyncSession, farm_id: UUID) -> tuple[Farm, float, float]:
    """Load Farm ORM model along with its PostGIS centroid latitude and longitude."""
    farm = (
        await db.execute(select(Farm).where(Farm.id == farm_id, Farm.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if farm is None:
        raise AppError(message="Farm not found.", code="farm_not_found", status_code=404)

    coord_row = (
        await db.execute(
            select(
                func.ST_Y(func.ST_GeomFromWKB(func.ST_AsBinary(Farm.centroid))).label("lat"),
                func.ST_X(func.ST_GeomFromWKB(func.ST_AsBinary(Farm.centroid))).label("lon"),
            ).where(Farm.id == farm_id)
        )
    ).one()
    return farm, float(coord_row.lat), float(coord_row.lon)


async def _load_weather_window(
    db: AsyncSession,
    farm_id: UUID,
    target_date: date,
) -> tuple[WeatherSnapshot, WeatherSnapshot | None]:
    """Load valid weather snapshot for target_date and optional next-day snapshot (48h window)."""
    next_date = target_date + timedelta(days=1)
    stmt = (
        select(WeatherSnapshot)
        .where(
            WeatherSnapshot.farm_id == farm_id,
            WeatherSnapshot.forecast_date.in_([target_date, next_date]),
            WeatherSnapshot.is_valid.is_(True),
        )
        .order_by(desc(WeatherSnapshot.fetched_at))
    )
    rows = (await db.execute(stmt)).scalars().all()

    snap_today = next((r for r in rows if r.forecast_date == target_date), None)
    if snap_today is None:
        raise NoWeatherDataError(farm_id=farm_id, target_date=target_date)

    snap_tomorrow = next((r for r in rows if r.forecast_date == next_date), None)
    return snap_today, snap_tomorrow


async def _upsert_stage_log(
    db: AsyncSession,
    farm_crop_id: UUID,
    computed_on: date,
    days_since_plant: int,
    stage: str,
    kc_value: float,
) -> None:
    """Persist daily crop stage resolution into crop_stage_log."""
    stmt = pg_insert(CropStageLog).values(
        {
            "id": uuid4(),
            "farm_crop_id": farm_crop_id,
            "computed_on": computed_on,
            "days_since_plant": days_since_plant,
            "current_stage": stage,
            "kc_value": Decimal(f"{kc_value:.3f}"),
        }
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_crop_stage_log_farm_crop_date",
        set_={
            "days_since_plant": stmt.excluded.days_since_plant,
            "current_stage": stmt.excluded.current_stage,
            "kc_value": stmt.excluded.kc_value,
        },
    )
    await db.execute(stmt)


async def generate_advisory(
    db: AsyncSession,
    farm_id: UUID,
    farm_crop_id: UUID,
    target_date: date,
) -> Advisory:
    """Run the full FAO-56 decision pipeline and persist an idempotent Advisory."""
    farm, lat, _lon = await _get_farm_lat_lon(db, farm_id)

    fc = (
        await db.execute(
            select(FarmCrop)
            .options(selectinload(FarmCrop.crop))
            .where(
                FarmCrop.id == farm_crop_id,
                FarmCrop.farm_id == farm_id,
                FarmCrop.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if fc is None:
        raise AppError(
            message="Active crop assignment not found for this farm.",
            code="no_crop",
            status_code=404,
        )

    snap_today, snap_tomorrow = await _load_weather_window(db, farm_id, target_date)

    et0_bd: Et0Breakdown = compute_et0_breakdown(
        t_max_c=float(snap_today.temp_max_c) if snap_today.temp_max_c is not None else None,
        t_min_c=float(snap_today.temp_min_c) if snap_today.temp_min_c is not None else None,
        rh_mean_pct=(
            float(snap_today.humidity_pct) if snap_today.humidity_pct is not None else None
        ),
        wind_speed_ms=(
            float(snap_today.wind_speed_ms) if snap_today.wind_speed_ms is not None else None
        ),
        solar_rad_mj=(
            float(snap_today.solar_rad_mj) if snap_today.solar_rad_mj is not None else None
        ),
        latitude_deg=lat,
        elevation_m=DEFAULT_ELEVATION_M,
        day_of_year=target_date.timetuple().tm_yday,
    )

    stage_res = resolve_stage(
        planting_date=fc.planting_date,
        today=target_date,
        stage_lengths=fc.crop.stage_lengths,
        kc_ini=float(fc.crop.kc_ini),
        kc_mid=float(fc.crop.kc_mid),
        kc_end=float(fc.crop.kc_end),
        u2=et0_bd.u2,
        rh_min_pct=(
            float(snap_today.humidity_pct) if snap_today.humidity_pct is not None else None
        ),
        max_height_m=float(fc.crop.max_height_m),
    )

    await _upsert_stage_log(
        db=db,
        farm_crop_id=fc.id,
        computed_on=target_date,
        days_since_plant=stage_res.days_since_plant,
        stage=stage_res.stage,
        kc_value=stage_res.kc,
    )

    etc_mm = et0_bd.et0_mm * stage_res.kc
    precip_mm = float(snap_today.precip_mm) if snap_today.precip_mm is not None else 0.0
    precip_prob = snap_today.precip_prob_pct
    eff_rain_mm = effective_rain_mm(precip_mm, precip_prob)
    net_mm = max(0.0, etc_mm - eff_rain_mm)

    # 1 mm over 1 hectare = 10,000 liters
    area_ha = float(farm.area_ha)
    water_liters = int(round(net_mm * area_ha * 10_000.0))

    # Build 48h context and evaluate override rules in priority order
    probs_48h = [
        p
        for p in [precip_prob, snap_tomorrow.precip_prob_pct if snap_tomorrow else None]
        if p is not None
    ]
    rains_48h = [
        precip_mm,
        (
            float(snap_tomorrow.precip_mm)
            if snap_tomorrow and snap_tomorrow.precip_mm is not None
            else 0.0
        ),
    ]
    context: dict[str, float] = {
        "max_precip_prob_48h": float(max(probs_48h)) if probs_48h else 0.0,
        "max_precip_mm_48h": float(max(rains_48h)),
        "temp_max_c": float(snap_today.temp_max_c or 0.0),
        "temp_min_c": float(snap_today.temp_min_c or 0.0),
        "temp_avg_c": float(snap_today.temp_avg_c or 0.0),
        "wind_speed_ms": et0_bd.u2,
        "humidity_pct": float(snap_today.humidity_pct or 0.0),
        "solar_rad_mj": float(snap_today.solar_rad_mj or 0.0),
        "et0_mm": et0_bd.et0_mm,
        "etc_mm": round(etc_mm, 3),
    }

    rules = (
        (await db.execute(select(AdvisoryOverride).where(AdvisoryOverride.is_active.is_(True))))
        .scalars()
        .all()
    )
    match = evaluate_overrides(list(rules), context)

    action = "irrigate" if water_liters > 0 else "skip"
    time_window: str | None = "early_morning" if action == "irrigate" else None
    override_applied: str | None = None
    override_details: dict[str, Any] | None = None

    if match is not None:
        override_applied = match.rule_id
        override_details = {
            **match.details,
            "stage": stage_res.stage,
            "days_since_plant": stage_res.days_since_plant,
        }
        action = match.action
        if match.water_liters_multiplier is not None:
            water_liters = int(round(water_liters * match.water_liters_multiplier))
        if match.time_window is not None:
            time_window = match.time_window
        elif action in {"postpone", "skip"}:
            time_window = None

    reason_code, reason_ar, reason_en = _build_reasons(
        action=action,
        water_liters=water_liters,
        crop_name_ar=fc.crop.name_ar,
        crop_name_en=fc.crop.name_en,
        override_match=match,
    )

    snapshot_ids = [snap_today.id]
    if snap_tomorrow is not None:
        snapshot_ids.append(snap_tomorrow.id)

    now = datetime.now(tz=UTC)
    values: dict[str, Any] = {
        "id": uuid4(),
        "farm_id": farm_id,
        "farm_crop_id": fc.id,
        "advisory_date": target_date,
        "generated_at": now,
        "et0_mm": Decimal(f"{et0_bd.et0_mm:.3f}"),
        "kc": Decimal(f"{stage_res.kc:.3f}"),
        "etc_mm": Decimal(f"{etc_mm:.3f}"),
        "effective_rain_mm": Decimal(f"{eff_rain_mm:.3f}"),
        "net_irrigation_mm": Decimal(f"{net_mm:.3f}"),
        "area_ha": Decimal(f"{area_ha:.4f}"),
        "water_liters": water_liters,
        "action": action,
        "time_window": time_window,
        "reason_code": reason_code,
        "reason_ar": reason_ar,
        "reason_en": reason_en,
        "override_applied": override_applied,
        "override_details": override_details,
        "engine_version": ENGINE_VERSION,
        "weather_snapshot_ids": snapshot_ids,
    }

    stmt = pg_insert(Advisory).values(values)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_advisories_farm_crop_date_version",
        set_={
            "generated_at": stmt.excluded.generated_at,
            "et0_mm": stmt.excluded.et0_mm,
            "kc": stmt.excluded.kc,
            "etc_mm": stmt.excluded.etc_mm,
            "effective_rain_mm": stmt.excluded.effective_rain_mm,
            "net_irrigation_mm": stmt.excluded.net_irrigation_mm,
            "area_ha": stmt.excluded.area_ha,
            "water_liters": stmt.excluded.water_liters,
            "action": stmt.excluded.action,
            "time_window": stmt.excluded.time_window,
            "reason_code": stmt.excluded.reason_code,
            "reason_ar": stmt.excluded.reason_ar,
            "reason_en": stmt.excluded.reason_en,
            "override_applied": stmt.excluded.override_applied,
            "override_details": stmt.excluded.override_details,
            "weather_snapshot_ids": stmt.excluded.weather_snapshot_ids,
        },
    )
    await db.execute(stmt)
    await db.commit()

    advisories_generated_total.labels(action=action).inc()

    saved = (
        await db.execute(
            select(Advisory).where(
                Advisory.farm_id == farm_id,
                Advisory.farm_crop_id == fc.id,
                Advisory.advisory_date == target_date,
                Advisory.engine_version == ENGINE_VERSION,
            )
        )
    ).scalar_one()
    return saved


async def generate_all_advisories(
    db: AsyncSession,
    target_date: date,
) -> DecisionBatchResult:
    """Generate advisories for all active farm crops in batches of 100 (concurrency 10)."""
    started = time.perf_counter()
    active_fcs = (
        (
            await db.execute(
                select(FarmCrop)
                .join(Farm, Farm.id == FarmCrop.farm_id)
                .where(Farm.deleted_at.is_(None), FarmCrop.is_active.is_(True))
            )
        )
        .scalars()
        .all()
    )

    success = 0
    failed = 0
    reasons: Counter[str] = Counter()
    semaphore = asyncio.Semaphore(10)

    for offset in range(0, len(active_fcs), 100):
        batch = active_fcs[offset : offset + 100]
        # Serialize DB access inside semaphore while capping batch concurrency
        for fc in batch:
            async with semaphore:
                try:
                    await generate_advisory(db, fc.farm_id, fc.id, target_date)
                    success += 1
                except AppError as exc:
                    failed += 1
                    reasons[exc.code] += 1
                    logger.warning(
                        "advisory_generation_skipped farm_id=%s farm_crop_id=%s code=%s",
                        fc.farm_id,
                        fc.id,
                        exc.code,
                    )
                except Exception:
                    failed += 1
                    reasons["unexpected_error"] += 1
                    logger.exception(
                        "advisory_generation_failed farm_id=%s farm_crop_id=%s",
                        fc.farm_id,
                        fc.id,
                    )

    duration_ms = int((time.perf_counter() - started) * 1000)
    return DecisionBatchResult(
        total=len(active_fcs),
        success=success,
        failed=failed,
        duration_ms=duration_ms,
        failure_reasons=dict(reasons),
    )


async def get_or_generate_today_advisory(
    db: AsyncSession,
    farm_id: UUID,
    today: date | None = None,
) -> AdvisoryOut:
    """Return today's advisory for a farm, generating on-demand if missing."""
    target_date = today or datetime.now(tz=UTC).date()
    existing = (
        await db.execute(
            select(Advisory)
            .where(
                Advisory.farm_id == farm_id,
                Advisory.advisory_date == target_date,
                Advisory.engine_version == ENGINE_VERSION,
            )
            .order_by(desc(Advisory.generated_at))
            .limit(1)
        )
    ).scalar_one_or_none()

    if existing is not None:
        return AdvisoryOut.model_validate(existing)

    active_fc = (
        await db.execute(
            select(FarmCrop)
            .where(FarmCrop.farm_id == farm_id, FarmCrop.is_active.is_(True))
            .order_by(desc(FarmCrop.planting_date))
            .limit(1)
        )
    ).scalar_one_or_none()
    if active_fc is None:
        raise AppError(
            message="No active crop attached to this farm.",
            code="no_crop",
            status_code=404,
        )

    created = await generate_advisory(db, farm_id, active_fc.id, target_date)
    return AdvisoryOut.model_validate(created)


async def get_upcoming_advisories(
    db: AsyncSession,
    farm_id: UUID,
    days: int = 7,
    start_date: date | None = None,
) -> list[AdvisoryOut]:
    """Return upcoming advisories for the next N days."""
    today = start_date or datetime.now(tz=UTC).date()
    end_date = today + timedelta(days=days - 1)
    rows = (
        (
            await db.execute(
                select(Advisory)
                .where(
                    Advisory.farm_id == farm_id,
                    Advisory.advisory_date >= today,
                    Advisory.advisory_date <= end_date,
                    Advisory.engine_version == ENGINE_VERSION,
                )
                .order_by(Advisory.advisory_date.asc())
            )
        )
        .scalars()
        .all()
    )
    return [AdvisoryOut.model_validate(row) for row in rows]


async def get_advisory_history(
    db: AsyncSession,
    farm_id: UUID,
    from_date: date | None = None,
    to_date: date | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AdvisoryOut], int]:
    """Return paginated advisory history for a farm."""
    filters = [Advisory.farm_id == farm_id]
    if from_date is not None:
        filters.append(Advisory.advisory_date >= from_date)
    if to_date is not None:
        filters.append(Advisory.advisory_date <= to_date)

    total = int(
        (await db.execute(select(func.count()).select_from(Advisory).where(*filters))).scalar_one()
    )
    rows = (
        (
            await db.execute(
                select(Advisory)
                .where(*filters)
                .order_by(desc(Advisory.advisory_date))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return [AdvisoryOut.model_validate(r) for r in rows], total


async def explain_advisory(
    db: AsyncSession,
    advisory_id: UUID,
    user_id: UUID,
) -> AdvisoryExplainResponse:
    """Return full FAO-56 and override traceability for an owned advisory."""
    advisory = (
        await db.execute(select(Advisory).where(Advisory.id == advisory_id))
    ).scalar_one_or_none()
    if advisory is None:
        raise AppError(message="Advisory not found.", code="advisory_not_found", status_code=404)

    farm = (
        await db.execute(select(Farm).where(Farm.id == advisory.farm_id, Farm.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if farm is None or farm.user_id != user_id:
        raise AppError(
            message="You do not have permission to access this advisory.",
            code="forbidden",
            status_code=403,
        )

    stage_log: CropStageLog | None = None
    if advisory.farm_crop_id is not None:
        stage_log = (
            await db.execute(
                select(CropStageLog).where(
                    CropStageLog.farm_crop_id == advisory.farm_crop_id,
                    CropStageLog.computed_on == advisory.advisory_date,
                )
            )
        ).scalar_one_or_none()

    et0_breakdown: dict[str, float] = {}
    if advisory.weather_snapshot_ids:
        snap = (
            await db.execute(
                select(WeatherSnapshot).where(
                    WeatherSnapshot.id == advisory.weather_snapshot_ids[0]
                )
            )
        ).scalar_one_or_none()
        if snap is not None and snap.temp_max_c is not None and snap.temp_min_c is not None:
            coord_row = (
                await db.execute(
                    select(
                        func.ST_Y(func.ST_GeomFromWKB(func.ST_AsBinary(Farm.centroid))).label("lat")
                    ).where(Farm.id == farm.id)
                )
            ).one()
            bd = compute_et0_breakdown(
                t_max_c=float(snap.temp_max_c),
                t_min_c=float(snap.temp_min_c),
                rh_mean_pct=float(snap.humidity_pct or 50.0),
                wind_speed_ms=float(snap.wind_speed_ms or 2.0),
                solar_rad_mj=float(snap.solar_rad_mj or 15.0),
                latitude_deg=float(coord_row.lat),
                elevation_m=DEFAULT_ELEVATION_M,
                day_of_year=advisory.advisory_date.timetuple().tm_yday,
            )
            et0_breakdown = {
                "delta": round(bd.delta, 4),
                "gamma": round(bd.gamma, 5),
                "rn": round(bd.rn, 3),
                "rns": round(bd.rns, 3),
                "rnl": round(bd.rnl, 3),
                "ra": round(bd.ra, 3),
                "rso": round(bd.rso, 3),
                "u2": round(bd.u2, 2),
                "es": round(bd.es, 4),
                "ea": round(bd.ea, 4),
                "vpd": round(bd.vpd, 4),
            }

    return AdvisoryExplainResponse(
        advisory_id=advisory.id,
        farm_id=advisory.farm_id,
        advisory_date=advisory.advisory_date,
        engine_version=advisory.engine_version,
        et0_mm=float(advisory.et0_mm),
        et0_breakdown=et0_breakdown,
        kc=float(advisory.kc),
        crop_stage=stage_log.current_stage if stage_log else None,
        days_since_plant=stage_log.days_since_plant if stage_log else None,
        etc_mm=float(advisory.etc_mm),
        effective_rain_mm=float(advisory.effective_rain_mm),
        net_irrigation_mm=float(advisory.net_irrigation_mm),
        area_ha=float(advisory.area_ha),
        water_liters=advisory.water_liters,
        action=advisory.action,
        time_window=advisory.time_window,
        override_applied=advisory.override_applied,
        override_details=advisory.override_details,
        weather_snapshot_ids=list(advisory.weather_snapshot_ids),
        reason_ar=advisory.reason_ar,
        reason_en=advisory.reason_en,
    )


async def get_advisory_stats(
    db: AsyncSession,
    from_date: date | None = None,
    to_date: date | None = None,
) -> AdminAdvisoryStatsResponse:
    """Return aggregate advisory counts by action and average water_liters."""
    filters = []
    if from_date is not None:
        filters.append(Advisory.advisory_date >= from_date)
    if to_date is not None:
        filters.append(Advisory.advisory_date <= to_date)

    rows = (await db.execute(select(Advisory).where(*filters))).scalars().all()
    if not rows:
        return AdminAdvisoryStatsResponse(total=0, by_action={}, avg_water_liters=0.0)

    counts = Counter(row.action for row in rows)
    avg_liters = sum(row.water_liters for row in rows) / len(rows)
    return AdminAdvisoryStatsResponse(
        total=len(rows),
        by_action=dict(counts),
        avg_water_liters=round(avg_liters, 2),
    )
