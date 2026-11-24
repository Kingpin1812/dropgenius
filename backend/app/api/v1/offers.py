"""/api/v1/products/{id}/offers — supplier offers for a product.

Every role reads; admins and operators record offers.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.api.deps import DbSession, get_research_connectors, require_roles
from app.models import Product, SupplierOffer, User
from app.research.service import ResearchConnectors, _guarded
from app.schemas.offers import (
    ComparedOfferOut,
    ComparisonOut,
    ComparisonRow,
    ImportRequest,
    ImportResult,
    LeadsOut,
    OfferCreate,
    OfferOut,
)
from app.schemas.research import EvidenceOut
from app.services import catalog, offers
from app.services.audit import record_audit
from app.suppliers.compare import COMPARE_VERSION, OfferFacts, compare_offers
from app.suppliers.csv_import import parse_offer_csv

router = APIRouter(tags=["offers"])

Writer = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _product(db: DbSession, product_id: uuid.UUID) -> Product:
    product = catalog.get_product(db, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


@router.post("/products/{product_id}/offers", status_code=status.HTTP_201_CREATED)
def create_offer(
    product_id: uuid.UUID, body: OfferCreate, request: Request, db: DbSession, user: Writer
) -> OfferOut:
    """Record one supplier offer. Leave anything you don't know empty: it stays unknown."""
    product = _product(db, product_id)
    try:
        offer = offers.create_offer(
            db, product, body, source="manual", actor=user, request_id=_request_id(request)
        )
    except offers.SupplierNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier not found") from None
    db.commit()
    return OfferOut.model_validate(offer)


@router.get("/products/{product_id}/offers")
def list_offers(product_id: uuid.UUID, db: DbSession, user: Reader) -> list[OfferOut]:
    _product(db, product_id)
    return [OfferOut.model_validate(o) for o in offers.list_offers(db, product_id)]


@router.get("/products/{product_id}/comparison")
def compare(product_id: uuid.UUID, db: DbSession, user: Reader) -> ComparisonOut:
    """Offers side by side: landed cost, rank within each currency, what is missing, and
    how far each offer can be trusted. Supplier verification is read fresh every time."""
    _product(db, product_id)
    rows = offers.list_offers(db, product_id)
    by_id = {o.id: o for o in rows}
    facts = [
        OfferFacts(
            offer_id=o.id,
            unit_price=o.unit_price,
            currency=o.currency,
            shipping_cost=o.shipping_cost,
            moq=o.moq,
            delivery_min_days=o.delivery_min_days,
            delivery_max_days=o.delivery_max_days,
            return_policy=o.return_policy,
            rating=o.rating,
            source_url=o.source_url,
            supplier_verification=o.supplier.verification_status,
            expires_at=o.expires_at,
        )
        for o in rows
    ]
    compared = compare_offers(facts, now=datetime.now(UTC))
    return ComparisonOut(
        version=COMPARE_VERSION,
        currencies=sorted({o.currency for o in rows if o.currency}),
        offers=[
            ComparisonRow(
                offer=OfferOut.model_validate(by_id[c.offer_id]),
                compared=ComparedOfferOut.model_validate(c),
            )
            for c in compared
        ],
    )


@router.post("/products/{product_id}/offers/import", response_model=ImportResult)
def import_offers(
    product_id: uuid.UUID, body: ImportRequest, request: Request, db: DbSession, user: Writer
) -> ImportResult | JSONResponse:
    """Import offers from CSV. Preview first (nothing is written); a real import is all
    or nothing: any row error means 422 and no offers are saved."""
    product = _product(db, product_id)
    parsed, errors = parse_offer_csv(body.csv)
    rows = len(parsed) if not errors else 0
    if body.preview:
        return ImportResult(rows=rows, created=0, errors=errors, preview=parsed)
    if errors:
        result = ImportResult(rows=0, created=0, errors=errors, preview=[])
        return JSONResponse(status_code=422, content=result.model_dump(mode="json"))

    request_id = _request_id(request)
    for data in parsed:
        try:
            offers.create_offer(
                db, product, data, source="csv", actor=user, request_id=request_id, audit=False
            )
        except offers.SupplierNotFound:  # CSV rows name suppliers; ids are never used
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier not found") from None
    record_audit(
        db,
        action="offer.imported",
        actor_user_id=user.id,
        request_id=request_id,
        entity_type="product",
        entity_id=str(product.id),
        details={"rows": len(parsed)},
    )
    db.commit()
    return ImportResult(rows=len(parsed), created=len(parsed), errors=[], preview=[])


@router.post("/offers/{offer_id}/prefer")
def prefer(offer_id: uuid.UUID, request: Request, db: DbSession, user: Writer) -> OfferOut:
    """Mark this offer as the product's preferred one (any earlier choice is cleared).
    Nothing is ordered or paid: this is a note for the next steps."""
    offer = db.get(SupplierOffer, offer_id)
    if offer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offer not found")
    offers.prefer_offer(db, offer, actor=user, request_id=_request_id(request))
    db.commit()
    db.refresh(offer)
    return OfferOut.model_validate(offer)


LEADS_LIMIT = 10


@router.get("/products/{product_id}/supplier-leads")
def supplier_leads(
    product_id: uuid.UUID,
    request: Request,
    db: DbSession,
    user: Writer,
    connectors: Annotated[ResearchConnectors, Depends(get_research_connectors)],
) -> LeadsOut:
    """Search the web (your SearXNG) for possible suppliers. Results are links to check,
    not offers: nothing is stored, and the search source's real status is passed on."""
    product = _product(db, product_id)
    settings = request.app.state.settings
    query = f"{product.name} supplier wholesale"
    search = connectors.searxng
    result = _guarded(
        search.name,
        lambda: search.search(query, geo=settings.research_default_geo, limit=LEADS_LIMIT),
    )
    return LeadsOut(
        status=result.status,
        warnings=result.warnings,
        query=query,
        leads=[EvidenceOut.model_validate(item, from_attributes=True) for item in result.items],
    )
