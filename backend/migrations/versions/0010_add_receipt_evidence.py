"""add receipt confirmation and distribution evidence"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0010_add_receipt_evidence"
down_revision: Union[str, None] = "0009_add_distributions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("distributions", sa.Column("received_quantity", sa.Integer(), nullable=True))
    op.add_column("distributions", sa.Column("receipt_note", sa.Text(), nullable=True))
    op.add_column("distributions", sa.Column("receipt_confirmed_by", sa.Uuid(), nullable=True))
    op.add_column("distributions", sa.Column("receipt_confirmed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "fk_distributions_receipt_confirmed_by",
        "distributions",
        "users",
        ["receipt_confirmed_by"],
        ["id"],
        ondelete="SET NULL",
    )
    evidence_status = postgresql.ENUM(
        "pending", "approved", "rejected",
        name="evidence_review_status", create_type=False,
    )
    evidence_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "distribution_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("distribution_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("asset_id", sa.String(length=255), nullable=False),
        sa.Column("public_id", sa.String(length=255), nullable=False),
        sa.Column("secure_url", sa.String(length=1000), nullable=False),
        sa.Column("format", sa.String(length=20), nullable=False),
        sa.Column("bytes", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("review_status", evidence_status, nullable=False, server_default="pending"),
        sa.Column("review_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["distribution_id"], ["distributions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id"),
        sa.UniqueConstraint("public_id"),
    )
    op.create_index("ix_distribution_evidence_distribution_id", "distribution_evidence", ["distribution_id"], unique=False)
    op.create_index("ix_distribution_evidence_uploaded_by", "distribution_evidence", ["uploaded_by"], unique=False)
    op.create_index("ix_distribution_evidence_review_status", "distribution_evidence", ["review_status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_distribution_evidence_review_status", table_name="distribution_evidence")
    op.drop_index("ix_distribution_evidence_uploaded_by", table_name="distribution_evidence")
    op.drop_index("ix_distribution_evidence_distribution_id", table_name="distribution_evidence")
    op.drop_table("distribution_evidence")
    sa.Enum("pending", "approved", "rejected", name="evidence_review_status").drop(
        op.get_bind(), checkfirst=True
    )
    op.drop_constraint("fk_distributions_receipt_confirmed_by", "distributions", type_="foreignkey")
    op.drop_column("distributions", "receipt_confirmed_at")
    op.drop_column("distributions", "receipt_confirmed_by")
    op.drop_column("distributions", "receipt_note")
    op.drop_column("distributions", "received_quantity")
