"""Validate FAO-56 decision engine against demo farms for the next 7 days."""

import asyncio
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from core.config import get_settings
from core.db import async_session_factory
from core.logging import configure_logging, get_logger
from modules.auth.models import User
from modules.decision.service import generate_advisory
from modules.farms.models import Farm, FarmCrop

logger = get_logger(__name__)
DEMO_PHONE = "+201000000000"


async def run_validation() -> int:
    """Generate 7-day advisories for demo farms and print an audit table."""
    settings = get_settings()
    configure_logging(settings.log_level)

    today = datetime.now(tz=UTC).date()
    warnings = 0

    async with async_session_factory() as db:
        user = (await db.execute(select(User).where(User.phone == DEMO_PHONE))).scalar_one_or_none()
        if user is None:
            logger.error("validate_engine_failed reason=demo_user_not_found")
            return 1

        farms = (
            (
                await db.execute(
                    select(Farm)
                    .options(selectinload(Farm.farm_crops).selectinload(FarmCrop.crop))
                    .where(Farm.user_id == user.id, Farm.deleted_at.is_(None))
                )
            )
            .scalars()
            .all()
        )

        header = (
            f"{'Farm':<24} | {'Crop':<10} | {'Date':<10} | {'ET0':>5} | {'Kc':>5} | "
            f"{'ETc':>5} | {'Rain':>5} | {'Net':>5} | {'Liters':>8} | {'Action':<8} | Reason"
        )
        sys.stdout.write(header + "\n")
        sys.stdout.write("-" * len(header) + "\n")

        for farm in farms:
            active_crops = [fc for fc in farm.farm_crops if fc.is_active]
            for fc in active_crops:
                for offset in range(7):
                    target_date = today + timedelta(days=offset)
                    adv = await generate_advisory(db, farm.id, fc.id, target_date)
                    line = (
                        f"{farm.name[:24]:<24} | {fc.crop.name_en[:10]:<10} | "
                        f"{target_date.isoformat()} | {float(adv.et0_mm):>5.2f} | "
                        f"{float(adv.kc):>5.2f} | {float(adv.etc_mm):>5.2f} | "
                        f"{float(adv.effective_rain_mm):>5.2f} | "
                        f"{float(adv.net_irrigation_mm):>5.2f} | {adv.water_liters:>8d} | "
                        f"{adv.action:<8} | {adv.reason_en}"
                    )
                    sys.stdout.write(line + "\n")

                    # Sanity flag: 0.5 ha equivalent should not exceed 80,000 L/ha/day in Dec
                    liters_per_ha = adv.water_liters / max(float(adv.area_ha), 0.01)
                    if liters_per_ha > 80_000:
                        warnings += 1
                        logger.warning(
                            "validate_engine_high_water farm=%s date=%s liters_per_ha=%.0f",
                            farm.name,
                            target_date.isoformat(),
                            liters_per_ha,
                        )

    return 1 if warnings > 0 else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_validation()))
