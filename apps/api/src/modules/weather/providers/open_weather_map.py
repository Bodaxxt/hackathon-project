import hashlib
import json
import math
from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Any, Literal

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from core.config import get_settings
from core.logging import get_logger
from modules.weather.providers.base import (
    ProviderError,
    RateLimitError,
    WeatherDay,
    WeatherProvider,
)

logger = get_logger(__name__)

OWM_FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"
OWM_WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
USER_AGENT = "SWDIAS/1.0 (+https://swdias.example)"


def _should_retry(exc: BaseException) -> bool:
    return isinstance(exc, ProviderError) and not isinstance(exc, RateLimitError)


def estimate_solar_radiation_mj(
    cloud_pct: float,
    target_date: date,
    lat_deg: float = 30.0,
) -> float:
    """Estimate daily solar radiation (MJ/m^2/day) from cloud cover percentage.

    Uses FAO-56 extraterrestrial radiation R_a for the given latitude and day of year,
    attenuated by an Angstrom-Prescott linear cloud-cover approximation:
        R_s = R_a * (0.75 - 0.50 * (cloud_pct / 100.0))
    where 0.75 represents clear-sky transmissivity (a_s + b_s) and 0.25 represents
    overcast transmissivity (a_s).
    """
    doy = target_date.timetuple().tm_yday
    lat_rad = math.radians(lat_deg)
    dr = 1.0 + 0.033 * math.cos((2.0 * math.pi / 365.0) * doy)
    delta = 0.409 * math.sin((2.0 * math.pi / 365.0) * doy - 1.39)
    tan_prod = max(-1.0, min(1.0, -math.tan(lat_rad) * math.tan(delta)))
    omega_s = math.acos(tan_prod)
    g_sc = 0.0820
    ra = (
        (24.0 * 60.0 / math.pi)
        * g_sc
        * dr
        * (
            omega_s * math.sin(lat_rad) * math.sin(delta)
            + math.cos(lat_rad) * math.cos(delta) * math.sin(omega_s)
        )
    )
    clamped_cloud = max(0.0, min(100.0, cloud_pct))
    transmissivity = 0.75 - 0.50 * (clamped_cloud / 100.0)
    return round(max(0.0, ra * transmissivity), 2)


