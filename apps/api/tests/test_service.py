from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest

from modules.decision.service import (
    ENGINE_VERSION,
    NoWeatherDataError,
    generate_advisory,
    generate_all_advisories,
)
from modules.farms.models import Crop, Farm, FarmCrop
from modules.weather.models import WeatherSnapshot
from tests.conftest import InMemorySession


def _setup_farm_and_crop(
    db_store: dict[str, list[Any]],
    *,
    area_ha: Decimal = Decimal("0.5000"),
    planting_date: date = date(2026, 9, 20),
) -> tuple[Farm, FarmCrop]:
    farm = Farm(
        id=uuid4(),
        user_id=uuid4(),
        name="مزرعة القاهرة التجريبية",
        geom=(
            "SRID=4326;POLYGON((31.23 30.04, 31.232 30.04, 31.232 30.042, "
            "31.23 30.042, 31.23 30.04))"
        ),
        centroid="SRID=4326;POINT(31.231 30.041)",
        area_ha=area_ha,
        created_at=datetime.now(tz=UTC),
        updated_at=datetime.now(tz=UTC),
    )
    db_store["farms"].append(farm)

    crop: Crop = db_store["crops"][0]  # Tomato
    crop.max_height_m = Decimal("1.00")
    fc = FarmCrop(
        id=uuid4(),
        farm_id=farm.id,
        crop_id=crop.id,
        planting_date=planting_date,
        is_active=True,
    )
    fc.crop = crop
    db_store["farm_crops"].append(fc)
    return farm, fc


def _add_weather(
    db_store: dict[str, list[Any]],
    farm_id: Any,
    target_date: date,
    *,
    temp_max: float = 21.0,
    temp_min: float = 11.0,
    humidity: float = 65.0,
    wind: float = 2.5,
    solar: float = 12.0,
    precip_prob: int = 5,
    precip_mm: float = 0.0,
) -> WeatherSnapshot:
    snap = WeatherSnapshot(
        id=uuid4(),
        farm_id=farm_id,
        provider="open-meteo",
        fetched_at=datetime.now(tz=UTC),
        forecast_date=target_date,
        data_type="forecast",
        temp_max_c=Decimal(str(temp_max)),
        temp_min_c=Decimal(str(temp_min)),
        temp_avg_c=Decimal(str((temp_max + temp_min) / 2)),
        humidity_pct=Decimal(str(humidity)),
        wind_speed_ms=Decimal(str(wind)),
        solar_rad_mj=Decimal(str(solar)),
        precip_prob_pct=precip_prob,
        precip_mm=Decimal(str(precip_mm)),
        raw_payload={"test": True},
        is_valid=True,
    )
    db_store["weather_snapshots"].append(snap)
    return snap


@pytest.mark.asyncio
async def test_full_pipeline_cairo_december_tomato_05ha(
    db_store: dict[str, list[Any]],
) -> None:
    """0.5 ha tomato mid-stage in Cairo December produces expected daily liters."""
    target_date = date(2026, 12, 12)
    farm, fc = _setup_farm_and_crop(
        db_store,
        area_ha=Decimal("0.5000"),
        planting_date=target_date - timedelta(days=80),  # mid-stage tomato
    )
    snap = _add_weather(
        db_store,
        farm.id,
        target_date,
        temp_max=21.0,
        temp_min=11.0,
        humidity=60.0,
        wind=2.5,
        solar=12.0,
        precip_prob=0,
        precip_mm=0.0,
    )
    session = InMemorySession(db_store)
    adv = await generate_advisory(session, farm.id, fc.id, target_date)  # type: ignore[arg-type]

    assert adv.engine_version == ENGINE_VERSION
    assert snap.id in adv.weather_snapshot_ids
    assert adv.action == "irrigate"
    # Verify unit math: 1 mm * 1 ha = 10,000 L -> water_liters = round(net_mm * 0.5 * 10000)
    expected_liters = int(round(float(adv.net_irrigation_mm) * 0.5 * 10_000))
    assert abs(adv.water_liters - expected_liters) <= 5
    assert 1000 <= adv.water_liters <= 20000


@pytest.mark.asyncio
async def test_missing_weather_raises_no_weather_data_error(
    db_store: dict[str, list[Any]],
) -> None:
    """generate_advisory raises NoWeatherDataError when snapshot is absent."""
    farm, fc = _setup_farm_and_crop(db_store)
    session = InMemorySession(db_store)
    with pytest.raises(NoWeatherDataError):
        await generate_advisory(
            session,  # type: ignore[arg-type]
            farm.id,
            fc.id,
            date(2026, 12, 12),
        )


@pytest.mark.asyncio
async def test_override_postpone_sets_liters_to_zero_and_idempotency(
    db_store: dict[str, list[Any]],
) -> None:
    """Heavy rain override postpones irrigation (liters=0) and rerun is idempotent."""
    target_date = date(2026, 12, 12)
    farm, fc = _setup_farm_and_crop(db_store, planting_date=target_date - timedelta(days=80))
    _add_weather(db_store, farm.id, target_date, precip_prob=70, precip_mm=5.0)
    session = InMemorySession(db_store)

    adv1 = await generate_advisory(session, farm.id, fc.id, target_date)  # type: ignore[arg-type]
    adv2 = await generate_advisory(session, farm.id, fc.id, target_date)  # type: ignore[arg-type]

    assert adv1.action == "postpone"
    assert adv1.water_liters == 0
    assert adv1.override_applied == "rain_heavy_48h"
    assert adv1.id == adv2.id
    assert len(db_store["advisories"]) == 1


@pytest.mark.asyncio
async def test_generate_all_advisories_batch_handles_success_and_missing_weather(
    db_store: dict[str, list[Any]],
) -> None:
    """Batch generation processes active farms and records failure reasons cleanly."""
    target_date = date(2026, 12, 12)
    farm1, _ = _setup_farm_and_crop(db_store, planting_date=target_date - timedelta(days=80))
    _setup_farm_and_crop(db_store, planting_date=target_date - timedelta(days=80))
    _add_weather(db_store, farm1.id, target_date)

    session = InMemorySession(db_store)
    batch = await generate_all_advisories(session, target_date)  # type: ignore[arg-type]
    assert batch.total == 2
    assert batch.success == 1
    assert batch.failed == 1
    assert batch.failure_reasons.get("no_weather_data") == 1
