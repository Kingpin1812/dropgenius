"""/api/v1/.../marketing: versioned marketing drafts, checked by content rules and reviewed by
an admin. Drafts only: nothing is ever posted from here."""

import threading
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError

from app.agents.marketing_copy import PROMPT_VERSION, generate_drafts
from app.api.deps import DbSession, get_llm_provider, require_roles
from app.api.v1.ai import raise_llm_http
from app.llm.errors import LLMError
from app.llm.provider import LLMProvider
from app.models import MarketingDraft, Product, User
from app.schemas.marketing import (
    CHANNEL_MODELS,
    Channel,
    DraftIn,
    DraftOut,
    GenerateIn,
    GenerateOut,
    MarketingView,
    ReviewIn,
)
from app.services import catalog, marketing

router = APIRouter(tags=["marketing"])

Admin = Annotated[User, Depends(require_roles("admin"))]
Writer = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _product(db: DbSession, product_id: uuid.UUID) -> Product:
    product = catalog.get_product(db, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


def draft_out(draft: MarketingDraft) -> DraftOut:
    return DraftOut.model_validate(draft).model_copy(
        update={"blocked": marketing.is_blocked(draft)}
    )


@router.get("/products/{product_id}/marketing")
def get_marketing(product_id: uuid.UUID, db: DbSession, user: Reader) -> MarketingView:
    product = _product(db, product_id)
    latest = marketing.latest_by_channel(db, product)
    return MarketingView(drafts={c: draft_out(d) for c, d in latest.items()})


@router.get("/products/{product_id}/marketing/{channel}/history")
def get_history(
    product_id: uuid.UUID, channel: Channel, db: DbSession, user: Reader
) -> list[DraftOut]:
    return [draft_out(d) for d in marketing.history(db, _product(db, product_id), channel)]


@router.post("/products/{product_id}/marketing/drafts", status_code=status.HTTP_201_CREATED)
def save_draft(
    product_id: uuid.UUID, body: DraftIn, request: Request, db: DbSession, user: Writer
) -> DraftOut:
    product = _product(db, product_id)
    try:
        content = CHANNEL_MODELS[body.channel].model_validate(body.content).model_dump()
    except ValidationError as exc:
        errors = [
            {"type": e["type"], "loc": ["content", *e["loc"]], "msg": e["msg"]}
            for e in exc.errors()
        ]
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, errors) from None
    draft = marketing.save_version(
        db,
        product,
        body.channel,
        content,
        body.key_facts,
        source="manual",
        actor=user,
        request_id=_request_id(request),
    )
    db.commit()
    return draft_out(draft)


@router.post("/marketing/drafts/{draft_id}/review")
def review_draft(
    draft_id: uuid.UUID, body: ReviewIn, request: Request, db: DbSession, user: Admin
) -> DraftOut:
    draft = db.get(MarketingDraft, draft_id)
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    try:
        marketing.review(
            db, draft, body.decision, body.reason, actor=user, request_id=_request_id(request)
        )
    except marketing.AlreadyReviewed:
        raise HTTPException(status.HTTP_409_CONFLICT, "This draft was already reviewed") from None
    except marketing.FactsChanged:
        db.commit()  # keep the refreshed findings so the card shows what to fix
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The product facts or the content rules changed: this version now has problems to fix",
        ) from None
    except marketing.NotLatest:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only the latest version can be reviewed"
        ) from None
    except marketing.Blocked:
        raise HTTPException(status.HTTP_409_CONFLICT, "Fix the blocked findings first") from None
    db.commit()
    return draft_out(draft)


_locks: dict[uuid.UUID, threading.Lock] = {}
_locks_guard = threading.Lock()


def generation_lock(product_id: uuid.UUID) -> threading.Lock:
    """One AI generation at a time per product (in this process)."""
    with _locks_guard:
        return _locks.setdefault(product_id, threading.Lock())


@router.post("/products/{product_id}/marketing/generate")
def generate_marketing(
    product_id: uuid.UUID,
    body: GenerateIn,
    request: Request,
    db: DbSession,
    user: Writer,
    provider: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> GenerateOut:
    """Ask the local AI model for drafts (one per channel). Each is checked by the content
    rules and saved as a new draft version. Nothing is posted. Can take a minute on a CPU."""
    settings = request.app.state.settings
    if not settings.agents_enabled:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "AI features are disabled (AGENTS_ENABLED=false)"
        )
    product = _product(db, product_id)
    lock = generation_lock(product.id)
    if not lock.acquire(blocking=False):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A draft is already being written for this product"
        )
    try:
        facts = marketing.facts_for(db, product, body.key_facts)
        user_id = str(user.id)
        # End the read transaction (nothing is pending): the model calls can take minutes and
        # must not hold a pooled connection idle in a transaction. Objects reload when used.
        db.commit()
        try:
            results = generate_drafts(
                product_facts=facts.text,
                price=f"{facts.price:.2f}" if facts.price is not None else None,
                currency=facts.currency,
                channels=list(body.channels),
                tone=body.tone,
                provider=provider,
                tracing=request.app.state.tracing,
                settings=settings,
                user_id=user_id,
                request_id=_request_id(request),
            )
        except LLMError as exc:
            raise_llm_http(exc, provider.model)
        drafts: dict[str, DraftOut] = {}
        failed: dict[str, str] = {}
        for channel, result in results.items():
            if result.content is None:
                failed[channel] = result.error or "Failed"
                continue
            draft = marketing.save_version(
                db,
                product,
                channel,
                result.content,
                body.key_facts,
                source="ai",
                actor=user,
                request_id=_request_id(request),
                model=provider.model,
                prompt_version=PROMPT_VERSION,
            )
            drafts[channel] = draft_out(draft)
        db.commit()
        return GenerateOut(drafts=drafts, failed=failed)
    finally:
        lock.release()
