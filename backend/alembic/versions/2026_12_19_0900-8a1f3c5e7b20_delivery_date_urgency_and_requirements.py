"""delivery date, urgent stops and what each delivery requires

Revision ID: 8a1f3c5e7b20
Revises: 6c2d9a4b7e10
Create Date: 2026-12-19 09:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8a1f3c5e7b20"
down_revision: str | Sequence[str] | None = "6c2d9a4b7e10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FLAGS = ("urgent", "requires_photo", "requires_signature", "requires_adult")


def upgrade() -> None:
    """Upgrade schema."""
    # Shipments made before dates existed are for the day the database thinks it is.
    op.add_column(
        "shipments",
        sa.Column(
            "delivery_date", sa.Date(), server_default=sa.text("CURRENT_DATE"), nullable=False
        ),
    )
    op.create_index("ix_shipments_delivery_date", "shipments", ["delivery_date"])
    for flag in FLAGS:
        op.add_column(
            "shipments",
            sa.Column(flag, sa.Boolean(), server_default=sa.text("false"), nullable=False),
        )
    op.create_check_constraint(
        "no_age_check_on_pickup", "shipments", "kind = 'delivery' OR NOT requires_adult"
    )
    op.add_column(
        "shipment_events",
        sa.Column("adult_checked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("shipment_events", "adult_checked")
    op.drop_constraint("no_age_check_on_pickup", "shipments", type_="check")
    for flag in reversed(FLAGS):
        op.drop_column("shipments", flag)
    op.drop_index("ix_shipments_delivery_date", table_name="shipments")
    op.drop_column("shipments", "delivery_date")
