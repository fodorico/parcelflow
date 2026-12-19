"""proof of a failed visit: a failed event may keep a location and a photo

Revision ID: 5e1a7c2b9d40
Revises: d86a845ab6fd
Create Date: 2026-12-19 04:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5e1a7c2b9d40"
down_revision: str | Sequence[str] | None = "d86a845ab6fd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint("proof_only_on_delivery", "shipment_events", type_="check")
    op.drop_constraint("files_only_on_delivery", "shipment_events", type_="check")
    op.create_check_constraint(
        "received_only_on_delivery",
        "shipment_events",
        "status = 'delivered' OR received_by IS NULL",
    )
    op.create_check_constraint(
        "location_on_delivery_or_failure",
        "shipment_events",
        "status IN ('delivered', 'failed') OR latitude IS NULL",
    )
    op.create_check_constraint(
        "signature_only_on_delivery",
        "shipment_events",
        "status = 'delivered' OR signature_type IS NULL",
    )
    op.create_check_constraint(
        "photo_on_delivery_or_failure",
        "shipment_events",
        "status IN ('delivered', 'failed') OR photo_type IS NULL",
    )


def downgrade() -> None:
    """Downgrade schema. Failed visits lose the location and photo they kept."""
    op.execute(
        "UPDATE shipment_events SET latitude = NULL, longitude = NULL, accuracy_m = NULL, "
        "photo_type = NULL WHERE status = 'failed'"
    )
    op.drop_constraint("photo_on_delivery_or_failure", "shipment_events", type_="check")
    op.drop_constraint("signature_only_on_delivery", "shipment_events", type_="check")
    op.drop_constraint("location_on_delivery_or_failure", "shipment_events", type_="check")
    op.drop_constraint("received_only_on_delivery", "shipment_events", type_="check")
    op.create_check_constraint(
        "proof_only_on_delivery",
        "shipment_events",
        "status = 'delivered' OR (received_by IS NULL AND latitude IS NULL)",
    )
    op.create_check_constraint(
        "files_only_on_delivery",
        "shipment_events",
        "status = 'delivered' OR (photo_type IS NULL AND signature_type IS NULL)",
    )
