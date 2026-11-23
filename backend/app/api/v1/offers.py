"""/api/v1/products/{id}/offers — supplier offers for a product.

Every role reads; admins and operators record offers.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import DbSession, require_roles
from app.models import Product, User
from app.schemas.offers import (
    ComparedOfferOut,
    ComparisonOut,
    ComparisonRow,
    OfferCreate,
    OfferOut,
)
from app.services import catalog, offers
from app.suppliers.compare import COMPARE_VERSION, OfferFacts, compare_offers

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
        )
        for o in rows
    ]
    compared = compare_offers(facts)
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
