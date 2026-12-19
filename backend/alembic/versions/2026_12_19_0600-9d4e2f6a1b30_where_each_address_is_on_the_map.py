"""where each address is on the map, for optimizing routes

Revision ID: 9d4e2f6a1b30
Revises: 7b3c9e1d2f60
Create Date: 2026-12-19 06:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9d4e2f6a1b30"
down_revision: str | Sequence[str] | None = "7b3c9e1d2f60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("shipments", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("shipments", sa.Column("longitude", sa.Float(), nullable=True))
    op.create_check_constraint(
        "point_complete", "shipments", "(latitude IS NULL) = (longitude IS NULL)"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("point_complete", "shipments", type_="check")
    op.drop_column("shipments", "longitude")
    op.drop_column("shipments", "latitude")
