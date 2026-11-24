"""pricing assumptions and product validations

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "pricing_assumptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("price_includes_tax", sa.Boolean(), nullable=False),
        sa.Column("tax_rate", sa.Numeric(6, 4), nullable=True),
        sa.Column("duty_rate", sa.Numeric(6, 4), nullable=True),
        sa.Column("return_rate", sa.Numeric(6, 4), nullable=True),
        sa.Column("payment_fee_rate", sa.Numeric(6, 4), nullable=False),
        sa.Column("payment_fee_fixed", sa.Numeric(12, 2), nullable=False),
        sa.Column("store_fee_rate", sa.Numeric(6, 4), nullable=False),
        sa.Column("packaging_cost", sa.Numeric(12, 2), nullable=False),
        sa.Column("fulfillment_cost", sa.Numeric(12, 2), nullable=False),
        sa.Column("ad_cost_per_order", sa.Numeric(12, 2), nullable=True),
        sa.Column("target_margin", sa.Numeric(6, 4), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pricing_assumptions")),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_pricing_assumptions_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "tax_rate IS NULL OR tax_rate BETWEEN 0 AND 1",
            name=op.f("ck_pricing_assumptions_tax_rate_range"),
        ),
        sa.CheckConstraint(
            "duty_rate IS NULL OR duty_rate BETWEEN 0 AND 1",
            name=op.f("ck_pricing_assumptions_duty_rate_range"),
        ),
        sa.CheckConstraint(
            "return_rate IS NULL OR return_rate BETWEEN 0 AND 1",
            name=op.f("ck_pricing_assumptions_return_rate_range"),
        ),
        sa.CheckConstraint(
            "payment_fee_rate BETWEEN 0 AND 1",
            name=op.f("ck_pricing_assumptions_payment_fee_rate_range"),
        ),
        sa.CheckConstraint(
            "store_fee_rate BETWEEN 0 AND 1",
            name=op.f("ck_pricing_assumptions_store_fee_rate_range"),
        ),
        sa.CheckConstraint(
            "target_margin BETWEEN 0 AND 1",
            name=op.f("ck_pricing_assumptions_target_margin_range"),
        ),
        sa.CheckConstraint(
            "payment_fee_fixed >= 0 AND packaging_cost >= 0 AND fulfillment_cost >= 0",
            name=op.f("ck_pricing_assumptions_money_nonneg"),
        ),
        sa.CheckConstraint(
            "ad_cost_per_order IS NULL OR ad_cost_per_order >= 0",
            name=op.f("ck_pricing_assumptions_ad_cost_nonneg"),
        ),
    )
    op.create_table(
        "product_validations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("offer_id", sa.Uuid(), nullable=False),
        sa.Column("assumptions_id", sa.Uuid(), nullable=False),
        sa.Column("selling_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("pricing_version", sa.String(length=20), nullable=False),
        sa.Column("risk_version", sa.String(length=20), nullable=False),
        sa.Column("inputs", postgresql.JSONB(), nullable=False),
        sa.Column("results", postgresql.JSONB(), nullable=False),
        sa.Column("missing", postgresql.JSONB(), nullable=False),
        sa.Column("reasons", postgresql.JSONB(), nullable=False),
        sa.Column("recommendation", sa.String(length=12), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_validations")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_product_validations_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["offer_id"],
            ["supplier_offers.id"],
            name=op.f("fk_product_validations_offer_id_supplier_offers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["assumptions_id"],
            ["pricing_assumptions.id"],
            name=op.f("fk_product_validations_assumptions_id_pricing_assumptions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_product_validations_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "recommendation IN ('approved','needs_review','rejected')",
            name=op.f("ck_product_validations_recommendation_valid"),
        ),
        sa.CheckConstraint(
            "selling_price > 0", name=op.f("ck_product_validations_selling_price_positive")
        ),
    )
    op.create_index("ix_product_validations_product_id", "product_validations", ["product_id"])


def downgrade() -> None:
    op.drop_index("ix_product_validations_product_id", table_name="product_validations")
    op.drop_table("product_validations")
    op.drop_table("pricing_assumptions")
