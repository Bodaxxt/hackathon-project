import json
from datetime import date
from pathlib import Path

import httpx
import pytest
import respx

from modules.weather.providers.base import ProviderError, RateLimitError
from modules.weather.providers.open_meteo import ARCHIVE_URL, FORECAST_URL, OpenMeteoProvider

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "open_meteo_cairo_7d.json"


@pytest.mark.asyncio
async def test_open_meteo_forecast_normalization() -> None:
    """OpenMeteoProvider normalizes 7 days and converts wind km/h to m/s."""
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    with respx.mock(assert_all_called=True) as mock:
        mock.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=fixture))
        async with httpx.AsyncClient() as client:
            provider = OpenMeteoProvider(client=client)
            days = await provider.fetch_forecast(29.9792, 31.1342, days=7)

    assert len(days) == 7
    assert days[0].forecast_date == date(2026, 12, 12)
    assert days[0].data_type == "forecast"
    assert days[0].temp_max_c == 22.4
    assert days[0].wind_speed_ms == 4.0  # 14.4 km/h / 3.6
    assert days[0].solar_rad_mj == 12.4
    assert days[2].precip_prob_pct == 45
    assert days[2].precip_mm == 1.8


@pytest.mark.asyncio
async def test_open_meteo_observed_archive() -> None:
    """OpenMeteoProvider.fetch_observed hits archive API and tags data_type='observed'."""
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    single = {
        "daily": {
            k: v[:1] for k, v in fixture["daily"].items() if k != "precipitation_probability_max"
        }
    }

    with respx.mock(assert_all_called=True) as mock:
        mock.get(ARCHIVE_URL).mock(return_value=httpx.Response(200, json=single))
        async with httpx.AsyncClient() as client:
            provider = OpenMeteoProvider(client=client)
            days = await provider.fetch_observed(29.9792, 31.1342, days_back=1)

    assert len(days) == 1
    assert days[0].data_type == "observed"
    assert days[0].precip_prob_pct is None


@pytest.mark.asyncio
async def test_open_meteo_500_raises_provider_error() -> None:
    """HTTP 500 from Open-Meteo retries and raises ProviderError."""
    with respx.mock(assert_all_called=True) as mock:
        mock.get(FORECAST_URL).mock(return_value=httpx.Response(500))
        async with httpx.AsyncClient() as client:
            provider = OpenMeteoProvider(client=client)
            with pytest.raises(ProviderError) as exc_info:
                await provider.fetch_forecast(29.9792, 31.1342)

    assert exc_info.value.http_status == 500
    assert exc_info.value.provider == "open-meteo"


@pytest.mark.asyncio
async def test_open_meteo_429_raises_rate_limit_error() -> None:
    """HTTP 429 raises RateLimitError immediately with Retry-After seconds."""
    with respx.mock(assert_all_called=True) as mock:
        mock.get(FORECAST_URL).mock(
            return_value=httpx.Response(429, headers={"Retry-After": "120"})
        )
        async with httpx.AsyncClient() as client:
            provider = OpenMeteoProvider(client=client)
            with pytest.raises(RateLimitError) as exc_info:
                await provider.fetch_forecast(29.9792, 31.1342)

    assert exc_info.value.retry_after == 120
    assert exc_info.value.http_status == 429
