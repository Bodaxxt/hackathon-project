import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from modules.farms.models import Crop, Farm, FarmCrop
from modules.farms.schemas import (
    FarmCreate,
    FarmCropCreate,
    FarmOut,
    FarmUpdate,
    GeoJsonPoint,
    GeoJsonPolygon,
    SoilType,
)
from shared.exceptions import AppError

MIN_AREA_HA = 0.01
MAX_AREA_HA = 500.0


def _enqueue_advisory_regeneration(farm_id: UUID) -> None:
    """Trigger background advisory regeneration after farm or crop mutations."""
    try:
        from worker.tasks.decision import regenerate_advisories_for_farm_task

        regenerate_advisories_for_farm_task.delay(str(farm_id))
    except Exception:
        # Broker may be unavailable in unit tests or offline dev setups.
        pass


async def compute_polygon_metrics(
    db: AsyncSession,
    geom_geojson: GeoJsonPolygon,
) -> tuple[str, float, GeoJsonPoint]:
    """Validate polygon via PostGIS and compute area_ha and centroid."""
    geojson_str = json.dumps(geom_geojson.model_dump())

    stmt = select(
        func.ST_IsValid(func.ST_GeomFromGeoJSON(geojson_str)).label("is_valid"),
        (
            func.ST_Area(
                func.cast(
                    func.ST_SetSRID(func.ST_GeomFromGeoJSON(geojson_str), 4326),
                    Farm.geom.type,
                )
            )
            / 10000.0
        ).label("area_ha"),
        func.ST_AsGeoJSON(
            func.ST_Centroid(func.ST_SetSRID(func.ST_GeomFromGeoJSON(geojson_str), 4326))
        ).label("centroid_json"),
        func.ST_AsText(func.ST_SetSRID(func.ST_GeomFromGeoJSON(geojson_str), 4326)).label("wkt"),
    )

    try:
        row = (await db.execute(stmt)).one()
    except Exception as exc:
        raise AppError(
            message="Invalid GeoJSON polygon geometry.",
            code="invalid_geometry",
            status_code=422,
        ) from exc

    if not row.is_valid:
        raise AppError(
            message="Polygon geometry is not valid (self-intersecting or malformed).",
            code="invalid_geometry",
            status_code=422,
        )

    area_ha = float(row.area_ha)
    if area_ha < MIN_AREA_HA or area_ha > MAX_AREA_HA:
        raise AppError(
            message=(
                f"Farm area ({area_ha:.4f} ha) must be between "
                f"{MIN_AREA_HA} ha and {MAX_AREA_HA} ha."
            ),
            code="invalid_area",
            status_code=422,
        )

    centroid_dict = json.loads(str(row.centroid_json))
    centroid = GeoJsonPoint(
        type="Point",
        coordinates=[float(c) for c in centroid_dict["coordinates"]],
    )
    return str(row.wkt), round(area_ha, 4), centroid


async def _farm_to_out(db: AsyncSession, farm: Farm) -> FarmOut:
    """Serialize a Farm ORM model to FarmOut with GeoJSON fields."""
    geo_row = (
        await db.execute(
            select(
                func.ST_AsGeoJSON(farm.geom).label("geom_json"),
                func.ST_AsGeoJSON(farm.centroid).label("centroid_json"),
            )
        )
    ).one()

    geom_dict = json.loads(str(geo_row.geom_json))
    centroid_dict = json.loads(str(geo_row.centroid_json))
    active_crops = [fc for fc in farm.farm_crops if fc.is_active]

    return FarmOut(
        id=farm.id,
        user_id=farm.user_id,
        name=farm.name,
        geom_geojson=GeoJsonPolygon.model_validate(geom_dict),
        centroid_geojson=GeoJsonPoint.model_validate(centroid_dict),
        area_ha=float(farm.area_ha),
        soil_type=cast(SoilType | None, farm.soil_type),
        notes=farm.notes,
        created_at=farm.created_at,
        updated_at=farm.updated_at,
        crops=active_crops,
    )


