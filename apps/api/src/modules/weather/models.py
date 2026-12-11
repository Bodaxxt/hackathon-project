from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base


class WeatherSnapshot(Base):
    """Normalized daily weather observation or forecast per farm and provider."""

    __tablename__ = "weather_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "farm_id",
            "forecast_date",
            "provider",
            "data_type",
            name="uq_weather_snapshots_farm_date_provider_type",
        ),
        Index(
            "ix_weather_snapshots_farm_forecast_date",
            "farm_id",
            "forecast_date",
        ),
        Index("ix_weather_snapshots_fetched_at", "fetched_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    farm_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    data_type: Mapped[str] = mapped_column(String(20), nullable=False)

    temp_max_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    temp_min_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    temp_avg_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    humidity_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    wind_speed_ms: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    solar_rad_mj: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    precip_prob_pct: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    precip_mm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)

    # Raw provider JSON payload stored for audit and re-parsing.
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_valid: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    validation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class WeatherFetchLog(Base):
    """Audit log of weather API fetch attempts per provider and optional farm."""

    __tablename__ = "weather_fetch_log"
    __table_args__ = (
        Index("ix_weather_fetch_log_provider_started_at", "provider", "started_at"),
        Index("ix_weather_fetch_log_status_started_at", "status", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    farm_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="SET NULL"),
        nullable=True,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    http_status: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    records_ingested: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )


class ProviderHealth(Base):
    """Circuit-breaker and latency tracking state per weather provider."""

    __tablename__ = "provider_health"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    provider: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default="0"
    )
    is_circuit_open: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    circuit_opened_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    avg_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
