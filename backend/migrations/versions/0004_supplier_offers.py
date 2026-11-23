"""supplier offers

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "supplier_offers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=10), nullable=False),
        sa.Column("product_match", sa.String(length=300), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("moq", sa.Integer(), nullable=True),
        sa.Column("shipping_cost", sa.Numeric(12, 2), nullable=True),
        sa.Column("shipping_destination", sa.String(length=2), nullable=True),
        sa.Column("delivery_min_days", sa.Integer(), nullable=True),
        sa.Column("delivery_max_days", sa.Integer(), nullable=True),
        sa.Column("return_policy", sa.String(length=500), nullable=True),
        sa.Column("rating", sa.Numeric(3, 2), nullable=True),
        sa.Column("rating_count", sa.Integer(), nullable=True),
        sa.Column("source_url", sa.String(length=1000), nullable=True),
        sa.Column("quoted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column("is_preferred", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_offers")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_supplier_offers_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_supplier_offers_supplier_id_suppliers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_supplier_offers_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "source IN ('manual','csv')", name=op.f("ck_supplier_offers_source_valid")
        ),
        sa.CheckConstraint(
            "unit_price IS NULL OR unit_price >= 0",
            name=op.f("ck_supplier_offers_unit_price_nonneg"),
        ),
        sa.CheckConstraint(
            "shipping_cost IS NULL OR shipping_cost >= 0",
            name=op.f("ck_supplier_offers_shipping_nonneg"),
        ),
        sa.CheckConstraint(
            "currency IS NOT NULL OR (unit_price IS NULL AND shipping_cost IS NULL)",
            name=op.f("ck_supplier_offers_currency_with_money"),
        ),
        sa.CheckConstraint("moq IS NULL OR moq >= 1", name=op.f("ck_supplier_offers_moq_positive")),
        sa.CheckConstraint(
            "delivery_min_days IS NULL OR delivery_min_days BETWEEN 0 AND 365",
            name=op.f("ck_supplier_offers_delivery_min_range"),
        ),
        sa.CheckConstraint(
            "delivery_max_days IS NULL OR delivery_max_days BETWEEN 0 AND 365",
            name=op.f("ck_supplier_offers_delivery_max_range"),
        ),
        sa.CheckConstraint(
            "delivery_min_days IS NULL OR delivery_max_days IS NULL "
            "OR delivery_min_days <= delivery_max_days",
            name=op.f("ck_supplier_offers_delivery_order"),
        ),
        sa.CheckConstraint(
            "rating IS NULL OR rating BETWEEN 0 AND 5", name=op.f("ck_supplier_offers_rating_range")
        ),
        sa.CheckConstraint(
            "rating_count IS NULL OR rating_count >= 0",
            name=op.f("ck_supplier_offers_rating_count_nonneg"),
        ),
    )
    op.create_index("ix_supplier_offers_product_id", "supplier_offers", ["product_id"])
    op.create_index(
        "uq_offer_preferred_per_product",
        "supplier_offers",
        ["product_id"],
        unique=True,
        postgresql_where=sa.text("is_preferred"),
    )


def downgrade() -> None:
    op.drop_index("uq_offer_preferred_per_product", table_name="supplier_offers")
    op.drop_index("ix_supplier_offers_product_id", table_name="supplier_offers")
    op.drop_table("supplier_offers")
