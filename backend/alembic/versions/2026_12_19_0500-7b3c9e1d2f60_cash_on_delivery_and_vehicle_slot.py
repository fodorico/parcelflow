"""cash on delivery and where the package is in the vehicle

Revision ID: 7b3c9e1d2f60
Revises: 5e1a7c2b9d40
Create Date: 2026-12-19 05:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7b3c9e1d2f60"
down_revision: str | Sequence[str] | None = "5e1a7c2b9d40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("shipments", sa.Column("cod_minor", sa.BigInteger(), nullable=True))
    op.add_column("shipments", sa.Column("vehicle_slot", sa.String(length=40), nullable=True))
    op.create_check_constraint("cod_positive", "shipments", "cod_minor IS NULL OR cod_minor > 0")
    op.add_column(
        "shipment_events",
        sa.Column(
            "payment_method",
            sa.Enum(
                "cash",
                "transfer",
                name="paymentmethod",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        "payment_only_on_delivery",
        "shipment_events",
        "status = 'delivered' OR payment_method IS NULL",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("payment_only_on_delivery", "shipment_events", type_="check")
    op.drop_column("shipment_events", "payment_method")
    op.drop_constraint("cod_positive", "shipments", type_="check")
    op.drop_column("shipments", "vehicle_slot")
    op.drop_column("shipments", "cod_minor")
