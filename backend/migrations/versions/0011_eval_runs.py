"""evaluation runs (Phase 9)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "eval_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agent", sa.String(40), nullable=False),
        sa.Column("dataset_version", sa.String(10), nullable=False),
        sa.Column("dataset_sha256", sa.String(64), nullable=False),
        sa.Column("prompt_version", sa.String(20), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("mode", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("error", sa.String(300), nullable=True),
        sa.Column("metrics", postgresql.JSONB(), nullable=False),
        sa.Column("comparison", postgresql.JSONB(), nullable=True),
        sa.Column("blocking", sa.Boolean(), nullable=True),
        sa.Column("case_count", sa.Integer(), nullable=False),
        sa.Column("failed_cases", postgresql.JSONB(), nullable=False),
        sa.Column("report", postgresql.JSONB(), nullable=True),
        sa.Column("executor_id", sa.String(64), nullable=True),
        sa.Column(
            "created_by_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "agent IN ('product_extraction','trend_candidates','marketing_copy')",
            name="agent_valid",
        ),
        sa.CheckConstraint("mode IN ('live','replay')", name="mode_valid"),
        sa.CheckConstraint("status IN ('running','completed','failed')", name="status_valid"),
    )
    op.create_index("ix_eval_runs_agent_created_at", "eval_runs", ["agent", "created_at"])


def downgrade() -> None:
    op.drop_table("eval_runs")
