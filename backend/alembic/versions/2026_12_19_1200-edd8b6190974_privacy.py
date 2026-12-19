"""privacy: how long recipients' details are kept after a delivery

Revision ID: edd8b6190974
Revises: 7b63f18a12dc
Create Date: 2026-12-19 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "edd8b6190974"
down_revision: str | Sequence[str] | None = "7b63f18a12dc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "privacy_settings",
        sa.Column(
            "country_code",
            sa.Enum(
                "AR", "US", "ES", name="countrycode", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column("retention_days", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "retention_days IS NULL OR retention_days BETWEEN 1 AND 3650", name="retention_range"
        ),
        sa.PrimaryKeyConstraint("country_code"),
    )
    op.add_column(
        "shipments", sa.Column("personal_data_erased_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("shipments", "personal_data_erased_at")
    op.drop_table("privacy_settings")
