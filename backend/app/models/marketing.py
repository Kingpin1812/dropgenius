import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

MARKETING_CHANNELS = ("product_copy", "social", "email", "ad")


def _now() -> datetime:
    return datetime.now(UTC)


class MarketingDraft(TimestampMixin, Base):
    """One version of the marketing copy for one product and channel. Never posted anywhere.
    An edit or a regeneration adds a new version; old versions are kept read-only."""

    __tablename__ = "marketing_drafts"
    __table_args__ = (
        CheckConstraint("channel IN ('product_copy','social','email','ad')", name="channel_valid"),
        CheckConstraint("status IN ('draft','approved','rejected')", name="status_valid"),
        CheckConstraint("source IN ('ai','manual')", name="source_valid"),
        UniqueConstraint("product_id", "channel", "version", name="uq_marketing_drafts_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    key_facts: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    findings: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False, default=list)
    rules_version: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="draft")
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
