from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from modules.auth.dependencies import get_current_user
from modules.auth.models import User
from modules.farms.schemas import (
    CropOut,
    FarmCreate,
    FarmCropCreate,
    FarmCropOut,
    FarmListResponse,
    FarmOut,
    FarmUpdate,
)
from modules.farms.service import (
    attach_crop,
    create_farm,
    detach_crop,
    get_farm_detail,
    list_active_crops,
    list_farm_crops,
    list_farms,
    soft_delete_farm,
    update_farm,
)

router = APIRouter(prefix="/api/v1", tags=["farms"])


@router.get("/farms", response_model=FarmListResponse)
async def list_farms_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FarmListResponse:
    """List paginated farms belonging to the authenticated user."""
    items, total = await list_farms(db, current_user.id, page=page, page_size=page_size)
    return FarmListResponse(items=items, total=total, page=page, page_size=page_size)


@router.post("/farms", response_model=FarmOut, status_code=201)
async def create_farm_endpoint(
    payload: FarmCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FarmOut:
    """Create a new farm parcel with server-computed area and centroid."""
    return await create_farm(db, current_user.id, payload)


@router.get("/farms/{farm_id}", response_model=FarmOut)
async def get_farm_endpoint(
    farm_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FarmOut:
    """Get a single farm parcel owned by the authenticated user."""
    return await get_farm_detail(db, farm_id, current_user.id)


@router.patch("/farms/{farm_id}", response_model=FarmOut)
async def update_farm_endpoint(
    farm_id: UUID,
    payload: FarmUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FarmOut:
    """Update farm name, soil_type, or notes."""
    return await update_farm(db, farm_id, current_user.id, payload)


@router.delete("/farms/{farm_id}", status_code=204)
async def delete_farm_endpoint(
    farm_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Soft-delete an owned farm parcel."""
    await soft_delete_farm(db, farm_id, current_user.id)


@router.post("/farms/{farm_id}/crops", response_model=FarmCropOut, status_code=201)
async def attach_crop_endpoint(
    farm_id: UUID,
    payload: FarmCropCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FarmCropOut:
    """Attach a reference crop planting to an owned farm."""
    fc = await attach_crop(db, farm_id, current_user.id, payload)
    return FarmCropOut.model_validate(fc)


@router.get("/farms/{farm_id}/crops", response_model=list[FarmCropOut])
async def list_farm_crops_endpoint(
    farm_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[FarmCropOut]:
    """List active crops attached to an owned farm."""
    items = await list_farm_crops(db, farm_id, current_user.id)
    return [FarmCropOut.model_validate(item) for item in items]


@router.delete("/farms/{farm_id}/crops/{fc_id}", status_code=204)
async def detach_crop_endpoint(
    farm_id: UUID,
    fc_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Detach an active crop from an owned farm."""
    await detach_crop(db, farm_id, fc_id, current_user.id)


@router.get("/crops", response_model=list[CropOut], tags=["crops"])
async def list_crops_endpoint(
    db: AsyncSession = Depends(get_db),
) -> list[CropOut]:
    """Public list of active reference crops with FAO-56 Kc values."""
    crops = await list_active_crops(db)
    return [CropOut.model_validate(crop) for crop in crops]
