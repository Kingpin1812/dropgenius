import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


def _now() -> datetime:
    return datetime.now(UTC)


class EvalRun(TimestampMixin, Base):
    """One evaluation run of an agent against a dataset version (Phase 9). It never touches
    products, stores or workflows; the full report is kept here as JSON."""

    __tablename__ = "eval_runs"
    __table_args__ = (
        CheckConstraint(
            "agent IN ('product_extraction','trend_candidates','marketing_copy')",
            name="agent_valid",
        ),
        CheckConstraint("mode IN ('live','replay')", name="mode_valid"),
        CheckConstraint("status IN ('running','completed','failed')", name="status_valid"),
        Index("ix_eval_runs_agent_created_at", "agent", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    agent: Mapped[str] = mapped_column(String(40), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(10), nullable=False)
    dataset_sha256: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    model: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    mode: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="running")
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    comparison: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    blocking: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    case_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_cases: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    executor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
