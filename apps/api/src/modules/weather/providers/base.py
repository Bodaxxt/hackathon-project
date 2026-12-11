from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal


class ProviderError(Exception):
    """Raised when an upstream weather provider fails to return valid data."""

    def __init__(
        self,
        message: str,
        provider: str,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.http_status = http_status


class RateLimitError(ProviderError):
    """Raised when an upstream weather provider responds with HTTP 429."""

    def __init__(
        self,
        provider: str,
        retry_after: int = 60,
        message: str = "Upstream provider rate limit exceeded.",
    ) -> None:
        super().__init__(message=message, provider=provider, http_status=429)
        self.retry_after = retry_after


@dataclass
class WeatherDay:
    """Normalized daily weather record produced by any WeatherProvider."""

    forecast_date: date
    data_type: Literal["observed", "forecast"]
    temp_max_c: float | None
    temp_min_c: float | None
    temp_avg_c: float | None
    humidity_pct: float | None
    wind_speed_ms: float | None
    solar_rad_mj: float | None
    precip_prob_pct: int | None
    precip_mm: float | None
    # Raw provider JSON payload varies across Open-Meteo and OWM schemas.
    raw: dict[str, Any]


class WeatherProvider(ABC):
    """Abstract interface for external weather data providers."""

    name: str

    @abstractmethod
    async def fetch_forecast(self, lat: float, lon: float, days: int = 7) -> list[WeatherDay]:
        """Fetch daily weather forecast for the given WGS84 coordinates."""

    @abstractmethod
    async def fetch_observed(self, lat: float, lon: float, days_back: int = 1) -> list[WeatherDay]:
        """Fetch recent observed daily weather for the given WGS84 coordinates."""

    @abstractmethod
    def normalize(
        self,
        raw: dict[str, Any],  # Raw provider JSON varies by endpoint.
        data_type: Literal["observed", "forecast"] = "forecast",
    ) -> list[WeatherDay]:
        """Normalize raw provider JSON into a list of WeatherDay records."""
