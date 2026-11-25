"""Pricing assumptions (append-only, versioned) and stored product validations."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Numeric, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

RECOMMENDATIONS = ("approved", "needs_review", "rejected")

Rate = Numeric(6, 4)
Money = Numeric(12, 2)


class PricingAssumptions(TimestampMixin, Base):
    """Store-wide settings. Never updated: each change is a new row; the newest is current,
    and every validation points at the row it used."""

    __tablename__ = "pricing_assumptions"
    __table_args__ = (
        CheckConstraint("tax_rate IS NULL OR tax_rate BETWEEN 0 AND 1", name="tax_rate_range"),
        CheckConstraint("duty_rate IS NULL OR duty_rate BETWEEN 0 AND 1", name="duty_rate_range"),
        CheckConstraint(
            "return_rate IS NULL OR return_rate BETWEEN 0 AND 1", name="return_rate_range"
        ),
        CheckConstraint("payment_fee_rate BETWEEN 0 AND 1", name="payment_fee_rate_range"),
        CheckConstraint("store_fee_rate BETWEEN 0 AND 1", name="store_fee_rate_range"),
        CheckConstraint("target_margin BETWEEN 0 AND 1", name="target_margin_range"),
        CheckConstraint(
            "payment_fee_fixed >= 0 AND packaging_cost >= 0 AND fulfillment_cost >= 0",
            name="money_nonneg",
        ),
        CheckConstraint(
            "ad_cost_per_order IS NULL OR ad_cost_per_order >= 0", name="ad_cost_nonneg"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    price_includes_tax: Mapped[bool] = mapped_column(Boolean, nullable=False)
    tax_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    duty_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    return_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    payment_fee_rate: Mapped[Decimal] = mapped_column(Rate, nullable=False)
    payment_fee_fixed: Mapped[Decimal] = mapped_column(Money, nullable=False)
    store_fee_rate: Mapped[Decimal] = mapped_column(Rate, nullable=False)
    packaging_cost: Mapped[Decimal] = mapped_column(Money, nullable=False)
    fulfillment_cost: Mapped[Decimal] = mapped_column(Money, nullable=False)
    ad_cost_per_order: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    target_margin: Mapped[Decimal] = mapped_column(Rate, nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class ProductValidation(TimestampMixin, Base):
    """One calculation, frozen: the inputs and results are stored as text snapshots so a
    later change of settings or offer never alters what was shown."""

    __tablename__ = "product_validations"
    __table_args__ = (
        CheckConstraint(
            "recommendation IN ('approved','needs_review','rejected')", name="recommendation_valid"
        ),
        CheckConstraint("selling_price > 0", name="selling_price_positive"),
        Index("ix_product_validations_product_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    offer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("supplier_offers.id", ondelete="RESTRICT"), nullable=False
    )
    assumptions_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("pricing_assumptions.id", ondelete="RESTRICT"), nullable=False
    )
    selling_price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    pricing_version: Mapped[str] = mapped_column(String(20), nullable=False)
    risk_version: Mapped[str] = mapped_column(String(20), nullable=False)
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    results: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    missing: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    reasons: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    recommendation: Mapped[str] = mapped_column(String(12), nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