async def list_farms(
    db: AsyncSession,
    user_id: UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[FarmOut], int]:
    """List paginated active farms owned by user_id."""
    base_filter = (Farm.user_id == user_id, Farm.deleted_at.is_(None))
    total_stmt = select(func.count()).select_from(Farm).where(*base_filter)
    total = int((await db.execute(total_stmt)).scalar_one())

    stmt = (
        select(Farm)
        .options(selectinload(Farm.farm_crops).selectinload(FarmCrop.crop))
        .where(*base_filter)
        .order_by(Farm.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    farms = (await db.execute(stmt)).scalars().all()
    items = [await _farm_to_out(db, farm) for farm in farms]
    return items, total


async def get_owned_farm(
    db: AsyncSession,
    farm_id: UUID,
    user_id: UUID,
) -> Farm:
    """Fetch a non-deleted farm and enforce ownership."""
    stmt = (
        select(Farm)
        .options(selectinload(Farm.farm_crops).selectinload(FarmCrop.crop))
        .where(Farm.id == farm_id, Farm.deleted_at.is_(None))
    )
    farm = (await db.execute(stmt)).scalar_one_or_none()
    if farm is None:
        raise AppError(message="Farm not found.", code="farm_not_found", status_code=404)
    if farm.user_id != user_id:
        raise AppError(
            message="You do not have permission to access this farm.",
            code="forbidden",
            status_code=403,
        )
    return farm


async def create_farm(
    db: AsyncSession,
    user_id: UUID,
    payload: FarmCreate,
) -> FarmOut:
    """Create a farm parcel with server-computed area_ha and centroid."""
    wkt, area_ha, centroid = await compute_polygon_metrics(db, payload.geom_geojson)
    centroid_wkt = f"POINT({centroid.coordinates[0]} {centroid.coordinates[1]})"

    farm = Farm(
        user_id=user_id,
        name=payload.name.strip(),
        geom=f"SRID=4326;{wkt}",
        centroid=f"SRID=4326;{centroid_wkt}",
        area_ha=Decimal(str(area_ha)),
        soil_type=payload.soil_type,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(farm)
    await db.commit()

    created = await get_owned_farm(db, farm.id, user_id)
    return await _farm_to_out(db, created)


async def get_farm_detail(
    db: AsyncSession,
    farm_id: UUID,
    user_id: UUID,
) -> FarmOut:
    """Return a single owned farm."""
    farm = await get_owned_farm(db, farm_id, user_id)
    return await _farm_to_out(db, farm)


async def update_farm(
    db: AsyncSession,
    farm_id: UUID,
    user_id: UUID,
    payload: FarmUpdate,
) -> FarmOut:
    """Update farm metadata (name, soil_type, notes) with ownership check."""
    farm = await get_owned_farm(db, farm_id, user_id)
    if payload.name is not None:
        farm.name = payload.name.strip()
    if payload.soil_type is not None:
        farm.soil_type = payload.soil_type
    if payload.notes is not None:
        farm.notes = payload.notes.strip()
    await db.commit()
    refreshed = await get_owned_farm(db, farm_id, user_id)
    _enqueue_advisory_regeneration(farm_id)
    return await _farm_to_out(db, refreshed)


async def soft_delete_farm(
    db: AsyncSession,
    farm_id: UUID,
    user_id: UUID,
) -> None:
    """Soft-delete an owned farm."""
    farm = await get_owned_farm(db, farm_id, user_id)
    farm.deleted_at = datetime.now(tz=UTC)
    await db.commit()


async def attach_crop(
    db: AsyncSession,
    farm_id: UUID,
    user_id: UUID,
    payload: FarmCropCreate,
) -> FarmCrop:
    """Attach an active crop to an owned farm."""
    await get_owned_farm(db, farm_id, user_id)

    crop_res = await db.execute(
        select(Crop).where(Crop.id == payload.crop_id, Crop.is_active.is_(True))
    )
    crop = crop_res.scalar_one_or_none()
    if crop is None:
        raise AppError(message="Crop not found.", code="crop_not_found", status_code=404)

    existing_res = await db.execute(
        select(FarmCrop).where(
            FarmCrop.farm_id == farm_id,
            FarmCrop.crop_id == payload.crop_id,
            FarmCrop.planting_date == payload.planting_date,
            FarmCrop.is_active.is_(True),
        )
    )
    if existing_res.scalar_one_or_none() is not None:
        raise AppError(
            message="This crop planting is already attached to the farm.",
            code="duplicate_farm_crop",
            status_code=409,
        )

    fc = FarmCrop(
        farm_id=farm_id,
        crop_id=payload.crop_id,
        planting_date=payload.planting_date,
        harvest_date=payload.harvest_date,
        is_active=True,
    )
    db.add(fc)
    await db.commit()

    loaded = await db.execute(
        select(FarmCrop).options(selectinload(FarmCrop.crop)).where(FarmCrop.id == fc.id)
    )
    _enqueue_advisory_regeneration(farm_id)
    return loaded.scalar_one()


async def list_farm_crops(
    db: AsyncSession,
    farm_id: UUID,
    user_id: UUID,
) -> list[FarmCrop]:
    """List active crops attached to an owned farm."""
    await get_owned_farm(db, farm_id, user_id)
    res = await db.execute(
        select(FarmCrop)
        .options(selectinload(FarmCrop.crop))
        .where(FarmCrop.farm_id == farm_id, FarmCrop.is_active.is_(True))
        .order_by(FarmCrop.planting_date.desc())
    )
    return list(res.scalars().all())


async def detach_crop(
    db: AsyncSession,
    farm_id: UUID,
    fc_id: UUID,
    user_id: UUID,
) -> None:
    """Detach (deactivate) a crop from an owned farm."""
    await get_owned_farm(db, farm_id, user_id)
    res = await db.execute(
        select(FarmCrop).where(
            FarmCrop.id == fc_id,
            FarmCrop.farm_id == farm_id,
            FarmCrop.is_active.is_(True),
        )
    )
    fc = res.scalar_one_or_none()
    if fc is None:
        raise AppError(
            message="Attached crop record not found.",
            code="farm_crop_not_found",
            status_code=404,
        )
    fc.is_active = False
    await db.commit()


async def list_active_crops(db: AsyncSession) -> list[Crop]:
    """Return all active reference crops ordered by English name."""
    res = await db.execute(
        select(Crop).where(Crop.is_active.is_(True)).order_by(text("name_en ASC"))
    )
    return list(res.scalars().all())
