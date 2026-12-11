import json
from collections.abc import AsyncGenerator
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from shapely.geometry import shape
from shapely.ops import transform as shapely_transform
from sqlalchemy.sql import Select

from core.db import get_db
from core.redis import get_redis_client
from main import app
from modules.decision.models import Advisory, AdvisoryOverride, CropStageLog
from modules.farms.models import Crop, Farm, FarmCrop
from modules.weather.models import WeatherSnapshot


class FakeRedis:
    """In-memory async Redis stub for unit and integration tests."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def setex(self, key: str, seconds: int, value: str) -> bool:
        self.store[key] = value
        self.ttls[key] = seconds
        return True

    async def incr(self, key: str) -> int:
        val = int(self.store.get(key, "0")) + 1
        self.store[key] = str(val)
        return val

    async def expire(self, key: str, seconds: int) -> bool:
        self.ttls[key] = seconds
        return True

    async def delete(self, key: str) -> int:
        existed = 1 if key in self.store else 0
        self.store.pop(key, None)
        self.ttls.pop(key, None)
        return existed

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None


class _FakeScalarResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)

    def first(self) -> Any:
        return self._rows[0] if self._rows else None


class _FakeResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        if not self._rows:
            raise AssertionError("Expected scalar_one, got 0 rows")
        return self._rows[0]

    def one(self) -> Any:
        if not self._rows:
            raise AssertionError("Expected one row, got 0 rows")
        return self._rows[0]

    def one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def all(self) -> list[Any]:
        return list(self._rows)

    def scalars(self) -> _FakeScalarResult:
        return _FakeScalarResult(self._rows)


class _RowObj:
    """Simple attribute-accessible row object."""

    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)


class InMemorySession:
    """In-memory async session supporting auth and farms ORM operations."""

    def __init__(self, store: dict[str, list[Any]]) -> None:
        self.store = store
        self._pending: list[Any] = []

    def add(self, obj: Any) -> None:
        now = datetime.now(tz=UTC)
        if getattr(obj, "id", None) is None:
            obj.id = uuid4()
        if getattr(obj, "created_at", None) is None:
            obj.created_at = now
        if getattr(obj, "updated_at", None) is None:
            obj.updated_at = now
        self._pending.append(obj)

    async def commit(self) -> None:
        for obj in self._pending:
            table = obj.__tablename__
            if obj not in self.store[table]:
                self.store[table].append(obj)
        self._pending.clear()

    async def refresh(self, obj: Any) -> None:
        if isinstance(obj, Farm):
            obj.farm_crops = [fc for fc in self.store["farm_crops"] if fc.farm_id == obj.id]
        elif isinstance(obj, FarmCrop):
            for c in self.store["crops"]:
                if c.id == obj.crop_id:
                    obj.crop = c
                    break

    async def execute(self, stmt: Any) -> _FakeResult:
        sql_text = str(stmt)
        if not isinstance(stmt, Select):
            if "INSERT INTO crop_stage_log" in sql_text:
                compiled = stmt.compile()
                params = compiled.params
                fc_id = params["farm_crop_id"]
                c_on = params["computed_on"]
                existing = next(
                    (
                        item
                        for item in self.store["crop_stage_log"]
                        if item.farm_crop_id == fc_id and item.computed_on == c_on
                    ),
                    None,
                )
                if existing is not None:
                    existing.days_since_plant = params["days_since_plant"]
                    existing.current_stage = params["current_stage"]
                    existing.kc_value = params["kc_value"]
                else:
                    self.store["crop_stage_log"].append(
                        CropStageLog(
                            id=params["id"],
                            farm_crop_id=fc_id,
                            computed_on=c_on,
                            days_since_plant=params["days_since_plant"],
                            current_stage=params["current_stage"],
                            kc_value=params["kc_value"],
                        )
                    )
                return _FakeResult([])

            if "INSERT INTO advisories" in sql_text:
                compiled = stmt.compile()
                params = compiled.params
                f_id = params["farm_id"]
                fc_id = params["farm_crop_id"]
                a_date = params["advisory_date"]
                eng = params["engine_version"]
                existing = next(
                    (
                        item
                        for item in self.store["advisories"]
                        if item.farm_id == f_id
                        and item.farm_crop_id == fc_id
                        and item.advisory_date == a_date
                        and item.engine_version == eng
                    ),
                    None,
                )
                fields = {
                    "generated_at": params["generated_at"],
                    "et0_mm": params["et0_mm"],
                    "kc": params["kc"],
                    "etc_mm": params["etc_mm"],
                    "effective_rain_mm": params["effective_rain_mm"],
                    "net_irrigation_mm": params["net_irrigation_mm"],
                    "area_ha": params["area_ha"],
                    "water_liters": params["water_liters"],
                    "action": params["action"],
                    "time_window": params["time_window"],
                    "reason_code": params["reason_code"],
                    "reason_ar": params["reason_ar"],
                    "reason_en": params["reason_en"],
                    "override_applied": params["override_applied"],
                    "override_details": params["override_details"],
                    "weather_snapshot_ids": params["weather_snapshot_ids"],
                }
                if existing is not None:
                    for k, v in fields.items():
                        setattr(existing, k, v)
                else:
                    self.store["advisories"].append(
                        Advisory(
                            id=params["id"],
                            farm_id=f_id,
                            farm_crop_id=fc_id,
                            advisory_date=a_date,
                            engine_version=eng,
                            **fields,
                        )
                    )
                return _FakeResult([])

            # Handle pg_insert(WeatherSnapshot).on_conflict_do_update(...)
            if "INSERT INTO weather_snapshots" in sql_text:
                compiled = stmt.compile()
                params = compiled.params
                # Multi-row insert params are keyed like farm_id_m0, farm_id_m1... or single
                row_indices: set[str] = set()
                for key in params:
                    if "_m" in key:
                        row_indices.add(key.rsplit("_m", 1)[1])
                suffixes = sorted(row_indices, key=int) if row_indices else [""]
                for sfx in suffixes:
                    tag = f"_m{sfx}" if sfx != "" else ""
                    farm_id = params[f"farm_id{tag}"]
                    f_date = params[f"forecast_date{tag}"]
                    prov = params[f"provider{tag}"]
                    d_type = params[f"data_type{tag}"]
                    existing = next(
                        (
                            w
                            for w in self.store["weather_snapshots"]
                            if w.farm_id == farm_id
                            and w.forecast_date == f_date
                            and w.provider == prov
                            and w.data_type == d_type
                        ),
                        None,
                    )
                    fields = {
                        "fetched_at": params[f"fetched_at{tag}"],
                        "temp_max_c": params.get(f"temp_max_c{tag}"),
                        "temp_min_c": params.get(f"temp_min_c{tag}"),
                        "temp_avg_c": params.get(f"temp_avg_c{tag}"),
                        "humidity_pct": params.get(f"humidity_pct{tag}"),
                        "wind_speed_ms": params.get(f"wind_speed_ms{tag}"),
                        "solar_rad_mj": params.get(f"solar_rad_mj{tag}"),
                        "precip_prob_pct": params.get(f"precip_prob_pct{tag}"),
                        "precip_mm": params.get(f"precip_mm{tag}"),
                        "raw_payload": params[f"raw_payload{tag}"],
                        "is_valid": params[f"is_valid{tag}"],
                        "validation_notes": params.get(f"validation_notes{tag}"),
                    }
                    if existing is not None:
                        for k, v in fields.items():
                            setattr(existing, k, v)
                    else:
                        self.store["weather_snapshots"].append(
                            WeatherSnapshot(
                                id=params[f"id{tag}"],
                                farm_id=farm_id,
                                provider=prov,
                                forecast_date=f_date,
                                data_type=d_type,
                                **fields,
                            )
                        )
            return _FakeResult([])

        if isinstance(stmt, Select):
            compiled = stmt.compile()
            params = compiled.params

            # Centroid lat/lon query (single farm or active-crop farms join)
            if "ST_Y(" in sql_text:
                from shapely import wkt as shapely_wkt

                farms = [f for f in self.store["farms"] if f.deleted_at is None]
                if "JOIN farm_crops" in sql_text:
                    active_farm_ids = {
                        fc.farm_id for fc in self.store["farm_crops"] if fc.is_active
                    }
                    farms = [f for f in farms if f.id in active_farm_ids]
                else:
                    uid = next((v for v in params.values() if isinstance(v, UUID)), None)
                    if uid is not None:
                        farms = [f for f in farms if f.id == uid]

                rows_out = []
                for f in farms:
                    c_wkt = str(f.centroid).replace("SRID=4326;", "")
                    pt = shapely_wkt.loads(c_wkt)
                    rows_out.append(_RowObj(id=f.id, lat=float(pt.y), lon=float(pt.x)))
                return _FakeResult(rows_out)

            # PostGIS metric computation query
            if "ST_IsValid" in sql_text:
                geojson_raw = next(
                    v for v in params.values() if isinstance(v, str) and "Polygon" in v
                )
                geom_dict = json.loads(geojson_raw)
                poly = shape(geom_dict)
                is_valid = bool(poly.is_valid and not poly.is_empty)
                # Approximate meters^2 near 30N latitude: 1 deg lat ~ 110852m, 1 deg lon ~ 96486m
                projected = shapely_transform(lambda x, y: (x * 96486.0, y * 110852.0), poly)
                area_ha = float(projected.area / 10000.0)
                centroid = poly.centroid
                return _FakeResult(
                    [
                        _RowObj(
                            is_valid=is_valid,
                            area_ha=area_ha,
                            centroid_json=json.dumps(
                                {
                                    "type": "Point",
                                    "coordinates": [centroid.x, centroid.y],
                                }
                            ),
                            wkt=poly.wkt,
                        )
                    ]
                )

            # _farm_to_out GeoJSON conversion query
            if "ST_AsGeoJSON(farms.geom)" in sql_text or (
                "ST_AsGeoJSON" in sql_text and "FROM" not in sql_text.upper()
            ):
                # Find the farm in params or match the last queried farm
                geom_val = next(iter(params.values()), "")
                centroid_val = list(params.values())[1] if len(params) > 1 else ""
                geom_wkt = str(geom_val).replace("SRID=4326;", "")
                cent_wkt = str(centroid_val).replace("SRID=4326;", "")
                from shapely import wkt as shapely_wkt

                g = shapely_wkt.loads(geom_wkt)
                c = shapely_wkt.loads(cent_wkt)
                return _FakeResult(
                    [
                        _RowObj(
                            geom_json=json.dumps(
                                {
                                    "type": "Polygon",
                                    "coordinates": [
                                        [[float(x), float(y)] for x, y in g.exterior.coords]
                                    ],
                                }
                            ),
                            centroid_json=json.dumps(
                                {"type": "Point", "coordinates": [float(c.x), float(c.y)]}
                            ),
                        )
                    ]
                )

            # COUNT(*) FROM farms
            if "count(*)" in sql_text.lower() and "FROM farms" in sql_text:
                uid = next((v for v in params.values() if isinstance(v, UUID)), None)
                matches = [
                    f
                    for f in self.store["farms"]
                    if f.deleted_at is None and (uid is None or f.user_id == uid)
                ]
                return _FakeResult([len(matches)])

            if "FROM users" in sql_text:
                users = list(self.store["users"])
                for v in params.values():
                    if isinstance(v, str):
                        users = [u for u in users if u.phone == v]
                    elif isinstance(v, UUID):
                        users = [u for u in users if u.id == v]
                return _FakeResult(users)

            if "FROM otp_codes" in sql_text:
                otps = [o for o in self.store["otp_codes"] if o.consumed_at is None]
                str_params = [v for v in params.values() if isinstance(v, str)]
                if len(str_params) >= 2:
                    phone, purpose = str_params[0], str_params[1]
                    otps = [o for o in otps if o.phone == phone and o.purpose == purpose]
                otps.sort(key=lambda o: o.created_at, reverse=True)
                return _FakeResult(otps[:1])

            if "FROM crops" in sql_text:
                crops = [c for c in self.store["crops"] if c.is_active]
                for v in params.values():
                    if isinstance(v, UUID):
                        crops = [c for c in crops if c.id == v]
                return _FakeResult(crops)

            if "FROM farms" in sql_text:
                farms = [f for f in self.store["farms"] if f.deleted_at is None]
                for v in params.values():
                    if isinstance(v, UUID):
                        # Distinguish farm_id vs user_id by checking if any farm has id == v
                        if any(f.id == v for f in self.store["farms"]):
                            farms = [f for f in farms if f.id == v]
                        else:
                            farms = [f for f in farms if f.user_id == v]
                for f in farms:
                    await self.refresh(f)
                farms.sort(key=lambda f: f.created_at, reverse=True)
                return _FakeResult(farms)

            if "FROM farm_crops" in sql_text:
                fcs = [fc for fc in self.store["farm_crops"] if fc.is_active]
                for v in params.values():
                    if isinstance(v, UUID):
                        fcs = [fc for fc in fcs if fc.farm_id == v or fc.crop_id == v or fc.id == v]
                for fc in fcs:
                    await self.refresh(fc)
                return _FakeResult(fcs)

            if "FROM provider_health" in sql_text:
                rows = list(self.store["provider_health"])
                for v in params.values():
                    if isinstance(v, str):
                        rows = [r for r in rows if r.provider == v]
                return _FakeResult(rows)

            if "FROM weather_fetch_log" in sql_text:
                logs = list(self.store["weather_fetch_log"])
                logs.sort(key=lambda item: item.started_at, reverse=True)
                return _FakeResult(logs)

            if "FROM weather_snapshots" in sql_text:
                snaps = list(self.store["weather_snapshots"])
                for v in params.values():
                    if isinstance(v, UUID):
                        snaps = [s for s in snaps if s.farm_id == v or s.id == v]
                    elif isinstance(v, str) and v in {"forecast", "observed"}:
                        snaps = [s for s in snaps if s.data_type == v]
                snaps = [s for s in snaps if s.is_valid]
                snaps.sort(key=lambda s: s.forecast_date)
                return _FakeResult(snaps)

            if "FROM advisory_overrides" in sql_text:
                rules = [r for r in self.store["advisory_overrides"] if r.is_active]
                rules.sort(key=lambda r: r.priority)
                return _FakeResult(rules)

            if "FROM crop_stage_log" in sql_text:
                logs = list(self.store["crop_stage_log"])
                for v in params.values():
                    if isinstance(v, UUID):
                        logs = [item for item in logs if item.farm_crop_id == v]
                    elif isinstance(v, date):
                        logs = [item for item in logs if item.computed_on == v]
                return _FakeResult(logs)

            if "count(*)" in sql_text.lower() and "FROM advisories" in sql_text:
                advs = list(self.store["advisories"])
                for v in params.values():
                    if isinstance(v, UUID):
                        advs = [a for a in advs if a.farm_id == v]
                return _FakeResult([len(advs)])

            if "FROM advisories" in sql_text:
                advs = list(self.store["advisories"])
                for v in params.values():
                    if isinstance(v, UUID):
                        advs = [
                            a
                            for a in advs
                            if a.id == v or a.farm_id == v or a.farm_crop_id == v
                        ]
                    elif isinstance(v, date):
                        if "advisory_date >=" in sql_text and "advisory_date <=" not in sql_text:
                            advs = [a for a in advs if a.advisory_date >= v]
                        elif "advisory_date <=" in sql_text and "advisory_date >=" not in sql_text:
                            advs = [a for a in advs if a.advisory_date <= v]
                        elif "advisory_date =" in sql_text:
                            advs = [a for a in advs if a.advisory_date == v]
                advs.sort(key=lambda a: a.advisory_date)
                return _FakeResult(advs)

        return _FakeResult([])


def _seed_crops() -> list[Crop]:
    return [
        Crop(
            id=UUID("11111111-1111-4111-8111-111111111101"),
            name_ar="طماطم",
            name_en="Tomato",
            kc_ini=Decimal("0.60"),
            kc_mid=Decimal("1.15"),
            kc_end=Decimal("0.80"),
            stage_lengths={"ini": 30, "dev": 40, "mid": 45, "late": 30},
            is_active=True,
        ),
        Crop(
            id=UUID("11111111-1111-4111-8111-111111111102"),
            name_ar="قمح",
            name_en="Wheat",
            kc_ini=Decimal("0.30"),
            kc_mid=Decimal("1.15"),
            kc_end=Decimal("0.25"),
            stage_lengths={"ini": 20, "dev": 30, "mid": 60, "late": 40},
            is_active=True,
        ),
    ]


@pytest.fixture
def fake_redis() -> FakeRedis:
    """Provide a fresh FakeRedis instance per test."""
    return FakeRedis()


def _seed_override_rules() -> list[AdvisoryOverride]:
    return [
        AdvisoryOverride(
            id=UUID("22222222-2222-4222-8222-222222222201"),
            rule_id="rain_heavy_48h",
            name_ar="تأجيل الري بسبب أمطار غزيرة متوقعة",
            name_en="Postpone irrigation due to heavy rain forecast",
            priority=10,
            is_active=True,
            condition_json={"all": [{"field": "max_precip_prob_48h", "op": ">=", "value": 60}]},
            action_json={"action": "POSTPONE", "water_liters_multiplier": 0},
        ),
        AdvisoryOverride(
            id=UUID("22222222-2222-4222-8222-222222222202"),
            rule_id="rain_light_48h",
            name_ar="تقليل كمية الري لوجود احتمال أمطار خفيفة",
            name_en="Reduce irrigation due to light rain probability",
            priority=20,
            is_active=True,
            condition_json={"all": [{"field": "max_precip_prob_48h", "op": ">=", "value": 30}]},
            action_json={"action": "REDUCE", "water_liters_multiplier": 0.5},
        ),
        AdvisoryOverride(
            id=UUID("22222222-2222-4222-8222-222222222203"),
            rule_id="heat_stress",
            name_ar="الري في الصباح الباكر لتفادي الإجهاد الحراري",
            name_en="Irrigate early morning to avoid heat stress",
            priority=30,
            is_active=True,
            condition_json={"all": [{"field": "temp_max_c", "op": ">=", "value": 38}]},
            action_json={"action": "IRRIGATE", "time_window": "early_morning"},
        ),
        AdvisoryOverride(
            id=UUID("22222222-2222-4222-8222-222222222204"),
            rule_id="high_wind",
            name_ar="الري مساءً لتجنب تطاير المياه بسبب الرياح",
            name_en="Irrigate in the evening to avoid wind drift",
            priority=40,
            is_active=True,
            condition_json={"all": [{"field": "wind_speed_ms", "op": ">=", "value": 8}]},
            action_json={"action": "IRRIGATE", "time_window": "evening"},
        ),
    ]


@pytest.fixture
def db_store() -> dict[str, list[Any]]:
    """Provide a fresh in-memory database store per test."""
    return {
        "users": [],
        "otp_codes": [],
        "crops": _seed_crops(),
        "farms": [],
        "farm_crops": [],
        "weather_snapshots": [],
        "weather_fetch_log": [],
        "provider_health": [],
        "crop_stage_log": [],
        "advisories": [],
        "advisory_overrides": _seed_override_rules(),
    }


@pytest.fixture
async def client(
    fake_redis: FakeRedis,
    db_store: dict[str, list[Any]],
) -> AsyncGenerator[AsyncClient, None]:
    """Provide an AsyncClient wired to the FastAPI app with overridden DB and Redis."""

    async def override_get_db() -> AsyncGenerator[InMemorySession, None]:
        yield InMemorySession(db_store)

    def override_get_redis() -> FakeRedis:
        return fake_redis

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis_client] = override_get_redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client

    app.dependency_overrides.clear()
