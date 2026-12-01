"""Marketing drafts: facts, checked versions, review. Callers commit. Nothing is posted."""

from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.guardrails.marketing import RULES_VERSION, Facts, blocking, check_draft
from app.models import Listing, MarketingDraft, Product, ProductValidation, User
from app.schemas.marketing import LIMITS
from app.services.audit import record_audit


class Blocked(Exception):
    pass


class NotLatest(Exception):
    pass


class AlreadyReviewed(Exception):
    pass


class FactsChanged(Blocked):
    """Re-checked at approval against today's facts and rules: it now has a block finding."""


def facts_for(db: Session, product: Product, key_facts: list[str]) -> Facts:
    """What copy may rely on: the listing if there is one (else the product and its latest
    calculated price), plus the operator's key facts (the only evidence for a claim)."""
    listing = db.scalars(select(Listing).where(Listing.product_id == product.id)).first()
    price: Decimal | None
    if listing is not None:
        parts = [listing.title, listing.description]
        price = listing.price
    else:
        parts = [product.name, product.description or ""]
        price = db.scalars(
            select(ProductValidation.selling_price)
            .where(ProductValidation.product_id == product.id)
            .order_by(ProductValidation.created_at.desc(), ProductValidation.id.desc())
        ).first()
    return Facts(
        text="\n".join([*parts, *key_facts]),
        price=price,
        currency="INR",
        key_facts="\n".join(key_facts),
    )


def is_blocked(draft: MarketingDraft) -> bool:
    return any(f.get("severity") == "block" for f in draft.findings)


def save_version(
    db: Session,
    product: Product,
    channel: str,
    content: dict[str, Any],
    key_facts: list[str],
    *,
    source: Literal["ai", "manual"],
    actor: User,
    request_id: str | None,
    model: str | None = None,
    prompt_version: str | None = None,
) -> MarketingDraft:
    # Lock the product so two saves at once cannot pick the same version number.
    db.execute(select(Product.id).where(Product.id == product.id).with_for_update())
    facts = facts_for(db, product, key_facts)
    findings = check_draft(content, facts, LIMITS[channel])
    latest = db.scalar(
        select(func.max(MarketingDraft.version)).where(
            MarketingDraft.product_id == product.id, MarketingDraft.channel == channel
        )
    )
    draft = MarketingDraft(
        product_id=product.id,
        channel=channel,
        version=(latest or 0) + 1,
        content=content,
        key_facts=key_facts,
        findings=[asdict(f) for f in findings],
        rules_version=RULES_VERSION,
        source=source,
        model=model,
        prompt_version=prompt_version,
        status="draft",
        created_by_id=actor.id,
    )
    db.add(draft)
    db.flush()
    record_audit(
        db,
        action="marketing.draft_saved",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="product",
        entity_id=str(product.id),
        details={
            "draft_id": str(draft.id),
            "channel": channel,
            "version": draft.version,
            "source": source,
            "blocked": blocking(findings),
        },
    )
    return draft


def latest_by_channel(db: Session, product: Product) -> dict[str, MarketingDraft]:
    rows = db.scalars(
        select(MarketingDraft)
        .where(MarketingDraft.product_id == product.id)
        .order_by(MarketingDraft.channel, MarketingDraft.version.desc())
    )
    latest: dict[str, MarketingDraft] = {}
    for row in rows:
        latest.setdefault(row.channel, row)
    return latest


def history(db: Session, product: Product, channel: str) -> list[MarketingDraft]:
    return list(
        db.scalars(
            select(MarketingDraft)
            .where(MarketingDraft.product_id == product.id, MarketingDraft.channel == channel)
            .order_by(MarketingDraft.version.desc())
        )
    )


def review(
    db: Session,
    draft: MarketingDraft,
    decision: Literal["approve", "reject"],
    reason: str,
    *,
    actor: User,
    request_id: str | None,
) -> MarketingDraft:
    """Admin review of the latest version. Approval first re-checks the version against
    today's facts and rules. When that changes the findings they are saved on the version
    (the caller commits), and `FactsChanged` is raised if it now blocks."""
    db.execute(
        select(MarketingDraft)
        .where(MarketingDraft.id == draft.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    if draft.status != "draft":
        raise AlreadyReviewed
    newest = db.scalar(
        select(func.max(MarketingDraft.version)).where(
            MarketingDraft.product_id == draft.product_id, MarketingDraft.channel == draft.channel
        )
    )
    if newest != draft.version:
        raise NotLatest
    if decision == "approve":
        if is_blocked(draft):
            raise Blocked
        product = db.get(Product, draft.product_id)
        if product is None:
            raise Blocked
        facts = facts_for(db, product, list(draft.key_facts))
        fresh = [asdict(f) for f in check_draft(draft.content, facts, LIMITS[draft.channel])]
        if fresh != draft.findings or draft.rules_version != RULES_VERSION:
            draft.findings, draft.rules_version = fresh, RULES_VERSION
            db.flush()
            if is_blocked(draft):
                raise FactsChanged
    draft.status = "approved" if decision == "approve" else "rejected"
    draft.reviewed_by_id, draft.reviewed_at, draft.review_reason = (
        actor.id,
        datetime.now(UTC),
        reason,
    )
    db.flush()
    record_audit(
        db,
        action="marketing.draft_reviewed",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="product",
        entity_id=str(draft.product_id),
        details={
            "draft_id": str(draft.id),
            "channel": draft.channel,
            "version": draft.version,
            "decision": draft.status,
            "reason": reason,
        },
    )
    return draft
