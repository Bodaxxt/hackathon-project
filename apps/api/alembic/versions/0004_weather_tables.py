"""Create weather_snapshots, weather_fetch_log, and provider_health tables.

Revision ID: 0004_weather_tables
Revises: 0003_seed_crops
Create Date: 2026-12-12 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004_weather_tables"
down_revision: str | None = "0003_seed_crops"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create weather ingestion tables and indexes."""
    op.create_table(
        "weather_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("forecast_date", sa.Date(), nullable=False),
        sa.Column("data_type", sa.String(length=20), nullable=False),
        sa.Column("temp_max_c", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("temp_min_c", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("temp_avg_c", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("humidity_pct", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("wind_speed_ms", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("solar_rad_mj", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("precip_prob_pct", sa.SmallInteger(), nullable=True),
        sa.Column("precip_mm", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column(
            "raw_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("is_valid", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("validation_notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["farm_id"], ["farms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "farm_id",
            "forecast_date",
            "provider",
            "data_type",
            name="uq_weather_snapshots_farm_date_provider_type",
        ),
    )
    op.create_index(
        "ix_weather_snapshots_farm_forecast_date",
        "weather_snapshots",
        ["farm_id", sa.text("forecast_date DESC")],
        unique=False,
    )
    op.create_index(
        "ix_weather_snapshots_fetched_at",
        "weather_snapshots",
        [sa.text("fetched_at DESC")],
        unique=False,
    )

    op.create_table(
        "weather_fetch_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("http_status", sa.SmallInteger(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("records_ingested", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["farm_id"], ["farms.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_weather_fetch_log_provider_started_at",
        "weather_fetch_log",
        ["provider", sa.text("started_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_weather_fetch_log_status_started_at",
        "weather_fetch_log",
        ["status", sa.text("started_at DESC")],
        unique=False,
    )

    op.create_table(
        "provider_health",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "consecutive_failures",
            sa.SmallInteger(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("is_circuit_open", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("circuit_opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("avg_latency_ms", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider"),
    )


def downgrade() -> None:
    """Drop weather ingestion tables and indexes."""
    op.drop_table("provider_health")
    op.drop_index("ix_weather_fetch_log_status_started_at", table_name="weather_fetch_log")
    op.drop_index("ix_weather_fetch_log_provider_started_at", table_name="weather_fetch_log")
    op.drop_table("weather_fetch_log")
    op.drop_index("ix_weather_snapshots_fetched_at", table_name="weather_snapshots")
    op.drop_index("ix_weather_snapshots_farm_forecast_date", table_name="weather_snapshots")
    op.drop_table("weather_snapshots")
