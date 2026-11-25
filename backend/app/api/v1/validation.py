"""/api/v1/pricing/* and product validation. Every role reads settings; only admins
change them."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import DbSession, require_roles
from app.models import Product, ProductValidation, SupplierOffer, User
from app.schemas.catalog import ProductOut
from app.schemas.validation import (
    AssumptionsIn,
    AssumptionsOut,
    DecisionIn,
    ValidationIn,
    ValidationOfferOut,
    ValidationOut,
)
from app.services import catalog, validation
from app.validation.pricing import FORMULAS

router = APIRouter(tags=["validation"])

Admin = Annotated[User, Depends(require_roles("admin"))]
Writer = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


@router.get("/pricing/assumptions")
def get_assumptions(db: DbSession, user: Reader) -> AssumptionsOut:
    """The current pricing settings (the newest saved version)."""
    row = validation.current_assumptions(db)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No pricing settings yet")
    return AssumptionsOut.model_validate(row)


@router.put("/pricing/assumptions")
def put_assumptions(
    body: AssumptionsIn, request: Request, db: DbSession, user: Admin
) -> AssumptionsOut:
    """Admins only: save new pricing settings as a new version (old versions are kept)."""
    row = validation.save_assumptions(db, body, actor=user, request_id=_request_id(request))
    db.commit()
    return AssumptionsOut.model_validate(row)


def _product(db: DbSession, product_id: uuid.UUID) -> Product:
    product = catalog.get_product(db, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


def _out(db: DbSession, v: ProductValidation) -> ValidationOut:
    offer = db.get(SupplierOffer, v.offer_id)
    if offer is None:  # FK RESTRICT makes this impossible; fail loudly if it ever happens
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Offer missing")
    return ValidationOut(
        id=v.id,
        product_id=v.product_id,
        offer=ValidationOfferOut(
            id=offer.id, supplier_name=offer.supplier.name, product_match=offer.product_match
        ),
        assumptions_id=v.assumptions_id,
        selling_price=v.selling_price,
        pricing_version=v.pricing_version,
        risk_version=v.risk_version,
        inputs=v.inputs,
        results=v.results,
        formulas=FORMULAS,
        missing=v.missing,
        unreachable=list(v.results.get("unreachable", [])),
        reasons=v.reasons,
        recommendation=v.recommendation,
        override_kept=bool(v.inputs.get("override_kept", False)),
        created_at=v.created_at,
    )


@router.post("/products/{product_id}/validations", status_code=status.HTTP_201_CREATED)
def validate(
    product_id: uuid.UUID, body: ValidationIn, request: Request, db: DbSession, user: Writer
) -> ValidationOut:
    """Work out the product economics at this selling price from its preferred supplier
    offer and the current pricing settings. Plain calculation, no AI. The product status
    becomes the recommendation (an admin can override it)."""
    product = _product(db, product_id)
    try:
        v = validation.validate_product(
            db,
            product,
            body.selling_price,
            actor=user,
            request_id=_request_id(request),
            now=datetime.now(UTC),
        )
    except validation.NoPreferredOffer:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Mark a preferred supplier offer first"
        ) from None
    except validation.NoAssumptions:
        raise HTTPException(status.HTTP_409_CONFLICT, "Save pricing settings first") from None
    db.commit()
    return _out(db, v)


@router.get("/products/{product_id}/validations")
def list_validations(product_id: uuid.UUID, db: DbSession, user: Reader) -> list[ValidationOut]:
    """Earlier calculations for this product, newest first, exactly as they were made."""
    _product(db, product_id)
    return [_out(db, v) for v in validation.list_validations(db, product_id)]


@router.post("/products/{product_id}/decision")
def decide(
    product_id: uuid.UUID, body: DecisionIn, request: Request, db: DbSession, user: Admin
) -> ProductOut:
    """Admins only: set the product status yourself (approved, needs review, rejected),
    with a reason that is kept in the audit log."""
    product = _product(db, product_id)
    validation.override_decision(db, product, body, actor=user, request_id=_request_id(request))
    db.commit()
    return ProductOut.model_validate(product)
