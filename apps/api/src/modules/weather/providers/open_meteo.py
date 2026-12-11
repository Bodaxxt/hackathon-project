import hashlib
import json
from datetime import date, timedelta
from typing import Any, Literal

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from core.logging import get_logger
from modules.weather.providers.base import (
    ProviderError,
    RateLimitError,
    WeatherDay,
    WeatherProvider,
)

logger = get_logger(__name__)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
USER_AGENT = "SWDIAS/1.0 (+https://swdias.example)"

DAILY_PARAMS = ",".join(
    [
        "temperature_2m_max",
        "temperature_2m_min",
        "temperature_2m_mean",
        "relative_humidity_2m_mean",
        "wind_speed_10m_max",
        "shortwave_radiation_sum",
        "precipitation_probability_max",
        "precipitation_sum",
    ]
)

ARCHIVE_DAILY_PARAMS = ",".join(
    [
        "temperature_2m_max",
        "temperature_2m_min",
        "temperature_2m_mean",
        "relative_humidity_2m_mean",
        "wind_speed_10m_max",
        "shortwave_radiation_sum",
        "precipitation_sum",
    ]
)


def _should_retry(exc: BaseException) -> bool:
    """Retry transient provider errors, but never retry HTTP 429 rate limits."""
    return isinstance(exc, ProviderError) and not isinstance(exc, RateLimitError)


def _safe_float(values: list[Any] | None, idx: int) -> float | None:
    if values is None or idx >= len(values) or values[idx] is None:
        return None
    return float(values[idx])


def _safe_int(values: list[Any] | None, idx: int) -> int | None:
    if values is None or idx >= len(values) or values[idx] is None:
        return None
    return int(round(float(values[idx])))


class OpenMeteoProvider(WeatherProvider):
    """Open-Meteo weather provider (primary, free tier, no API key required)."""

    name = "open-meteo"

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def _get_json(self, url: str, params: dict[str, str | int | float]) -> dict[str, Any]:
        """Execute GET request with timeout=10s, retries=2, and 429 Retry-After handling."""

        @retry(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=8),
            retry=retry_if_exception(_should_retry),
            reraise=True,
        )
        async def _call() -> dict[str, Any]:
            if self._client is not None:
                resp = await self._client.get(
                    url,
                    params=params,
                    headers={"User-Agent": USER_AGENT},
                    timeout=10.0,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=10.0,
                    headers={"User-Agent": USER_AGENT},
                ) as client:
                    resp = await client.get(url, params=params)

            if resp.status_code == 429:
                retry_raw = resp.headers.get("Retry-After", "60")
                retry_after = int(retry_raw) if retry_raw.isdigit() else 60
                raise RateLimitError(provider=self.name, retry_after=retry_after)

            if resp.status_code >= 400:
                raise ProviderError(
                    message=f"Open-Meteo HTTP {resp.status_code}",
                    provider=self.name,
                    http_status=resp.status_code,
                )

            payload: dict[str, Any] = resp.json()
            encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
            payload_hash = hashlib.sha256(encoded).hexdigest()[:12]
            logger.info(
                "weather_provider_response provider=%s status=%d bytes=%d sha256=%s",
                self.name,
                resp.status_code,
                len(encoded),
                payload_hash,
            )
            return payload

        try:
            return await _call()
        except httpx.HTTPError as exc:
            raise ProviderError(
                message=f"Open-Meteo transport error: {exc}",
                provider=self.name,
            ) from exc

    async def fetch_forecast(self, lat: float, lon: float, days: int = 7) -> list[WeatherDay]:
        """Fetch daily forecast from Open-Meteo."""
        raw = await self._get_json(
            FORECAST_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "daily": DAILY_PARAMS,
                "timezone": "auto",
                "forecast_days": days,
            },
        )
        return self.normalize(raw, data_type="forecast")

    async def fetch_observed(self, lat: float, lon: float, days_back: int = 1) -> list[WeatherDay]:
        """Fetch recent observed daily weather from Open-Meteo archive API."""
        end_dt = date.today() - timedelta(days=1)
        start_dt = end_dt - timedelta(days=max(days_back - 1, 0))
        raw = await self._get_json(
            ARCHIVE_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "start_date": start_dt.isoformat(),
                "end_date": end_dt.isoformat(),
                "daily": ARCHIVE_DAILY_PARAMS,
                "timezone": "auto",
            },
        )
        return self.normalize(raw, data_type="observed")

    def normalize(
        self,
        raw: dict[str, Any],
        data_type: Literal["observed", "forecast"] = "forecast",
    ) -> list[WeatherDay]:
        """Normalize Open-Meteo daily arrays into WeatherDay objects."""
        daily: dict[str, Any] = raw.get("daily", {})
        dates: list[str] = daily.get("time", [])

        t_max = daily.get("temperature_2m_max")
        t_min = daily.get("temperature_2m_min")
        t_avg = daily.get("temperature_2m_mean")
        hum = daily.get("relative_humidity_2m_mean")
        wind_kmh = daily.get("wind_speed_10m_max")
        solar = daily.get("shortwave_radiation_sum")
        prob = daily.get("precipitation_probability_max")
        precip = daily.get("precipitation_sum")

        results: list[WeatherDay] = []
        for idx, day_str in enumerate(dates):
            wind_val = _safe_float(wind_kmh, idx)
            wind_ms = round(wind_val / 3.6, 2) if wind_val is not None else None
            results.append(
                WeatherDay(
                    forecast_date=date.fromisoformat(day_str),
                    data_type=data_type,
                    temp_max_c=_safe_float(t_max, idx),
                    temp_min_c=_safe_float(t_min, idx),
                    temp_avg_c=_safe_float(t_avg, idx),
                    humidity_pct=_safe_float(hum, idx),
                    wind_speed_ms=wind_ms,
                    solar_rad_mj=_safe_float(solar, idx),
                    precip_prob_pct=_safe_int(prob, idx),
                    precip_mm=_safe_float(precip, idx),
                    raw=raw,
                )
            )
        return results
