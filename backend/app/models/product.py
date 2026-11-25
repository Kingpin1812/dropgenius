import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    Uuid,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

PRODUCT_STATUSES = ("candidate", "shortlisted", "needs_review", "approved", "rejected")


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(
            "status IN ('candidate','shortlisted','needs_review','approved','rejected')",
            name="status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="candidate", server_default=text("'candidate'")
    )
    # True after an admin override: an operator's later calculation records its
    # recommendation but does not replace the admin decision.
    decided_by_admin: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # Set only when an admin-approved "mark ready for listing" action executes; cleared by
    # any later calculation or override (the approved numbers no longer apply).
    ready_for_listing_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ready_approval_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "approvals.id", ondelete="SET NULL", name="fk_products_ready_approval_id_approvals"
        ),
        nullable=True,
    )
