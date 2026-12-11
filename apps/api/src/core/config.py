from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "swdias"
    app_version: str = "0.1.0"
    environment: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://swdias:swdias_dev_password@postgres:5432/swdias"
    redis_url: str = "redis://redis:6379/0"

    minio_endpoint: str = "http://minio:9000"
    minio_root_user: str = "swdias_minio"
    minio_root_password: str = "swdias_minio_password"
    minio_bucket: str = "swdias"

    jwt_secret_key: str = "dev-only-change-in-production-32-bytes-minimum-key"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_rate_limit_max: int = 3
    otp_rate_limit_window_seconds: int = 900

    cors_origins: str = "http://localhost:3000,http://localhost"

    owm_api_key: str = ""
    weather_cache_ttl_seconds: int = 3600
    weather_circuit_failure_threshold: int = 3
    weather_circuit_open_minutes: int = 30

    design_tokens_path: Path = (
        Path(__file__).resolve().parents[4] / "packages" / "design-tokens" / "tokens.json"
    )

    @property
    def is_dev(self) -> bool:
        """Return True when running in local development or test mode."""
        return self.environment.lower() in {"development", "dev", "local", "test"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
