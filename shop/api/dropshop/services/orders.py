"""Orders: placing (with locked stock), test-mode payment, shipping, cancelling.
Callers commit."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from dropshop.models import Order, OrderItem, Product
from dropshop.schemas import OrderIn
from dropshop.security import hash_token, new_token


class OutOfStock(Exception):
    def __init__(self, name: str, available: int) -> None:
        super().__init__(f"Only {available} left of {name}")
        self.name, self.available = name, available


class NotAvailable(Exception):
    def __init__(self, name: str | None) -> None:
        super().__init__(
            f"{name} is no longer available"
            if name
            else "A product in your cart is no longer available"
        )
        self.name = name


class InvalidTransition(Exception):
    pass


def place_order(db: Session, data: OrderIn, *, currency: str) -> tuple[Order, str]:
    """Create a pending order and its shopper token. The products are locked (in id order,
    so two orders cannot deadlock), stock is checked and decremented in the same
    transaction, and every price comes from the database."""
    ids = sorted(line.product_id for line in data.items)
    locked = {
        p.id: p
        for p in db.scalars(
            select(Product).where(Product.id.in_(ids)).order_by(Product.id).with_for_update()
        )
    }
    lines: list[OrderItem] = []
    for line in data.items:
        product = locked.get(line.product_id)
        if product is None:
            raise NotAvailable(None)
        if product.status != "published":
            raise NotAvailable(product.name)
        if product.stock < line.quantity:
            raise OutOfStock(product.name, product.stock)
        lines.append(
            OrderItem(
                product_id=product.id,
                sku=product.sku,
                name=product.name,
                unit_price=product.price,
                quantity=line.quantity,
                line_total=product.price * line.quantity,
            )
        )
    for line in data.items:
        locked[line.product_id].stock -= line.quantity
    token = new_token()
    customer = data.customer
    order = Order(
        token_hash=hash_token(token),
        status="pending",
        customer_name=customer.name,
        email=str(customer.email),
        address_line=customer.address_line,
        city=customer.city,
        postal_code=customer.postal_code,
        country=customer.country,
        currency=currency,
        total=sum((line.line_total for line in lines), Decimal("0")),
        items=lines,
    )
    db.add(order)
    db.flush()
    return order, token


def get_by_token(db: Session, order_id: uuid.UUID, token: str) -> Order | None:
    order = db.get(Order, order_id)
    if order is None or order.token_hash != hash_token(token):
        return None
    return order


def lock(db: Session, order: Order) -> Order:
    """Lock the order row and refresh it (two clicks cannot both change it)."""
    db.execute(
        select(Order)
        .where(Order.id == order.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    return order


def pay(db: Session, order: Order) -> Order:
    """Test mode: no money moves. Paying a paid order again changes nothing."""
    lock(db, order)
    if order.status == "paid":
        return order
    if order.status != "pending":
        raise InvalidTransition
    if is_expired(order):
        cancel(db, order)
        raise Expired
    order.status, order.paid_at = "paid", datetime.now(UTC)
    db.flush()
    return order


def ship(db: Session, order: Order) -> Order:
    lock(db, order)
    if order.status != "paid":
        raise InvalidTransition("Cannot ship an order that is not paid")
    order.status, order.shipped_at = "shipped", datetime.now(UTC)
    db.flush()
    return order


def cancel(db: Session, order: Order) -> Order:
    """Pending or paid only. Stock goes back for every product that still exists."""
    lock(db, order)
    if order.status not in ("pending", "paid"):
        raise InvalidTransition("Cannot cancel a shipped or cancelled order")
    ids = sorted({i.product_id for i in order.items if i.product_id is not None})
    locked = {
        p.id: p
        for p in db.scalars(
            select(Product).where(Product.id.in_(ids)).order_by(Product.id).with_for_update()
        )
    }
    for line in order.items:
        product = locked.get(line.product_id) if line.product_id else None
        if product is not None:
            product.stock += line.quantity
    order.status, order.cancelled_at = "cancelled", datetime.now(UTC)
    db.flush()
    return order


def list_orders(db: Session, *, status: str | None, limit: int, offset: int) -> list[Order]:
    query = select(Order).order_by(Order.created_at.desc(), Order.id.desc())
    if status:
        query = query.where(Order.status == status)
    return list(db.scalars(query.limit(limit).offset(offset)))


PENDING_MINUTES = 30  # an unpaid order keeps its stock this long


class Expired(Exception):
    """The order waited too long for payment; it was cancelled and its stock returned."""


def _cutoff(now: datetime | None) -> datetime:
    return (now or datetime.now(UTC)) - timedelta(minutes=PENDING_MINUTES)


def expire_pending(db: Session, *, now: datetime | None = None) -> int:
    """Cancel unpaid orders older than PENDING_MINUTES and give their stock back. Rows
    another transaction is already handling are skipped (never waited on)."""
    stale = db.scalars(
        select(Order)
        .where(Order.status == "pending", Order.created_at < _cutoff(now))
        .order_by(Order.id)
        .with_for_update(skip_locked=True)
    ).all()
    for order in stale:
        cancel(db, order)
    return len(stale)


def is_expired(order: Order, *, now: datetime | None = None) -> bool:
    return order.status == "pending" and order.created_at < _cutoff(now)
