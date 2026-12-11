from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class GeoJsonPolygon(BaseModel):
    """GeoJSON Polygon geometry in WGS84 (EPSG:4326)."""

    type: Literal["Polygon"] = "Polygon"
    coordinates: list[list[list[float]]] = Field(
        ...,
        examples=[
            [
                [
                    [31.2357, 30.0444],
                    [31.2377, 30.0444],
                    [31.2377, 30.0464],
                    [31.2357, 30.0464],
                    [31.2357, 30.0444],
                ]
            ]
        ],
    )

    @field_validator("coordinates")
    @classmethod
    def validate_rings(cls, value: list[list[list[float]]]) -> list[list[list[float]]]:
        """Ensure outer ring has at least 4 positions and valid lon/lat ranges."""
        if not value or len(value[0]) < 4:
            raise ValueError("Polygon outer ring must contain at least 4 coordinate pairs.")
        for ring in value:
            for point in ring:
                if len(point) < 2:
                    raise ValueError("Each coordinate must contain [longitude, latitude].")
                lon, lat = point[0], point[1]
                if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
                    raise ValueError("Coordinates out of WGS84 bounds.")
        return value


class GeoJsonPoint(BaseModel):
    """GeoJSON Point geometry in WGS84 (EPSG:4326)."""

    type: Literal["Point"] = "Point"
    coordinates: list[float] = Field(..., examples=[[31.2367, 30.0454]])


SoilType = Literal["sandy", "clay", "loam", "silt"]


class FarmCreate(BaseModel):
    """Payload to register a new farm parcel."""

    name: str = Field(..., min_length=2, max_length=120, examples=["مزرعة النيل"])
    geom_geojson: GeoJsonPolygon
    soil_type: SoilType | None = Field(default=None, examples=["clay"])
    notes: str | None = Field(default=None, max_length=2000, examples=["حقل طماطم شتوي"])


class FarmUpdate(BaseModel):
    """Payload to update farm metadata (geometry is immutable)."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    soil_type: SoilType | None = None
    notes: str | None = Field(default=None, max_length=2000)


class CropOut(BaseModel):
    """Public crop catalog item with FAO-56 Kc values."""

    id: UUID
    name_ar: str
    name_en: str
    kc_ini: Decimal
    kc_mid: Decimal
    kc_end: Decimal
    stage_lengths: dict[str, int]
    is_active: bool

    model_config = {"from_attributes": True}


class FarmCropCreate(BaseModel):
    """Payload to attach a crop to a farm parcel."""

    crop_id: UUID
    planting_date: date = Field(..., examples=["2026-10-15"])
    harvest_date: date | None = Field(default=None, examples=["2027-02-20"])


class FarmCropOut(BaseModel):
    """Attached crop planting record on a farm."""

    id: UUID
    farm_id: UUID
    crop_id: UUID
    planting_date: date
    harvest_date: date | None
    is_active: bool
    crop: CropOut

    model_config = {"from_attributes": True}


class FarmOut(BaseModel):
    """Farm parcel response with GeoJSON geometry and computed area."""

    id: UUID
    user_id: UUID
    name: str
    geom_geojson: GeoJsonPolygon
    centroid_geojson: GeoJsonPoint
    area_ha: float
    soil_type: SoilType | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    crops: list[FarmCropOut] = Field(default_factory=list)


class FarmListResponse(BaseModel):
    """Paginated list of farms owned by the authenticated user."""

    items: list[FarmOut]
    total: int
    page: int
    page_size: int
