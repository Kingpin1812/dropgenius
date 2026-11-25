"""Pricing settings and product validation. Callers commit; writes are audited."""

import uuid
from dataclasses import fields
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PricingAssumptions, Product, ProductValidation, SupplierOffer, User
from app.schemas.validation import AssumptionsIn, DecisionIn
from app.services.audit import record_audit
from app.validation.pricing import (
    PRICING_VERSION,
    PricingInputs,
    PricingResult,
    calculate,
    not_calculated,
)
from app.validation.risk import RISK_VERSION, recommend

RESULT_FIELDS = [
    f.name
    for f in fields(PricingResult)
    if f.name not in ("missing", "unreachable", "formulas", "version")
]


class NoPreferredOffer(Exception):
    pass


class NoAssumptions(Exception):
    pass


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


def _text(value: object) -> Any:
    """Snapshot value: Decimals and datetimes as exact text, bools as bools, None kept."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def preferred_offer(db: Session, product_id: uuid.UUID) -> SupplierOffer | None:
    return db.scalars(
        select(SupplierOffer).where(
            SupplierOffer.product_id == product_id, SupplierOffer.is_preferred
        )
    ).first()


def validate_product(
    db: Session,
    product: Product,
    selling_price: Decimal,
    *,
    actor: User,
    request_id: str | None,
    now: datetime,
) -> ProductValidation:
    """Calculate (pricing-v1), recommend (risk-rules-v1), store a frozen snapshot, and set
    the product's status to the recommendation (caller commits).

    Raises NoPreferredOffer or NoAssumptions. No AI touches any number here.
    """
    offer = preferred_offer(db, product.id)
    if offer is None:
        raise NoPreferredOffer
    settings = current_assumptions(db)
    if settings is None:
        raise NoAssumptions

    inputs = PricingInputs(
        selling_price=selling_price,
        price_includes_tax=settings.price_includes_tax,
        tax_rate=settings.tax_rate,
        unit_cost=offer.unit_price,
        shipping_cost=offer.shipping_cost,
        duty_rate=settings.duty_rate,
        packaging_cost=settings.packaging_cost,
        fulfillment_cost=settings.fulfillment_cost,
        payment_fee_rate=settings.payment_fee_rate,
        payment_fee_fixed=settings.payment_fee_fixed,
        store_fee_rate=settings.store_fee_rate,
        return_rate=settings.return_rate,
        ad_cost_per_order=settings.ad_cost_per_order,
    )
    # Never mix currencies: an offer in another currency is not calculated at all.
    result = calculate(inputs) if offer.currency == settings.currency else not_calculated()
    rec = recommend(
        result,
        target_margin=settings.target_margin,
        supplier_verification=offer.supplier.verification_status,
        quoted_at=offer.quoted_at,
        expires_at=offer.expires_at,
        offer_currency=offer.currency,
        store_currency=settings.currency,
        now=now,
    )

    snapshot_inputs = {f.name: _text(getattr(inputs, f.name)) for f in fields(PricingInputs)}
    snapshot_inputs |= {
        "store_currency": settings.currency,
        "offer_currency": offer.currency,
        "target_margin": _text(settings.target_margin),
        "supplier_verification": offer.supplier.verification_status,
        "quoted_at": _text(offer.quoted_at),
        "expires_at": _text(offer.expires_at),
    }
    validation = ProductValidation(
        product_id=product.id,
        offer_id=offer.id,
        assumptions_id=settings.id,
        selling_price=selling_price,
        pricing_version=PRICING_VERSION,
        risk_version=RISK_VERSION,
        inputs=snapshot_inputs,
        results={
            **{name: _text(getattr(result, name)) for name in RESULT_FIELDS},
            "unreachable": list(result.unreachable),
        },
        missing=list(result.missing),
        reasons=list(rec.reasons),
        recommendation=rec.status,
        created_by_id=actor.id,
        created_at=now,  # wall clock: history order is unambiguous
    )
    # A newer admin decision stands against an operator's calculation; an admin's own
    # calculation replaces it.
    previous_status = product.status
    was_ready = product.ready_for_listing_at is not None
    product.ready_for_listing_at = None  # the approved numbers no longer apply
    product.ready_approval_id = None
    override_kept = product.decided_by_admin and actor.role != "admin"
    if not override_kept:
        product.status = rec.status
        product.decided_by_admin = False
    validation.inputs = {**snapshot_inputs, "override_kept": override_kept}
    db.add(validation)
    db.flush()
    db.refresh(validation)
    record_audit(
        db,
        action="product.validated",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="product",
        entity_id=str(product.id),
        details={
            "validation_id": str(validation.id),
            "offer_id": str(offer.id),
            "recommendation": rec.status,
            "previous_status": previous_status,
            "override_kept": override_kept,
            "ready_cleared": was_ready,
        },
    )
    return validation


def list_validations(db: Session, product_id: uuid.UUID) -> list[ProductValidation]:
    return list(
        db.scalars(
            select(ProductValidation)
            .where(ProductValidation.product_id == product_id)
            .order_by(ProductValidation.created_at.desc(), ProductValidation.id.desc())
        )
    )


def override_decision(
    db: Session, product: Product, decision: DecisionIn, *, actor: User, request_id: str | None
) -> Product:
    """Admin override of the product status, with a reason (caller commits). The audit
    event links the latest validation, if any, so the override can be traced back."""
    latest = db.scalars(
        select(ProductValidation.id)
        .where(ProductValidation.product_id == product.id)
        .order_by(ProductValidation.created_at.desc(), ProductValidation.id.desc())
    ).first()
    old = product.status
    was_ready = product.ready_for_listing_at is not None
    product.status = decision.status
    product.decided_by_admin = True
    product.ready_for_listing_at = None  # a new decision needs a new approval
    product.ready_approval_id = None
    db.flush()
    record_audit(
        db,
        action="product.decision_overridden",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="product",
        entity_id=str(product.id),
        details={
            "old": old,
            "new": decision.status,
            "reason": decision.reason,
            "validation_id": str(latest) if latest else None,
            "ready_cleared": was_ready,
        },
    )
    return product
