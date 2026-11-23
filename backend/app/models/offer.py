"""A supplier's offer for one of our products. Unknown values stay NULL, never guessed."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Uuid,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.supplier import Supplier

OFFER_SOURCES = ("manual", "csv")


class SupplierOffer(TimestampMixin, Base):
    __tablename__ = "supplier_offers"
    __table_args__ = (
        CheckConstraint("source IN ('manual','csv')", name="source_valid"),
        CheckConstraint("unit_price IS NULL OR unit_price >= 0", name="unit_price_nonneg"),
        CheckConstraint("shipping_cost IS NULL OR shipping_cost >= 0", name="shipping_nonneg"),
        # One currency per offer: any amount needs it.
        CheckConstraint(
            "currency IS NOT NULL OR (unit_price IS NULL AND shipping_cost IS NULL)",
            name="currency_with_money",
        ),
        CheckConstraint("moq IS NULL OR moq >= 1", name="moq_positive"),
        CheckConstraint(
            "delivery_min_days IS NULL OR delivery_min_days BETWEEN 0 AND 365",
            name="delivery_min_range",
        ),
        CheckConstraint(
            "delivery_max_days IS NULL OR delivery_max_days BETWEEN 0 AND 365",
            name="delivery_max_range",
        ),
        CheckConstraint(
            "delivery_min_days IS NULL OR delivery_max_days IS NULL "
            "OR delivery_min_days <= delivery_max_days",
            name="delivery_order",
        ),
        CheckConstraint("rating IS NULL OR rating BETWEEN 0 AND 5", name="rating_range"),
        CheckConstraint("rating_count IS NULL OR rating_count >= 0", name="rating_count_nonneg"),
        Index("ix_supplier_offers_product_id", "product_id"),
        # At most one preferred offer per product.
        Index(
            "uq_offer_preferred_per_product",
            "product_id",
            unique=True,
            postgresql_where=text("is_preferred"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    product_match: Mapped[str] = mapped_column(String(300), nullable=False)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    moq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shipping_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    shipping_destination: Mapped[str | None] = mapped_column(String(2), nullable=True)
    delivery_min_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    delivery_max_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    return_policy: Mapped[str | None] = mapped_column(String(500), nullable=True)
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    rating_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    quoted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_preferred: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    supplier: Mapped[Supplier] = relationship(lazy="joined")
