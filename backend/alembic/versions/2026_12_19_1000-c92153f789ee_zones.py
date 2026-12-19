"""zones: districts grouped under the courier who usually covers them

Revision ID: c92153f789ee
Revises: 8a1f3c5e7b20
Create Date: 2026-12-19 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c92153f789ee"
down_revision: str | Sequence[str] | None = "8a1f3c5e7b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "zones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "country_code",
            sa.Enum(
                "AR", "US", "ES", name="countrycode", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("courier_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["courier_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("country_code", "name", name="uq_zones_country_name"),
    )
    op.create_table(
        "zone_districts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("zone_id", sa.Integer(), nullable=False),
        sa.Column(
            "country_code",
            sa.Enum(
                "AR", "US", "ES", name="countrycode", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("country_code", "key", name="uq_zone_districts_country_key"),
    )
    op.create_index(op.f("ix_zone_districts_zone_id"), "zone_districts", ["zone_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_zone_districts_zone_id"), table_name="zone_districts")
    op.drop_table("zone_districts")
    op.drop_table("zones")
