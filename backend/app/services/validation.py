"""Pricing settings and product validation. Callers commit; writes are audited."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PricingAssumptions, User
from app.schemas.validation import AssumptionsIn
from app.services.audit import record_audit


def current_assumptions(db: Session) -> PricingAssumptions | None:
    return db.scalars(
        select(PricingAssumptions).order_by(
            PricingAssumptions.created_at.desc(), PricingAssumptions.id.desc()
        )
    ).first()


def save_assumptions(
    db: Session, data: AssumptionsIn, *, actor: User, request_id: str | None
) -> PricingAssumptions:
    """Insert a new version (the previous ones stay, so old validations stay explainable)."""
    # Wall-clock time (not the transaction's now()), so "newest" is unambiguous even when
    # two versions are saved inside one transaction.
    row = PricingAssumptions(
        **data.model_dump(), created_by_id=actor.id, created_at=datetime.now(UTC)
    )
    db.add(row)
    db.flush()
    db.refresh(row)
    record_audit(
        db,
        action="pricing.assumptions_changed",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="pricing_assumptions",
        entity_id=str(row.id),
    )
    return row
