"""/api/v1/suppliers — admins and operators create; every authenticated role reads."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import DbSession, require_roles
from app.models import User
from app.schemas.catalog import SupplierCreate, SupplierOut
from app.services import catalog

router = APIRouter(prefix="/suppliers", tags=["suppliers"])

Writer = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]


@router.post("", status_code=status.HTTP_201_CREATED)
def create(body: SupplierCreate, request: Request, db: DbSession, user: Writer) -> SupplierOut:
    supplier = catalog.create_supplier(
        db, data=body, actor=user, request_id=getattr(request.state, "request_id", None)
    )
    db.commit()
    return SupplierOut.model_validate(supplier)


@router.get("")
def list_(
    db: DbSession,
    user: Reader,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SupplierOut]:
    return [
        SupplierOut.model_validate(s)
        for s in catalog.list_suppliers(db, limit=limit, offset=offset)
    ]


@router.get("/{supplier_id}")
def get(supplier_id: uuid.UUID, db: DbSession, user: Reader) -> SupplierOut:
    supplier = catalog.get_supplier(db, supplier_id)
    if supplier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")
    return SupplierOut.model_validate(supplier)
