"""Seed a demo farmer account, 2 Egyptian farms, and attached crops."""

import asyncio
import secrets
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from core.config import get_settings
from core.db import async_session_factory
from core.logging import configure_logging, get_logger
from modules.auth.models import OtpCode, User
from modules.auth.service import hash_otp
from modules.farms.models import Crop, Farm, FarmCrop
from modules.farms.schemas import FarmCreate, GeoJsonPolygon
from modules.farms.service import create_farm

logger = get_logger(__name__)

DEMO_PHONE = "+201000000000"


async def run_seed() -> None:
    """Create demo user, 2 farms (Nile Delta + Upper Egypt), and attach Tomato + Wheat."""
    settings = get_settings()
    configure_logging(settings.log_level)

    async with async_session_factory() as db:
        user_res = await db.execute(select(User).where(User.phone == DEMO_PHONE))
        user = user_res.scalar_one_or_none()
        if user is None:
            user = User(
                phone=DEMO_PHONE,
                name="الحاج محمود — مزارع تجريبي",
                language="ar",
                role="farmer",
                is_verified=True,
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)

        existing_farms = (
            (
                await db.execute(
                    select(Farm).where(Farm.user_id == user.id, Farm.deleted_at.is_(None))
                )
            )
            .scalars()
            .all()
        )

        if len(existing_farms) == 0:
            delta_farm = await create_farm(
                db,
                user.id,
                FarmCreate(
                    name="مزرعة الدلتا — المنصورة",
                    soil_type="clay",
                    notes="ري سطحي — أرض طينية خصبة",
                    geom_geojson=GeoJsonPolygon(
                        type="Polygon",
                        coordinates=[
                            [
                                [31.3750, 31.0400],
                                [31.3780, 31.0400],
                                [31.3780, 31.0425],
                                [31.3750, 31.0425],
                                [31.3750, 31.0400],
                            ]
                        ],
                    ),
                ),
            )
            upper_farm = await create_farm(
                db,
                user.id,
                FarmCreate(
                    name="مزرعة الصعيد — المنيا",
                    soil_type="loam",
                    notes="حقل قمح شتوي",
                    geom_geojson=GeoJsonPolygon(
                        type="Polygon",
                        coordinates=[
                            [
                                [30.7450, 28.1050],
                                [30.7485, 28.1050],
                                [30.7485, 28.1078],
                                [30.7450, 28.1078],
                                [30.7450, 28.1050],
                            ]
                        ],
                    ),
                ),
            )

            crops = (await db.execute(select(Crop))).scalars().all()
            by_name = {c.name_en: c for c in crops}
            tomato = by_name.get("Tomato")
            wheat = by_name.get("Wheat")

            if tomato is not None:
                db.add(
                    FarmCrop(
                        farm_id=delta_farm.id,
                        crop_id=tomato.id,
                        planting_date=date.today() - timedelta(days=20),
                        is_active=True,
                    )
                )
            if wheat is not None:
                db.add(
                    FarmCrop(
                        farm_id=upper_farm.id,
                        crop_id=wheat.id,
                        planting_date=date.today() - timedelta(days=30),
                        is_active=True,
                    )
                )
            await db.commit()

        otp_code = f"{secrets.randbelow(1_000_000):06d}"
        from datetime import UTC, datetime

        db.add(
            OtpCode(
                phone=DEMO_PHONE,
                code_hash=hash_otp(otp_code),
                purpose="login",
                expires_at=datetime.now(tz=UTC) + timedelta(minutes=15),
                attempts=0,
            )
        )
        await db.commit()

        logger.info(
            "seed_demo_complete phone=%s otp=%s delta_area_ha=%s",
            DEMO_PHONE,
            otp_code,
            Decimal("0.0"),
        )
        # Emit clear QA login info to stdout for `make seed-demo`
        sys_msg = f"Demo user ready: phone={DEMO_PHONE} | OTP={otp_code} (valid 15m)"
        logger.info(sys_msg)


if __name__ == "__main__":
    asyncio.run(run_seed())
