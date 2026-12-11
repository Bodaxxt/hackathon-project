from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base, TimestampMixin


class Crop(TimestampMixin, Base):
    """Reference crop catalog with FAO-56 Kc coefficients and stage lengths."""

    __tablename__ = "crops"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    name_ar: Mapped[str] = mapped_column(String(80), nullable=False)
    name_en: Mapped[str] = mapped_column(String(80), nullable=False)
    kc_ini: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    kc_mid: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    kc_end: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    # JSONB stage_lengths holds integer day counts per FAO-56 stage: {"ini": 30, ...}
    stage_lengths: Mapped[dict[str, int]] = mapped_column(JSONB, nullable=False)
    max_height_m: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), nullable=False, default=Decimal("1.00"), server_default="1.00"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class Farm(TimestampMixin, Base):
    """Registered farm parcel with PostGIS polygon geometry and computed area."""

    __tablename__ = "farms"
    __table_args__ = (
        Index("ix_farms_user_id", "user_id"),
        Index("ix_farms_geom", "geom", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # GeoAlchemy2 Geography has no generic parameter in stubs; Any is required here.
    geom: Mapped[Any] = mapped_column(Geography(geometry_type="POLYGON", srid=4326), nullable=False)
    centroid: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=False
    )
    area_ha: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    soil_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    farm_crops: Mapped[list["FarmCrop"]] = relationship(
        "FarmCrop", back_populates="farm", cascade="all, delete-orphan"
    )


class FarmCrop(TimestampMixin, Base):
    """Crop planting assignment on a farm parcel."""

    __tablename__ = "farm_crops"
    __table_args__ = (
        Index(
            "uq_farm_crops_active_planting",
            "farm_id",
            "crop_id",
            "planting_date",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    farm_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
    )
    crop_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("crops.id"),
        nullable=False,
    )
    planting_date: Mapped[date] = mapped_column(Date, nullable=False)
    harvest_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    farm: Mapped[Farm] = relationship("Farm", back_populates="farm_crops")
    crop: Mapped[Crop] = relationship("Crop")
