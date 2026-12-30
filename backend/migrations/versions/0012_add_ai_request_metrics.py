"""add ai_request_metrics table"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0012_add_ai_request_metrics"
down_revision: Union[str, None] = "0011_add_middleware_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_request_metrics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("operation", sa.String(length=80), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_request_metrics_provider", "ai_request_metrics", ["provider"])
    op.create_index("ix_ai_request_metrics_operation", "ai_request_metrics", ["operation"])
    op.create_index("ix_ai_request_metrics_created_at", "ai_request_metrics", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_ai_request_metrics_created_at", table_name="ai_request_metrics")
    op.drop_index("ix_ai_request_metrics_operation", table_name="ai_request_metrics")
    op.drop_index("ix_ai_request_metrics_provider", table_name="ai_request_metrics")
    op.drop_table("ai_request_metrics")
