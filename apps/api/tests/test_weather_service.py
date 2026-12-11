from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import uuid4

import pytest
from freezegun import freeze_time

from modules.farms.models import Crop, Farm, FarmCrop
from modules.weather.grid import grid_key
from modules.weather.providers.base import ProviderError, WeatherDay, WeatherProvider
from modules.weather.service import (
    ingest_all_active_farms,
    ingest_farm,
    validate_weather_day,
)
from tests.conftest import InMemorySession


class _StubProvider(WeatherProvider):
    def __init__(
        self,
        name: str,
        days: list[WeatherDay] | None = None,
        fail: bool = False,
    ) -> None:
        self.name = name
        self._days = days or []
        self._fail = fail
        self.calls = 0

    async def fetch_forecast(self, lat: float, lon: float, days: int = 7) -> list[WeatherDay]:
        self.calls += 1
        if self._fail:
            raise ProviderError("upstream failure", provider=self.name, http_status=503)
        return self._days[:days]

    async def fetch_observed(self, lat: float, lon: float, days_back: int = 1) -> list[WeatherDay]:
        return []

    def normalize(
        self,
        raw: dict[str, Any],
        data_type: Literal["observed", "forecast"] = "forecast",
    ) -> list[WeatherDay]:
        return self._days


def _make_day(offset_days: int = 0, **overrides: Any) -> WeatherDay:
    base: dict[str, Any] = {
        "forecast_date": date(2026, 12, 12) + timedelta(days=offset_days),
        "data_type": "forecast",
        "temp_max_c": 22.0,
        "temp_min_c": 11.0,
        "temp_avg_c": 16.5,
        "humidity_pct": 60.0,
        "wind_speed_ms": 3.0,
        "solar_rad_mj": 12.0,
        "precip_prob_pct": 10,
        "precip_mm": 0.0,
        "raw": {"ok": True},
    }
    base.update(overrides)
    return WeatherDay(**base)


def test_validate_weather_day_rules() -> None:
    """Every invalid weather sanity rule is flagged with is_valid=False."""
    today = date(2026, 12, 12)
    assert validate_weather_day(_make_day(), today=today)[0] is True
    assert validate_weather_day(_make_day(temp_max_c=65.0), today=today)[0] is False
    assert validate_weather_day(_make_day(temp_max_c=-25.0), today=today)[0] is False
    assert (
        validate_weather_day(_make_day(temp_max_c=10.0, temp_min_c=15.0), today=today)[0] is False
    )
    assert validate_weather_day(_make_day(humidity_pct=110.0), today=today)[0] is False
    assert validate_weather_day(_make_day(wind_speed_ms=55.0), today=today)[0] is False
    assert validate_weather_day(_make_day(solar_rad_mj=45.0), today=today)[0] is False
    assert validate_weather_day(_make_day(precip_prob_pct=105), today=today)[0] is False
    assert validate_weather_day(_make_day(precip_mm=250.0), today=today)[0] is False
    assert validate_weather_day(_make_day(offset_days=-10), today=today)[0] is False
    assert validate_weather_day(_make_day(offset_days=20), today=today)[0] is False


def _add_farm(db_store: dict[str, list[Any]], lat: float = 30.044, lon: float = 31.235) -> Farm:
    farm = Farm(
        id=uuid4(),
        user_id=uuid4(),
        name="Test Farm",
        geom=(
            f"SRID=4326;POLYGON(({lon} {lat}, {lon+0.002} {lat}, "
            f"{lon+0.002} {lat+0.002}, {lon} {lat+0.002}, {lon} {lat}))"
        ),
        centroid=f"SRID=4326;POINT({lon} {lat})",
        area_ha=Decimal("4.0"),
        created_at=datetime.now(tz=UTC),
        updated_at=datetime.now(tz=UTC),
    )
    db_store["farms"].append(farm)
    crop: Crop = db_store["crops"][0]
    db_store["farm_crops"].append(
        FarmCrop(
            id=uuid4(),
            farm_id=farm.id,
            crop_id=crop.id,
            planting_date=date(2026, 10, 1),
            is_active=True,
        )
    )
    return farm


@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_3_failures_and_half_opens_after_30m(
    db_store: dict[str, list[Any]],
) -> None:
    """3 consecutive failures open circuit; fallback runs; after 30m half-open retries."""
    farm = _add_farm(db_store)
    session = InMemorySession(db_store)

    failing_primary = _StubProvider("open-meteo", fail=True)
    healthy_fallback = _StubProvider("openweathermap", days=[_make_day()])

    with freeze_time("2026-12-12 10:00:00+00:00"):
        for _ in range(3):
            res = await ingest_farm(
                session,  # type: ignore[arg-type]
                farm.id,
                providers=[failing_primary, healthy_fallback],
            )
            assert res.success is True
            assert res.provider == "openweathermap"

        assert failing_primary.calls == 3

        # 4th call within 30 minutes skips failing_primary completely
        res4 = await ingest_farm(
            session,  # type: ignore[arg-type]
            farm.id,
            providers=[failing_primary, healthy_fallback],
        )
        assert res4.provider == "openweathermap"
        assert failing_primary.calls == 3

    # 31 minutes later: half-open allows 1 test call on primary
    with freeze_time("2026-12-12 10:31:00+00:00"):
        recovered_primary = _StubProvider("open-meteo", days=[_make_day()])
        res5 = await ingest_farm(
            session,  # type: ignore[arg-type]
            farm.id,
            providers=[recovered_primary, healthy_fallback],
        )
        assert res5.provider == "open-meteo"
        assert recovered_primary.calls == 1


@pytest.mark.asyncio
async def test_grid_deduplication_10_farms_same_grid_makes_1_api_call(
    db_store: dict[str, list[Any]],
) -> None:
    """10 farms in the same 0.05-degree grid cell trigger only 1 upstream API call."""
    for idx in range(10):
        _add_farm(db_store, lat=30.041 + idx * 0.0005, lon=31.231 + idx * 0.0005)

    session = InMemorySession(db_store)
    primary = _StubProvider("open-meteo", days=[_make_day(0), _make_day(1)])

    with freeze_time("2026-12-12 10:00:00+00:00"):
        batch = await ingest_all_active_farms(
            session,  # type: ignore[arg-type]
            providers=[primary],
        )

    assert batch.total_farms == 10
    assert batch.unique_grids == 1
    assert batch.success == 10
    assert primary.calls == 1
    assert len(db_store["weather_snapshots"]) == 20


@pytest.mark.asyncio
async def test_upsert_idempotency_no_duplicates(
    db_store: dict[str, list[Any]],
) -> None:
    """Running ingest_farm twice for the same farm updates rows without duplicating."""
    farm = _add_farm(db_store)
    session = InMemorySession(db_store)
    primary = _StubProvider("open-meteo", days=[_make_day(0), _make_day(1)])

    with freeze_time("2026-12-12 10:00:00+00:00"):
        await ingest_farm(session, farm.id, providers=[primary])  # type: ignore[arg-type]
        await ingest_farm(session, farm.id, providers=[primary])  # type: ignore[arg-type]

    assert len(db_store["weather_snapshots"]) == 2


def test_grid_key_resolution() -> None:
    """Nearby Cairo points share the same 0.05-degree grid key."""
    assert grid_key(30.0444, 31.2357) == grid_key(30.0460, 31.2370)
    assert grid_key(30.0444, 31.2357) != grid_key(27.1809, 31.1837)
