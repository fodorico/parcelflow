"""couriers' shifts, and what an hour and a kilometer of a courier cost

Revision ID: 7b63f18a12dc
Revises: c92153f789ee
Create Date: 2026-12-19 11:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7b63f18a12dc"
down_revision: str | Sequence[str] | None = "c92153f789ee"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "shifts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("courier_id", sa.Integer(), nullable=False),
        sa.Column(
            "country_code",
            sa.Enum(
                "AR", "US", "ES", name="countrycode", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("start_km", sa.Integer(), nullable=True),
        sa.Column("end_km", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "end_km IS NULL OR start_km IS NULL OR end_km >= start_km", name="km_forward"
        ),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ends_after_start"),
        sa.ForeignKeyConstraint(["courier_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_shifts_courier_started", "shifts", ["courier_id", "started_at"], unique=False
    )
    op.create_index(
        "uq_shifts_one_open_per_courier",
        "shifts",
        ["courier_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.add_column("users", sa.Column("cost_per_hour_minor", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("cost_per_km_minor", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "cost_per_hour_positive", "users", "cost_per_hour_minor IS NULL OR cost_per_hour_minor >= 0"
    )
    op.create_check_constraint(
        "cost_per_km_positive", "users", "cost_per_km_minor IS NULL OR cost_per_km_minor >= 0"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("cost_per_km_positive", "users", type_="check")
    op.drop_constraint("cost_per_hour_positive", "users", type_="check")
    op.drop_column("users", "cost_per_km_minor")
    op.drop_column("users", "cost_per_hour_minor")
    op.drop_index(
        "uq_shifts_one_open_per_courier",
        table_name="shifts",
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.drop_index("ix_shifts_courier_started", table_name="shifts")
    op.drop_table("shifts")
