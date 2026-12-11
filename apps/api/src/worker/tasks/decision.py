import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from celery import shared_task
from sqlalchemy import select

from core.db import async_session_factory
from core.logging import get_logger
from modules.decision.service import generate_advisory, generate_all_advisories
from modules.farms.models import FarmCrop

logger = get_logger(__name__)


async def _run_generate_daily_advisories() -> dict[str, object]:
    today = datetime.now(tz=UTC).date()
    async with async_session_factory() as db:
        result = await generate_all_advisories(db, today)
        return {
            "target_date": today.isoformat(),
            "total": result.total,
            "success": result.success,
            "failed": result.failed,
            "duration_ms": result.duration_ms,
        }


async def _run_regenerate_for_farm(farm_id: str) -> dict[str, int]:
    fid = UUID(farm_id)
    today = datetime.now(tz=UTC).date()
    generated = 0
    failed = 0
    async with async_session_factory() as db:
        farm_crops = (
            (
                await db.execute(
                    select(FarmCrop).where(
                        FarmCrop.farm_id == fid,
                        FarmCrop.is_active.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        for fc in farm_crops:
            for offset in range(7):
                try:
                    await generate_advisory(db, fid, fc.id, today + timedelta(days=offset))
                    generated += 1
                except Exception:
                    failed += 1
    return {"generated": generated, "failed": failed}


@shared_task
def generate_daily_advisories_task() -> dict[str, object]:
    """Generate daily irrigation advisories at 05:00 UTC (07:00 Cairo)."""
    return asyncio.run(_run_generate_daily_advisories())


@shared_task
def regenerate_advisories_for_farm_task(farm_id: str) -> dict[str, int]:
    """Regenerate next 7 days of advisories when a farm or crop changes."""
    return asyncio.run(_run_regenerate_for_farm(farm_id))
