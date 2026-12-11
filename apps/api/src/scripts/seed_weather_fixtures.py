"""Seed 7 days of realistic December weather snapshots for the 2 demo farms."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from core.config import get_settings
from core.db import async_session_factory
from core.logging import configure_logging, get_logger
from modules.auth.models import User
from modules.farms.models import Farm
from modules.weather.models import WeatherSnapshot

logger = get_logger(__name__)

DEMO_PHONE = "+201000000000"

# Realistic December daily profiles for Nile Delta (Mansoura) and Upper Egypt (Minya)
DELTA_DECEMBER = [
    (21.4, 11.2, 16.0, 68.0, 3.1, 11.8, 15, 0.2),
    (20.8, 10.8, 15.6, 70.0, 3.4, 11.2, 25, 0.8),
    (22.1, 11.6, 16.5, 64.0, 2.8, 12.4, 10, 0.0),
    (22.6, 12.0, 17.0, 62.0, 2.5, 12.9, 5, 0.0),
    (21.0, 10.5, 15.4, 72.0, 3.8, 10.9, 30, 1.4),
    (20.3, 10.1, 14.9, 74.0, 4.1, 10.5, 35, 2.1),
    (21.8, 11.3, 16.2, 65.0, 2.9, 12.1, 10, 0.0),
]

UPPER_DECEMBER = [
    (24.5, 9.8, 17.1, 48.0, 2.6, 14.2, 5, 0.0),
    (25.1, 10.2, 17.5, 45.0, 2.4, 14.6, 0, 0.0),
    (24.8, 9.9, 17.2, 47.0, 2.7, 14.4, 0, 0.0),
    (23.9, 9.1, 16.4, 51.0, 3.1, 13.8, 5, 0.0),
    (24.2, 9.5, 16.8, 49.0, 2.8, 14.1, 0, 0.0),
    (25.4, 10.5, 17.8, 44.0, 2.3, 14.8, 0, 0.0),
    (25.0, 10.1, 17.4, 46.0, 2.5, 14.5, 0, 0.0),
]


async def seed_weather_fixtures() -> None:
    """Insert or update 7-day forecast snapshots for the 2 demo farms."""
    settings = get_settings()
    configure_logging(settings.log_level)

    async with async_session_factory() as db:
        user = (await db.execute(select(User).where(User.phone == DEMO_PHONE))).scalar_one_or_none()
        if user is None:
            logger.warning("seed_weather_skipped reason=demo_user_not_found")
            return

        farms = (
            (
                await db.execute(
                    select(Farm).where(
                        Farm.user_id == user.id,
                        Farm.deleted_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        if not farms:
            logger.warning("seed_weather_skipped reason=no_demo_farms")
            return

        now = datetime.now(tz=UTC)
        today = date.today()
        rows: list[dict[str, object]] = []

        for idx, farm in enumerate(farms):
            profile = DELTA_DECEMBER if idx == 0 else UPPER_DECEMBER
            for offset, vals in enumerate(profile):
                t_max, t_min, t_avg, hum, wind, solar, prob, precip = vals
                f_date = today + timedelta(days=offset)
                rows.append(
                    {
                        "id": uuid4(),
                        "farm_id": farm.id,
                        "provider": "open-meteo",
                        "fetched_at": now,
                        "forecast_date": f_date,
                        "data_type": "forecast",
                        "temp_max_c": Decimal(str(t_max)),
                        "temp_min_c": Decimal(str(t_min)),
                        "temp_avg_c": Decimal(str(t_avg)),
                        "humidity_pct": Decimal(str(hum)),
                        "wind_speed_ms": Decimal(str(wind)),
                        "solar_rad_mj": Decimal(str(solar)),
                        "precip_prob_pct": prob,
                        "precip_mm": Decimal(str(precip)),
                        "raw_payload": {"source": "seed_weather_fixtures", "day": offset},
                        "is_valid": True,
                        "validation_notes": None,
                    }
                )

        stmt = pg_insert(WeatherSnapshot).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_weather_snapshots_farm_date_provider_type",
            set_={
                "fetched_at": stmt.excluded.fetched_at,
                "temp_max_c": stmt.excluded.temp_max_c,
                "temp_min_c": stmt.excluded.temp_min_c,
                "temp_avg_c": stmt.excluded.temp_avg_c,
                "humidity_pct": stmt.excluded.humidity_pct,
                "wind_speed_ms": stmt.excluded.wind_speed_ms,
                "solar_rad_mj": stmt.excluded.solar_rad_mj,
                "precip_prob_pct": stmt.excluded.precip_prob_pct,
                "precip_mm": stmt.excluded.precip_mm,
                "raw_payload": stmt.excluded.raw_payload,
                "is_valid": stmt.excluded.is_valid,
            },
        )
        await db.execute(stmt)
        await db.commit()
        logger.info("seed_weather_complete farms=%d rows=%d", len(farms), len(rows))


if __name__ == "__main__":
    asyncio.run(seed_weather_fixtures())
