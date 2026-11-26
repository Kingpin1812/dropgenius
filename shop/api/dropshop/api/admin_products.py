"""Admin: products CRUD."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response, status

from dropshop.deps import CurrentAdmin, DbSession
from dropshop.models import Product
from dropshop.schemas import ProductIn, ProductOut, ProductUpdate
from dropshop.services import products

router = APIRouter(prefix="/api/v1/admin/products", tags=["admin"])


def product_out(product: Product, currency: str) -> ProductOut:
    return ProductOut.model_validate(
        {
            **{c: getattr(product, c) for c in ProductOut.model_fields if c != "currency"},
            "currency": currency,
        }
    )


def duplicate(exc: products.DuplicateSku) -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        {
            "code": "duplicate_sku",
            "message": "A product with this SKU already exists",
            "product_id": str(exc.existing_id),
        },
    )


def stale() -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        "This product changed since you opened it. Reload and try again.",
    )


def found(db: DbSession, product_id: uuid.UUID) -> Product:
    product = products.get_product(db, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


@router.get("")
def list_products(
    request: Request,
    admin: CurrentAdmin,
    db: DbSession,
    status_filter: Annotated[Literal["draft", "published"] | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> list[ProductOut]:
    currency = request.app.state.settings.currency
    rows = products.list_products(db, status=status_filter, q=q, limit=limit, offset=offset)
    return [product_out(p, currency) for p in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_product(
    body: ProductIn, request: Request, admin: CurrentAdmin, db: DbSession
) -> ProductOut:
    try:
        product = products.create_product(db, body, source="admin")
    except products.DuplicateSku as exc:
        raise duplicate(exc) from None
    db.commit()
    return product_out(product, request.app.state.settings.currency)


@router.get("/{product_id}")
def get_product(
    product_id: uuid.UUID, request: Request, admin: CurrentAdmin, db: DbSession
) -> ProductOut:
    return product_out(found(db, product_id), request.app.state.settings.currency)


@router.put("/{product_id}")
def update_product(
    product_id: uuid.UUID, body: ProductUpdate, request: Request, admin: CurrentAdmin, db: DbSession
) -> ProductOut:
    product = found(db, product_id)
    try:
        products.update_product(db, product, body, expected_version=body.version)
    except products.StaleProduct:
        raise stale() from None
    except products.DuplicateSku as exc:
        raise duplicate(exc) from None
    db.commit()
    return product_out(product, request.app.state.settings.currency)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: uuid.UUID, admin: CurrentAdmin, db: DbSession) -> Response:
    products.delete_product(db, found(db, product_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