class OpenWeatherMapProvider(WeatherProvider):
    """OpenWeatherMap fallback provider (5-day/3-hour forecast + current weather)."""

    name = "openweathermap"

    def __init__(
        self,
        api_key: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else get_settings().owm_api_key
        self._client = client

    async def _get_json(self, url: str, params: dict[str, str | int | float]) -> dict[str, Any]:
        """Execute authenticated OWM GET request without ever logging the API key."""
        if not self._api_key:
            raise ProviderError(
                message="OWM_API_KEY is not configured.",
                provider=self.name,
            )

        query = {**params, "appid": self._api_key, "units": "metric"}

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
                    params=query,
                    headers={"User-Agent": USER_AGENT},
                    timeout=10.0,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=10.0,
                    headers={"User-Agent": USER_AGENT},
                ) as client:
                    resp = await client.get(url, params=query)

            if resp.status_code == 429:
                retry_raw = resp.headers.get("Retry-After", "60")
                retry_after = int(retry_raw) if retry_raw.isdigit() else 60
                raise RateLimitError(provider=self.name, retry_after=retry_after)

            if resp.status_code >= 400:
                raise ProviderError(
                    message=f"OpenWeatherMap HTTP {resp.status_code}",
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
                message=f"OpenWeatherMap transport error: {exc}",
                provider=self.name,
            ) from exc

    async def fetch_forecast(self, lat: float, lon: float, days: int = 7) -> list[WeatherDay]:
        """Fetch 5-day / 3-hour forecast and aggregate into daily WeatherDay items."""
        raw = await self._get_json(OWM_FORECAST_URL, params={"lat": lat, "lon": lon})
        return self.normalize(raw, data_type="forecast")[:days]

    async def fetch_observed(self, lat: float, lon: float, days_back: int = 1) -> list[WeatherDay]:
        """Fetch current weather snapshot from OWM /weather as observed fallback."""
        _ = days_back
        raw = await self._get_json(OWM_WEATHER_URL, params={"lat": lat, "lon": lon})
        return self.normalize(raw, data_type="observed")

    def normalize(
        self,
        raw: dict[str, Any],
        data_type: Literal["observed", "forecast"] = "forecast",
    ) -> list[WeatherDay]:
        """Normalize either OWM 3-hour forecast list or single /weather response."""
        if "list" in raw:
            city: dict[str, Any] = raw.get("city", {})
            coord: dict[str, Any] = city.get("coord", {})
            lat_deg = float(coord.get("lat", 30.0))

            grouped: dict[date, list[dict[str, Any]]] = defaultdict(list)
            for item in raw.get("list", []):
                dt_ts = int(item["dt"])
                day_dt = datetime.fromtimestamp(dt_ts, tz=UTC).date()
                grouped[day_dt].append(item)

            days_out: list[WeatherDay] = []
            for day_dt in sorted(grouped.keys()):
                blocks = grouped[day_dt]
                temps = [float(b["main"]["temp"]) for b in blocks if "main" in b]
                t_mins = [float(b["main"]["temp_min"]) for b in blocks if "main" in b]
                t_maxs = [float(b["main"]["temp_max"]) for b in blocks if "main" in b]
                hums = [float(b["main"]["humidity"]) for b in blocks if "main" in b]
                winds = [
                    float(b["wind"]["speed"])
                    for b in blocks
                    if "wind" in b and "speed" in b["wind"]
                ]
                clouds = [
                    float(b["clouds"]["all"])
                    for b in blocks
                    if "clouds" in b and "all" in b["clouds"]
                ]
                pops = [float(b.get("pop", 0.0)) * 100.0 for b in blocks]
                rains = [float(b.get("rain", {}).get("3h", 0.0)) for b in blocks]

                avg_cloud = sum(clouds) / len(clouds) if clouds else 0.0
                days_out.append(
                    WeatherDay(
                        forecast_date=day_dt,
                        data_type=data_type,
                        temp_max_c=round(max(t_maxs), 2) if t_maxs else None,
                        temp_min_c=round(min(t_mins), 2) if t_mins else None,
                        temp_avg_c=(round(sum(temps) / len(temps), 2) if temps else None),
                        humidity_pct=(round(sum(hums) / len(hums), 2) if hums else None),
                        wind_speed_ms=(round(sum(winds) / len(winds), 2) if winds else None),
                        solar_rad_mj=estimate_solar_radiation_mj(
                            avg_cloud, day_dt, lat_deg=lat_deg
                        ),
                        precip_prob_pct=int(round(max(pops))) if pops else None,
                        precip_mm=round(sum(rains), 2) if rains else 0.0,
                        raw=raw,
                    )
                )
            return days_out

        # Single /weather response
        dt_ts = int(raw.get("dt", int(datetime.now(tz=UTC).timestamp())))
        day_dt = datetime.fromtimestamp(dt_ts, tz=UTC).date()
        lat_deg = float(raw.get("coord", {}).get("lat", 30.0))
        main = raw.get("main", {})
        wind = raw.get("wind", {})
        cloud_pct = float(raw.get("clouds", {}).get("all", 0.0))
        rain_1h = float(raw.get("rain", {}).get("1h", 0.0))

        return [
            WeatherDay(
                forecast_date=day_dt,
                data_type=data_type,
                temp_max_c=(float(main["temp_max"]) if "temp_max" in main else None),
                temp_min_c=(float(main["temp_min"]) if "temp_min" in main else None),
                temp_avg_c=float(main["temp"]) if "temp" in main else None,
                humidity_pct=(float(main["humidity"]) if "humidity" in main else None),
                wind_speed_ms=float(wind["speed"]) if "speed" in wind else None,
                solar_rad_mj=estimate_solar_radiation_mj(cloud_pct, day_dt, lat_deg=lat_deg),
                precip_prob_pct=None,
                precip_mm=round(rain_1h, 2),
                raw=raw,
            )
        ]
