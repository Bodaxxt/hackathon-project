import json
from datetime import date
from pathlib import Path

import httpx
import pytest
import respx

from modules.weather.providers.base import ProviderError
from modules.weather.providers.open_weather_map import (
    OWM_FORECAST_URL,
    OWM_WEATHER_URL,
    OpenWeatherMapProvider,
    estimate_solar_radiation_mj,
)

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "owm_assiut_5d.json"


@pytest.mark.asyncio
async def test_owm_aggregates_three_hour_blocks() -> None:
    """OpenWeatherMapProvider aggregates 3-hour blocks into daily min/max/avg."""
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    with respx.mock(assert_all_called=True) as mock:
        mock.get(OWM_FORECAST_URL).mock(return_value=httpx.Response(200, json=fixture))
        async with httpx.AsyncClient() as client:
            provider = OpenWeatherMapProvider(api_key="test-key", client=client)
            days = await provider.fetch_forecast(27.1809, 31.1837)

    assert len(days) == 2
    day1 = days[0]
    assert day1.temp_min_c == 18.0
    assert day1.temp_max_c == 25.0
    assert day1.temp_avg_c == 22.0
    assert day1.humidity_pct == 46.0
    assert day1.wind_speed_ms == 3.5
    assert day1.precip_prob_pct == 10
    assert day1.solar_rad_mj is not None and day1.solar_rad_mj > 0

    day2 = days[1]
    assert day2.precip_mm == 0.6


@pytest.mark.asyncio
async def test_owm_observed_current_weather() -> None:
    """OpenWeatherMapProvider.fetch_observed parses single /weather payload."""
    payload = {
        "dt": 1797076800,
        "coord": {"lat": 27.18, "lon": 31.18},
        "main": {"temp": 21.0, "temp_min": 18.0, "temp_max": 23.0, "humidity": 48},
        "wind": {"speed": 2.2},
        "clouds": {"all": 0},
    }
    with respx.mock(assert_all_called=True) as mock:
        mock.get(OWM_WEATHER_URL).mock(return_value=httpx.Response(200, json=payload))
        async with httpx.AsyncClient() as client:
            provider = OpenWeatherMapProvider(api_key="test-key", client=client)
            days = await provider.fetch_observed(27.18, 31.18)

    assert len(days) == 1
    assert days[0].data_type == "observed"
    assert days[0].temp_avg_c == 21.0


def test_owm_solar_radiation_cloud_cover_estimation() -> None:
    """Clear skies produce higher estimated solar radiation than overcast skies."""
    clear = estimate_solar_radiation_mj(0.0, date(2026, 6, 21), lat_deg=30.0)
    overcast = estimate_solar_radiation_mj(100.0, date(2026, 6, 21), lat_deg=30.0)
    assert clear > overcast > 0.0


@pytest.mark.asyncio
async def test_owm_missing_api_key_raises() -> None:
    """OpenWeatherMapProvider raises ProviderError when OWM_API_KEY is empty."""
    provider = OpenWeatherMapProvider(api_key="")
    with pytest.raises(ProviderError):
        await provider.fetch_forecast(30.0, 31.0)
