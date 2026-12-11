"""Add crops.max_height_m and create crop_stage_log, advisories, advisory_overrides.

Revision ID: 0005_decision_engine
Revises: 0004_weather_tables
Create Date: 2026-12-12 00:01:00.000000
"""

import uuid
from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0005_decision_engine"
down_revision: str | None = "0004_weather_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CROP_HEIGHTS: dict[str, Decimal] = {
    "Tomato": Decimal("1.00"),
    "Wheat": Decimal("0.90"),
    "Maize": Decimal("2.00"),
    "Potato": Decimal("0.60"),
    "Onion": Decimal("0.40"),
    "Cotton": Decimal("1.30"),
    "Date Palm": Decimal("8.00"),
    "Alfalfa": Decimal("0.70"),
}

OVERRIDE_RULES: list[dict[str, object]] = [
    {
        "id": uuid.UUID("22222222-2222-4222-8222-222222222201"),
        "rule_id": "rain_heavy_48h",
        "name_ar": "تأجيل الري بسبب أمطار غزيرة متوقعة",
        "name_en": "Postpone irrigation due to heavy rain forecast",
        "description": "Postpone irrigation when max 48h precipitation probability >= 60%.",
        "priority": 10,
        "is_active": True,
        "condition_json": {"all": [{"field": "max_precip_prob_48h", "op": ">=", "value": 60}]},
        "action_json": {"action": "POSTPONE", "water_liters_multiplier": 0},
    },
    {
        "id": uuid.UUID("22222222-2222-4222-8222-222222222202"),
        "rule_id": "rain_light_48h",
        "name_ar": "تقليل كمية الري لوجود احتمال أمطار خفيفة",
        "name_en": "Reduce irrigation due to light rain probability",
        "description": "Reduce irrigation by 50% when max 48h precipitation probability >= 30%.",
        "priority": 20,
        "is_active": True,
        "condition_json": {"all": [{"field": "max_precip_prob_48h", "op": ">=", "value": 30}]},
        "action_json": {"action": "REDUCE", "water_liters_multiplier": 0.5},
    },
    {
        "id": uuid.UUID("22222222-2222-4222-8222-222222222203"),
        "rule_id": "heat_stress",
        "name_ar": "الري في الصباح الباكر لتفادي الإجهاد الحراري",
        "name_en": "Irrigate early morning to avoid heat stress",
        "description": "Schedule early morning irrigation when temp_max_c >= 38 C.",
        "priority": 30,
        "is_active": True,
        "condition_json": {"all": [{"field": "temp_max_c", "op": ">=", "value": 38}]},
        "action_json": {"action": "IRRIGATE", "time_window": "early_morning"},
    },
    {
        "id": uuid.UUID("22222222-2222-4222-8222-222222222204"),
        "rule_id": "high_wind",
        "name_ar": "الري مساءً لتجنب تطاير المياه بسبب الرياح",
        "name_en": "Irrigate in the evening to avoid wind drift",
        "description": "Schedule evening irrigation when wind_speed_ms >= 8 m/s.",
        "priority": 40,
        "is_active": True,
        "condition_json": {"all": [{"field": "wind_speed_ms", "op": ">=", "value": 8}]},
        "action_json": {"action": "IRRIGATE", "time_window": "evening"},
    },
]


def upgrade() -> None:
    """Create decision engine tables, add max_height_m to crops, and seed rules."""
    op.add_column(
        "crops",
        sa.Column(
            "max_height_m",
            sa.Numeric(precision=4, scale=2),
            server_default="1.00",
            nullable=False,
        ),
    )
    for crop_name, height in CROP_HEIGHTS.items():
        op.execute(
            sa.text("UPDATE crops SET max_height_m = :height WHERE name_en = :name_en").bindparams(
                height=height, name_en=crop_name
            )
        )

    op.create_table(
        "crop_stage_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_crop_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("computed_on", sa.Date(), nullable=False),
        sa.Column("days_since_plant", sa.Integer(), nullable=False),
        sa.Column("current_stage", sa.String(length=10), nullable=False),
        sa.Column("kc_value", sa.Numeric(precision=4, scale=3), nullable=False),
        sa.ForeignKeyConstraint(["farm_crop_id"], ["farm_crops.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "farm_crop_id",
            "computed_on",
            name="uq_crop_stage_log_farm_crop_date",
        ),
    )
    op.create_index(
        "ix_crop_stage_log_farm_crop_computed_on",
        "crop_stage_log",
        ["farm_crop_id", sa.text("computed_on DESC")],
        unique=False,
    )

    op.create_table(
        "advisories",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_crop_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("advisory_date", sa.Date(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("et0_mm", sa.Numeric(precision=6, scale=3), nullable=False),
        sa.Column("kc", sa.Numeric(precision=4, scale=3), nullable=False),
        sa.Column("etc_mm", sa.Numeric(precision=6, scale=3), nullable=False),
        sa.Column(
            "effective_rain_mm",
            sa.Numeric(precision=6, scale=3),
            server_default="0",
            nullable=False,
        ),
        sa.Column("net_irrigation_mm", sa.Numeric(precision=6, scale=3), nullable=False),
        sa.Column("area_ha", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("water_liters", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("time_window", sa.String(length=20), nullable=True),
        sa.Column("reason_code", sa.String(length=30), nullable=False),
        sa.Column("reason_ar", sa.Text(), nullable=False),
        sa.Column("reason_en", sa.Text(), nullable=False),
        sa.Column("override_applied", sa.String(length=30), nullable=True),
        sa.Column(
            "override_details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "engine_version",
            sa.String(length=10),
            server_default="1.0.0",
            nullable=False,
        ),
        sa.Column(
            "weather_snapshot_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["farm_crop_id"], ["farm_crops.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["farm_id"], ["farms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "farm_id",
            "farm_crop_id",
            "advisory_date",
            "engine_version",
            name="uq_advisories_farm_crop_date_version",
        ),
    )
    op.create_index(
        "ix_advisories_farm_date",
        "advisories",
        ["farm_id", sa.text("advisory_date DESC")],
        unique=False,
    )
    op.create_index(
        "ix_advisories_date_action",
        "advisories",
        ["advisory_date", "action"],
        unique=False,
    )

    op.create_table(
        "advisory_overrides",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule_id", sa.String(length=30), nullable=False),
        sa.Column("name_ar", sa.String(length=120), nullable=False),
        sa.Column("name_en", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("priority", sa.SmallInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "condition_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "action_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("rule_id"),
    )

    overrides_table = sa.table(
        "advisory_overrides",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("rule_id", sa.String),
        sa.column("name_ar", sa.String),
        sa.column("name_en", sa.String),
        sa.column("description", sa.Text),
        sa.column("priority", sa.SmallInteger),
        sa.column("is_active", sa.Boolean),
        sa.column("condition_json", postgresql.JSONB),
        sa.column("action_json", postgresql.JSONB),
    )
    op.bulk_insert(overrides_table, OVERRIDE_RULES)


def downgrade() -> None:
    """Drop decision engine tables and remove crops.max_height_m."""
    op.drop_table("advisory_overrides")
    op.drop_index("ix_advisories_date_action", table_name="advisories")
    op.drop_index("ix_advisories_farm_date", table_name="advisories")
    op.drop_table("advisories")
    op.drop_index("ix_crop_stage_log_farm_crop_computed_on", table_name="crop_stage_log")
    op.drop_table("crop_stage_log")
    op.drop_column("crops", "max_height_m")
