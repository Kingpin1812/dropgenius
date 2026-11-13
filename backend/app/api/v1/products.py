"""/api/v1/products — admins and operators create; every authenticated role reads."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import DbSession, require_roles
from app.models import User
from app.schemas.catalog import ProductCreate, ProductOut
from app.services import catalog

router = APIRouter(prefix="/products", tags=["products"])

Writer = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]


@router.post("", status_code=status.HTTP_201_CREATED)
def create(body: ProductCreate, request: Request, db: DbSession, user: Writer) -> ProductOut:
    product = catalog.create_product(
        db, data=body, actor=user, request_id=getattr(request.state, "request_id", None)
    )
    db.commit()
    return ProductOut.model_validate(product)


@router.get("")
def list_(
    db: DbSession,
    user: Reader,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ProductOut]:
    return [
        ProductOut.model_validate(p) for p in catalog.list_products(db, limit=limit, offset=offset)
    ]


@router.get("/{product_id}")
def get(product_id: uuid.UUID, db: DbSession, user: Reader) -> ProductOut:
    product = catalog.get_product(db, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return ProductOut.model_validate(product)
