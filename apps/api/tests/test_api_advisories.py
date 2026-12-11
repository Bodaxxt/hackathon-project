from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from modules.farms.models import Crop, Farm, FarmCrop
from modules.weather.models import WeatherSnapshot


async def _login_user(
    client: AsyncClient,
    db_store: dict[str, list[Any]],
    phone: str,
    role: str = "farmer",
) -> tuple[str, Any]:
    req = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": phone, "purpose": "login"},
    )
    ver = await client.post(
        "/api/v1/auth/verify-otp",
        json={"phone": phone, "code": req.json()["dev_otp"], "purpose": "login"},
    )
    user = db_store["users"][-1]
    if role == "admin":
        user.role = "admin"
    return str(ver.json()["access_token"]), user


def _attach_farm_crop_and_weather(
    db_store: dict[str, list[Any]],
    user_id: Any,
    target_date: date,
) -> Farm:
    farm = Farm(
        id=uuid4(),
        user_id=user_id,
        name="مزرعة الدقهلية",
        geom=(
            "SRID=4326;POLYGON((31.23 30.04, 31.232 30.04, 31.232 30.042, "
            "31.23 30.042, 31.23 30.04))"
        ),
        centroid="SRID=4326;POINT(31.231 30.041)",
        area_ha=Decimal("0.5000"),
        created_at=datetime.now(tz=UTC),
        updated_at=datetime.now(tz=UTC),
    )
    db_store["farms"].append(farm)

    crop: Crop = db_store["crops"][0]
    crop.max_height_m = Decimal("1.00")
    fc = FarmCrop(
        id=uuid4(),
        farm_id=farm.id,
        crop_id=crop.id,
        planting_date=target_date - timedelta(days=80),
        is_active=True,
    )
    fc.crop = crop
    db_store["farm_crops"].append(fc)

    db_store["weather_snapshots"].append(
        WeatherSnapshot(
            id=uuid4(),
            farm_id=farm.id,
            provider="open-meteo",
            fetched_at=datetime.now(tz=UTC),
            forecast_date=target_date,
            data_type="forecast",
            temp_max_c=Decimal("22.0"),
            temp_min_c=Decimal("12.0"),
            temp_avg_c=Decimal("17.0"),
            humidity_pct=Decimal("60.0"),
            wind_speed_ms=Decimal("2.5"),
            solar_rad_mj=Decimal("12.5"),
            precip_prob_pct=5,
            precip_mm=Decimal("0.0"),
            raw_payload={"ok": True},
            is_valid=True,
        )
    )
    return farm


@pytest.mark.asyncio
async def test_advisory_today_on_demand_explain_and_ownership(
    client: AsyncClient,
    db_store: dict[str, list[Any]],
) -> None:
    """/advisory/today generates on-demand, /explain returns breakdown, non-owner gets 403."""
    today = datetime.now(tz=UTC).date()
    token_a, user_a = await _login_user(client, db_store, "+201012121212")
    token_b, _ = await _login_user(client, db_store, "+201023232323")
    farm = _attach_farm_crop_and_weather(db_store, user_a.id, today)

    # Non-owner forbidden
    forbidden = await client.get(
        f"/api/v1/farms/{farm.id}/advisory/today",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert forbidden.status_code == 403

    # On-demand generation
    today_res = await client.get(
        f"/api/v1/farms/{farm.id}/advisory/today",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert today_res.status_code == 200
    adv_id = today_res.json()["id"]
    assert today_res.json()["water_liters"] > 0

    # /explain breakdown
    explain_res = await client.get(
        f"/api/v1/advisories/{adv_id}/explain",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert explain_res.status_code == 200
    explain = explain_res.json()
    assert explain["crop_stage"] == "mid"
    assert "delta" in explain["et0_breakdown"]
    assert "rn" in explain["et0_breakdown"]

    # Non-owner forbidden on /explain
    explain_forbidden = await client.get(
        f"/api/v1/advisories/{adv_id}/explain",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert explain_forbidden.status_code == 403

    # Upcoming & history
    up_res = await client.get(
        f"/api/v1/farms/{farm.id}/advisory/upcoming?days=7",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert up_res.status_code == 200
    assert len(up_res.json()) == 1

    hist_res = await client.get(
        f"/api/v1/farms/{farm.id}/advisory/history",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert hist_res.status_code == 200
    assert hist_res.json()["total"] == 1


@pytest.mark.asyncio
async def test_admin_advisories_generate_and_stats(
    client: AsyncClient,
    db_store: dict[str, list[Any]],
) -> None:
    """Admin can trigger advisory generation and read aggregate stats; farmer gets 403."""
    today = datetime.now(tz=UTC).date()
    token_farmer, user_farmer = await _login_user(client, db_store, "+201034343434")
    token_admin, _ = await _login_user(client, db_store, "+201045454545", role="admin")
    _attach_farm_crop_and_weather(db_store, user_farmer.id, today)

    assert (
        await client.post(
            "/api/v1/admin/advisories/generate",
            headers={"Authorization": f"Bearer {token_farmer}"},
        )
    ).status_code == 403

    gen_res = await client.post(
        f"/api/v1/admin/advisories/generate?date={today.isoformat()}",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert gen_res.status_code == 200
    assert gen_res.json()["success"] == 1

    stats_res = await client.get(
        "/api/v1/admin/advisories/stats",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert stats_res.status_code == 200
    assert stats_res.json()["total"] == 1
