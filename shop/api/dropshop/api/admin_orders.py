"""Admin: orders (view, ship, cancel with restock)."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status

from dropshop.deps import CurrentAdmin, DbSession
from dropshop.models import Order
from dropshop.schemas import OrderOut
from dropshop.services import orders

router = APIRouter(prefix="/api/v1/admin/orders", tags=["admin"])

Status = Literal["pending", "paid", "shipped", "cancelled"]


def found(db: DbSession, order_id: uuid.UUID) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


@router.get("")
def list_orders(
    admin: CurrentAdmin,
    db: DbSession,
    status_filter: Annotated[Status | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> list[OrderOut]:
    orders.expire_pending(db)  # show expired unpaid orders as cancelled
    db.commit()
    rows = orders.list_orders(db, status=status_filter, limit=limit, offset=offset)
    return [OrderOut.model_validate(o) for o in rows]


@router.get("/{order_id}")
def get_order(order_id: uuid.UUID, admin: CurrentAdmin, db: DbSession) -> OrderOut:
    return OrderOut.model_validate(found(db, order_id))


@router.post("/{order_id}/ship")
def ship_order(order_id: uuid.UUID, admin: CurrentAdmin, db: DbSession) -> OrderOut:
    order = found(db, order_id)
    try:
        orders.ship(db, order)
    except orders.InvalidTransition as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.commit()
    return OrderOut.model_validate(order)


@router.post("/{order_id}/cancel")
def cancel_order(order_id: uuid.UUID, admin: CurrentAdmin, db: DbSession) -> OrderOut:
    order = found(db, order_id)
    try:
        orders.cancel(db, order)
    except orders.InvalidTransition as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.commit()
    return OrderOut.model_validate(order)
