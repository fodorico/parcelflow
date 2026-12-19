"""pickups and returns: shipments the courier collects

Revision ID: 6c2d9a4b7e10
Revises: 3f8a6c1e5d20
Create Date: 2026-12-19 08:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6c2d9a4b7e10"
down_revision: str | Sequence[str] | None = "3f8a6c1e5d20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "shipments",
        sa.Column(
            "kind",
            sa.Enum(
                "delivery",
                "pickup",
                name="shipmentkind",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            server_default="delivery",
            nullable=False,
        ),
    )
    op.add_column("shipments", sa.Column("return_of_id", sa.Uuid(), nullable=True))
    op.create_index("ix_shipments_return_of_id", "shipments", ["return_of_id"], unique=True)
    op.create_foreign_key(
        "shipments_return_of_id_fkey",
        "shipments",
        "shipments",
        ["return_of_id"],
        ["id"],
    )
    op.create_check_constraint(
        "no_cash_on_pickup", "shipments", "kind = 'delivery' OR cod_minor IS NULL"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("no_cash_on_pickup", "shipments", type_="check")
    op.drop_constraint("shipments_return_of_id_fkey", "shipments", type_="foreignkey")
    op.drop_index("ix_shipments_return_of_id", table_name="shipments")
    op.drop_column("shipments", "return_of_id")
    op.drop_column("shipments", "kind")
