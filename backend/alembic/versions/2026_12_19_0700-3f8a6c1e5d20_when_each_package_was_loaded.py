"""when each package was loaded into the courier's vehicle

Revision ID: 3f8a6c1e5d20
Revises: 9d4e2f6a1b30
Create Date: 2026-12-19 07:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3f8a6c1e5d20"
down_revision: str | Sequence[str] | None = "9d4e2f6a1b30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("shipments", sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("shipments", "loaded_at")
