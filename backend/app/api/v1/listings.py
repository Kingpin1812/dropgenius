"""/api/v1/products/{id}/listing: the draft of how a product will look in the store."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import DbSession, require_roles
from app.models import Listing, Product, User
from app.schemas.listings import ListingIn, ListingOut, ListingView
from app.services import catalog, listings

router = APIRouter(tags=["listings"])

Writer = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _product(db: DbSession, product_id: uuid.UUID) -> Product:
    product = catalog.get_product(db, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


def listing_out(listing: Listing, request: Request) -> ListingOut:
    out = ListingOut.model_validate(listing)
    if listing.store_product_id:
        base = request.app.state.settings.dropshop_web_url.rstrip("/")
        out = out.model_copy(
            update={"store_url": f"{base}/admin/products/{listing.store_product_id}"}
        )
    return out


@router.get("/products/{product_id}/listing")
def get_listing(
    product_id: uuid.UUID, request: Request, db: DbSession, user: Reader
) -> ListingView:
    product = _product(db, product_id)
    listing = listings.get_listing(db, product)
    if listing is not None:
        return ListingView(listing=listing_out(listing, request), suggestion=None)
    return ListingView(listing=None, suggestion=listings.suggestion(db, product))


@router.put("/products/{product_id}/listing")
def save_listing(
    product_id: uuid.UUID, body: ListingIn, request: Request, db: DbSession, user: Writer
) -> ListingOut:
    product = _product(db, product_id)
    try:
        listing = listings.save_draft(
            db, product, body, actor=user, request_id=_request_id(request)
        )
    except listings.ListingLocked:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This listing is waiting for approval or already in the shop"
        ) from None
    except listings.SkuTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, "Another listing uses this SKU") from None
    db.commit()
    return listing_out(listing, request)
