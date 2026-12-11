from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from modules.farms.models import Farm
from modules.weather.models import WeatherSnapshot
from worker.tasks.weather import ingest_all_farms_task, ingest_single_farm_task


async def _login_and_get_token(
    client: AsyncClient,
    db_store: dict[str, list[Any]],
    phone: str,
    role: str = "farmer",
) -> str:
    req = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": phone, "purpose": "login"},
    )
    ver = await client.post(
        "/api/v1/auth/verify-otp",
        json={"phone": phone, "code": req.json()["dev_otp"], "purpose": "login"},
    )
    if role == "admin":
        db_store["users"][-1].role = "admin"
    return str(ver.json()["access_token"])


@pytest.mark.asyncio
async def test_admin_endpoints_reject_farmer_with_403(
    client: AsyncClient,
    db_store: dict[str, list[Any]],
) -> None:
    """Farmer role gets 403 on all /admin/weather and /health/weather endpoints."""
    token = await _login_and_get_token(client, db_store, "+201011223344", role="farmer")
    headers = {"Authorization": f"Bearer {token}"}

    assert (await client.post("/api/v1/admin/weather/ingest", headers=headers)).status_code == 403
    assert (
        await client.post(f"/api/v1/admin/weather/ingest/{uuid4()}", headers=headers)
    ).status_code == 403
    assert (await client.get("/api/v1/admin/weather/health", headers=headers)).status_code == 403
    assert (await client.get("/api/v1/health/weather", headers=headers)).status_code == 403


@pytest.mark.asyncio
async def test_admin_manual_ingest_and_health(
    client: AsyncClient,
    db_store: dict[str, list[Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Admin can enqueue full/single ingest and query weather health."""
    token = await _login_and_get_token(client, db_store, "+201022334455", role="admin")
    headers = {"Authorization": f"Bearer {token}"}

    monkeypatch.setattr(
        ingest_all_farms_task,
        "delay",
        lambda: SimpleNamespace(id="celery-task-all-1"),
    )
    monkeypatch.setattr(
        ingest_single_farm_task,
        "delay",
        lambda _fid: SimpleNamespace(id="celery-task-one-1"),
    )

    res_all = await client.post("/api/v1/admin/weather/ingest", headers=headers)
    assert res_all.status_code == 200
    assert res_all.json()["task_id"] == "celery-task-all-1"

    farm_id = uuid4()
    res_one = await client.post(f"/api/v1/admin/weather/ingest/{farm_id}", headers=headers)
    assert res_one.status_code == 200
    assert res_one.json()["task_id"] == "celery-task-one-1"

    health_res = await client.get("/api/v1/health/weather", headers=headers)
    assert health_res.status_code == 200
    assert "providers" in health_res.json()


@pytest.mark.asyncio
async def test_farmer_weather_ownership_and_cache(
    client: AsyncClient,
    db_store: dict[str, list[Any]],
) -> None:
    """Farmer gets 200 on own farm (and caches in Redis) and 403 on another user's farm."""
    token_a = await _login_and_get_token(client, db_store, "+201033445566", role="farmer")
    user_a = db_store["users"][-1]
    token_b = await _login_and_get_token(client, db_store, "+201044556677", role="farmer")

    farm = Farm(
        id=uuid4(),
        user_id=user_a.id,
        name="مزرعة أ",
        geom="SRID=4326;POLYGON((31.23 30.04, 31.24 30.04, 31.24 30.05, 31.23 30.05, 31.23 30.04))",
        centroid="SRID=4326;POINT(31.235 30.045)",
        area_ha=Decimal("10.0"),
        created_at=datetime.now(tz=UTC),
        updated_at=datetime.now(tz=UTC),
    )
    db_store["farms"].append(farm)
    db_store["weather_snapshots"].append(
        WeatherSnapshot(
            id=uuid4(),
            farm_id=farm.id,
            provider="open-meteo",
            fetched_at=datetime.now(tz=UTC),
            forecast_date=date.today(),
            data_type="forecast",
            temp_max_c=Decimal("22.0"),
            temp_min_c=Decimal("11.0"),
            temp_avg_c=Decimal("16.5"),
            humidity_pct=Decimal("60.0"),
            wind_speed_ms=Decimal("3.0"),
            solar_rad_mj=Decimal("12.0"),
            precip_prob_pct=10,
            precip_mm=Decimal("0.0"),
            raw_payload={"cached_test": True},
            is_valid=True,
        )
    )

    forbidden = await client.get(
        f"/api/v1/farms/{farm.id}/weather",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert forbidden.status_code == 403

    first = await client.get(
        f"/api/v1/farms/{farm.id}/weather",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert first.status_code == 200
    assert first.json()["cached"] is False
    assert len(first.json()["days"]) == 1

    second = await client.get(
        f"/api/v1/farms/{farm.id}/weather",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert second.status_code == 200
    assert second.json()["cached"] is True
