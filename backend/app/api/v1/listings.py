"""/api/v1/products/{id}/listing: the draft of how a product will look in the store."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import select

from app.api.deps import (
    DbSession,
    get_checkpointer,
    get_research_connectors,
    get_session_scope,
    get_store,
    require_roles,
)
from app.api.v1.workflows import continue_run
from app.models import Listing, Product, User, WorkflowRun
from app.research.service import ResearchConnectors, SessionScope
from app.schemas.listings import ListingIn, ListingOut, ListingView
from app.schemas.workflows import WorkflowRunOut
from app.services import catalog, listings
from app.workflows.listing import KIND
from app.workflows.runner import recover_orphaned_runs

router = APIRouter(tags=["listings"])

Writer = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]
Scope = Annotated[SessionScope, Depends(get_session_scope)]
Connectors = Annotated[ResearchConnectors, Depends(get_research_connectors)]
Checkpointer = Annotated[Any, Depends(get_checkpointer)]
Store = Annotated[Any, Depends(get_store)]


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


def _release(db: DbSession, product: Product, request: Request) -> None:
    recover_orphaned_runs(db, product.id, boot_id=request.app.state.boot_id)
    listings.release_if_stuck(db, product)
    db.commit()


@router.get("/products/{product_id}/listing")
def get_listing(
    product_id: uuid.UUID, request: Request, db: DbSession, user: Reader
) -> ListingView:
    product = _product(db, product_id)
    _release(db, product, request)
    listing = listings.get_listing(db, product)
    if listing is not None:
        return ListingView(listing=listing_out(listing, request), suggestion=None)
    return ListingView(listing=None, suggestion=listings.suggestion(db, product))


@router.put("/products/{product_id}/listing")
def save_listing(
    product_id: uuid.UUID, body: ListingIn, request: Request, db: DbSession, user: Writer
) -> ListingOut:
    product = _product(db, product_id)
    _release(db, product, request)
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


@router.post("/products/{product_id}/listing/publish", status_code=status.HTTP_202_ACCEPTED)
def publish_listing(
    product_id: uuid.UUID,
    request: Request,
    background: BackgroundTasks,
    db: DbSession,
    user: Writer,
    scope: Scope,
    connectors: Connectors,
    checkpointer: Checkpointer,
    store: Store,
) -> WorkflowRunOut:
    """Ask an admin to approve sending this listing to DropShop (as a draft there).
    Nothing is sent until the exact listing is approved; with writes off it is a dry run."""
    product = _product(db, product_id)
    # Lock the product row so two requests cannot both start a run.
    db.execute(select(Product.id).where(Product.id == product.id).with_for_update())
    recover_orphaned_runs(db, product.id, boot_id=request.app.state.boot_id)
    listings.release_if_stuck(db, product)
    if product.ready_for_listing_at is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Approve the product first (it is not ready for listing)"
        )
    listing = listings.get_listing(db, product)
    if listing is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Save the listing first")
    if listing.status == "published":
        raise HTTPException(status.HTTP_409_CONFLICT, "This listing is already in the shop")
    if listings.has_active_run(db, product.id):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A workflow is already active for this product"
        )
    run = WorkflowRun(
        kind=KIND,
        product_id=product.id,
        status="running",
        resume_count=0,
        created_by_id=user.id,
        executor_id=request.app.state.boot_id,
    )
    db.add(run)
    listing.status = "pending_approval"
    db.commit()
    continue_run(
        background,
        run.id,
        resume=False,
        scope=scope,
        checkpointer=checkpointer,
        connectors=connectors,
        request=request,
        store=store,
    )
    return WorkflowRunOut.model_validate(run)
