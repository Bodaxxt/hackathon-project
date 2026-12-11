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
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base


class CropStageLog(Base):
    """Daily resolved crop growth stage and Kc value per farm crop."""

    __tablename__ = "crop_stage_log"
    __table_args__ = (
        UniqueConstraint(
            "farm_crop_id",
            "computed_on",
            name="uq_crop_stage_log_farm_crop_date",
        ),
        Index(
            "ix_crop_stage_log_farm_crop_computed_on",
            "farm_crop_id",
            "computed_on",
        ),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    farm_crop_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("farm_crops.id", ondelete="CASCADE"),
        nullable=False,
    )
    computed_on: Mapped[date] = mapped_column(Date, nullable=False)
    days_since_plant: Mapped[int] = mapped_column(Integer, nullable=False)
    current_stage: Mapped[str] = mapped_column(String(10), nullable=False)
    kc_value: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)


class Advisory(Base):
    """Daily irrigation advisory with full FAO-56 and weather traceability."""

    __tablename__ = "advisories"
    __table_args__ = (
        UniqueConstraint(
            "farm_id",
            "farm_crop_id",
            "advisory_date",
            "engine_version",
            name="uq_advisories_farm_crop_date_version",
        ),
        Index("ix_advisories_farm_date", "farm_id", "advisory_date"),
        Index("ix_advisories_date_action", "advisory_date", "action"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    farm_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
    )
    farm_crop_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("farm_crops.id", ondelete="SET NULL"),
        nullable=True,
    )
    advisory_date: Mapped[date] = mapped_column(Date, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    et0_mm: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    kc: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    etc_mm: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    effective_rain_mm: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, default=Decimal("0.000"), server_default="0"
    )
    net_irrigation_mm: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    area_ha: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)

    water_liters: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    time_window: Mapped[str | None] = mapped_column(String(20), nullable=True)
    reason_code: Mapped[str] = mapped_column(String(30), nullable=False)
    reason_ar: Mapped[str] = mapped_column(Text, nullable=False)
    reason_en: Mapped[str] = mapped_column(Text, nullable=False)

    override_applied: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # JSONB override_details stores matched rule context/action snapshot.
    override_details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    engine_version: Mapped[str] = mapped_column(
        String(10), nullable=False, default="1.0.0", server_default="1.0.0"
    )
    weather_snapshot_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False
    )


class AdvisoryOverride(Base):
    """Declarative override rule evaluated in priority order after ETc calculation."""

    __tablename__ = "advisory_overrides"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    rule_id: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name_ar: Mapped[str] = mapped_column(String(120), nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    # JSONB DSL structures for declarative rule evaluation.
    condition_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    action_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
