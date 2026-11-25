"""ready for listing (set only by an executed approval) and workflow executor

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "products", sa.Column("ready_for_listing_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("products", sa.Column("ready_approval_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_products_ready_approval_id_approvals",
        "products",
        "approvals",
        ["ready_approval_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("workflow_runs", sa.Column("executor_id", sa.String(32), nullable=True))


def downgrade() -> None:
    op.drop_column("workflow_runs", "executor_id")
    op.drop_constraint("fk_products_ready_approval_id_approvals", "products", type_="foreignkey")
    op.drop_column("products", "ready_approval_id")
    op.drop_column("products", "ready_for_listing_at")
