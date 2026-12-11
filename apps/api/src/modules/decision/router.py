from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from modules.auth.dependencies import get_current_user, require_admin
from modules.auth.models import User
from modules.decision.schemas import (
    AdminAdvisoryStatsResponse,
    AdminGenerateResponse,
    AdvisoryExplainResponse,
    AdvisoryHistoryResponse,
    AdvisoryOut,
)
from modules.decision.service import (
    explain_advisory,
    generate_all_advisories,
    get_advisory_history,
    get_advisory_stats,
    get_or_generate_today_advisory,
    get_upcoming_advisories,
)
from modules.farms.service import get_owned_farm

router = APIRouter(prefix="/api/v1", tags=["decision"])


@router.get("/farms/{farm_id}/advisory/today", response_model=AdvisoryOut)
async def get_today_advisory_endpoint(
    farm_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AdvisoryOut:
    """Return today's irrigation advisory for an owned farm (generates on-demand if missing)."""
    await get_owned_farm(db, farm_id, current_user.id)
    return await get_or_generate_today_advisory(db, farm_id)


@router.get("/farms/{farm_id}/advisory/upcoming", response_model=list[AdvisoryOut])
async def get_upcoming_advisories_endpoint(
    farm_id: UUID,
    days: int = Query(default=7, ge=1, le=14),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AdvisoryOut]:
    """Return daily advisories for the next N days for an owned farm."""
    await get_owned_farm(db, farm_id, current_user.id)
    return await get_upcoming_advisories(db, farm_id, days=days)


@router.get("/farms/{farm_id}/advisory/history", response_model=AdvisoryHistoryResponse)
async def get_advisory_history_endpoint(
    farm_id: UUID,
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AdvisoryHistoryResponse:
    """Return paginated historical advisories for an owned farm."""
    await get_owned_farm(db, farm_id, current_user.id)
    items, total = await get_advisory_history(
        db, farm_id, from_date=from_date, to_date=to_date, page=page, page_size=page_size
    )
    return AdvisoryHistoryResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/advisories/{advisory_id}/explain", response_model=AdvisoryExplainResponse)
async def explain_advisory_endpoint(
    advisory_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AdvisoryExplainResponse:
    """Return full FAO-56 ET₀, Kc, rain, and override traceability for an owned advisory."""
    return await explain_advisory(db, advisory_id, current_user.id)


@router.post("/admin/advisories/generate", response_model=AdminGenerateResponse)
async def admin_generate_advisories_endpoint(
    target_date: date | None = Query(default=None, alias="date"),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminGenerateResponse:
    """Manually trigger advisory generation for all active farms (admin-only)."""
    effective_date = target_date or datetime.now(tz=UTC).date()
    result = await generate_all_advisories(db, effective_date)
    return AdminGenerateResponse(
        target_date=effective_date,
        total=result.total,
        success=result.success,
        failed=result.failed,
        duration_ms=result.duration_ms,
        failure_reasons=result.failure_reasons,
    )


@router.get("/admin/advisories/stats", response_model=AdminAdvisoryStatsResponse)
async def admin_advisory_stats_endpoint(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminAdvisoryStatsResponse:
    """Return aggregate advisory statistics over a date range (admin-only)."""
    return await get_advisory_stats(db, from_date=from_date, to_date=to_date)
