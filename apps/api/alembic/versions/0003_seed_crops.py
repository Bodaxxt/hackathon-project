"""Seed 8 reference crops with FAO-56 Kc values.

Revision ID: 0003_seed_crops
Revises: 0002_auth_and_farms
Create Date: 2026-12-11 00:02:00.000000
"""

import uuid
from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_seed_crops"
down_revision: str | None = "0002_auth_and_farms"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CROPS_SEED: list[dict[str, object]] = [
    {
        "id": uuid.UUID("11111111-1111-4111-8111-111111111101"),
        "name_ar": "طماطم",
        "name_en": "Tomato",
        "kc_ini": Decimal("0.60"),
        "kc_mid": Decimal("1.15"),
        "kc_end": Decimal("0.80"),
        "stage_lengths": {"ini": 30, "dev": 40, "mid": 45, "late": 30},
        "is_active": True,
    },
    {
        "id": uuid.UUID("11111111-1111-4111-8111-111111111102"),
        "name_ar": "قمح",
        "name_en": "Wheat",
        "kc_ini": Decimal("0.30"),
        "kc_mid": Decimal("1.15"),
        "kc_end": Decimal("0.25"),
        "stage_lengths": {"ini": 20, "dev": 30, "mid": 60, "late": 40},
        "is_active": True,
    },
    {
        "id": uuid.UUID("11111111-1111-4111-8111-111111111103"),
        "name_ar": "ذرة شامية",
        "name_en": "Maize",
        "kc_ini": Decimal("0.30"),
        "kc_mid": Decimal("1.20"),
        "kc_end": Decimal("0.35"),
        "stage_lengths": {"ini": 25, "dev": 40, "mid": 45, "late": 30},
        "is_active": True,
    },
    {
        "id": uuid.UUID("11111111-1111-4111-8111-111111111104"),
        "name_ar": "بطاطس",
        "name_en": "Potato",
        "kc_ini": Decimal("0.50"),
        "kc_mid": Decimal("1.15"),
        "kc_end": Decimal("0.75"),
        "stage_lengths": {"ini": 25, "dev": 30, "mid": 45, "late": 30},
        "is_active": True,
    },
    {
        "id": uuid.UUID("11111111-1111-4111-8111-111111111105"),
        "name_ar": "بصل",
        "name_en": "Onion",
        "kc_ini": Decimal("0.70"),
        "kc_mid": Decimal("1.05"),
        "kc_end": Decimal("0.75"),
        "stage_lengths": {"ini": 15, "dev": 25, "mid": 70, "late": 40},
        "is_active": True,
    },
    {
        "id": uuid.UUID("11111111-1111-4111-8111-111111111106"),
        "name_ar": "قطن",
        "name_en": "Cotton",
        "kc_ini": Decimal("0.35"),
        "kc_mid": Decimal("1.20"),
        "kc_end": Decimal("0.70"),
        "stage_lengths": {"ini": 30, "dev": 50, "mid": 60, "late": 55},
        "is_active": True,
    },
    {
        "id": uuid.UUID("11111111-1111-4111-8111-111111111107"),
        "name_ar": "نخيل التمر",
        "name_en": "Date Palm",
        "kc_ini": Decimal("0.90"),
        "kc_mid": Decimal("0.95"),
        "kc_end": Decimal("0.95"),
        "stage_lengths": {"ini": 90, "dev": 90, "mid": 120, "late": 65},
        "is_active": True,
    },
    {
        "id": uuid.UUID("11111111-1111-4111-8111-111111111108"),
        "name_ar": "برسيم حجازي",
        "name_en": "Alfalfa",
        "kc_ini": Decimal("0.40"),
        "kc_mid": Decimal("1.20"),
        "kc_end": Decimal("1.15"),
        "stage_lengths": {"ini": 10, "dev": 30, "mid": 25, "late": 10},
        "is_active": True,
    },
]


def upgrade() -> None:
    """Insert 8 FAO-56 reference crops."""
    crops_table = sa.table(
        "crops",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("name_ar", sa.String),
        sa.column("name_en", sa.String),
        sa.column("kc_ini", sa.Numeric(4, 2)),
        sa.column("kc_mid", sa.Numeric(4, 2)),
        sa.column("kc_end", sa.Numeric(4, 2)),
        sa.column("stage_lengths", postgresql.JSONB),
        sa.column("is_active", sa.Boolean),
    )
    op.bulk_insert(crops_table, CROPS_SEED)


def downgrade() -> None:
    """Delete the 8 seeded reference crops."""
    ids = [str(row["id"]) for row in CROPS_SEED]
    op.execute(
        sa.text("DELETE FROM crops WHERE id = ANY(:ids)").bindparams(
            sa.bindparam("ids", ids, type_=postgresql.ARRAY(postgresql.UUID(as_uuid=True)))
        )
    )
