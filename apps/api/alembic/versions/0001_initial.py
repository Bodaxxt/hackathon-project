"""Initial empty migration for Sprint 0 foundation.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-11 00:00:00.000000
"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply initial empty schema baseline."""


def downgrade() -> None:
    """Revert initial empty schema baseline."""
