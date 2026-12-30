"""add phase 1 school, need, and donation metadata"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0013_add_phase1_exchange_metadata"
down_revision: Union[str, None] = "0012_add_ai_request_metrics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("schools", sa.Column("udise_code", sa.String(length=32), nullable=True))
    op.add_column("schools", sa.Column("management_type", sa.String(length=80), nullable=True))
    op.add_column("schools", sa.Column("district", sa.String(length=100), nullable=True))
    op.add_column("schools", sa.Column("block", sa.String(length=100), nullable=True))
    op.add_column("schools", sa.Column("aggregate_enrollment", sa.Integer(), nullable=True))
    op.add_column("schools", sa.Column("aggregate_girls_enrollment", sa.Integer(), nullable=True))

    for table in ("school_needs", "donations"):
        op.add_column(table, sa.Column("board", sa.String(length=80), nullable=True))
        op.add_column(table, sa.Column("language", sa.String(length=60), nullable=True))
        op.add_column(table, sa.Column("education_level", sa.String(length=60), nullable=True))
        op.add_column(table, sa.Column("size_spec", sa.String(length=60), nullable=True))

    op.add_column("school_needs", sa.Column("required_by", sa.DateTime(timezone=True), nullable=True))
    op.add_column("donations", sa.Column("available_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("donations", "available_until")
    op.drop_column("school_needs", "required_by")

    for table in ("donations", "school_needs"):
        op.drop_column(table, "size_spec")
        op.drop_column(table, "education_level")
        op.drop_column(table, "language")
        op.drop_column(table, "board")

    op.drop_column("schools", "aggregate_girls_enrollment")
    op.drop_column("schools", "aggregate_enrollment")
    op.drop_column("schools", "block")
    op.drop_column("schools", "district")
    op.drop_column("schools", "management_type")
    op.drop_column("schools", "udise_code")
