"""Two shoppers buying the last unit at the same moment, on two real connections (rows are
committed, then removed)."""

import threading
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from dropshop.models import Order, OrderItem, Product
from dropshop.schemas import OrderIn
from dropshop.services import orders

pytestmark = pytest.mark.integration


@pytest.fixture
def last_unit(test_engine: Engine) -> Iterator[Any]:
    with Session(test_engine) as s:
        product = Product(
            sku="LAST-ONE", name="Last fan", price=Decimal("500.00"), stock=1, status="published"
        )
        s.add(product)
        s.commit()
        pid = product.id
    yield pid
    with Session(test_engine) as s:
        order_ids = s.scalars(select(OrderItem.order_id).where(OrderItem.product_id == pid)).all()
        s.execute(delete(Order).where(Order.id.in_(order_ids)))
        s.execute(delete(Product).where(Product.id == pid))
        s.commit()


def test_concurrent_orders_never_oversell(last_unit: Any, test_engine: Engine) -> None:
    data = OrderIn.model_validate(
        {
            "items": [{"product_id": str(last_unit), "quantity": 1}],
            "customer": {
                "name": "Shopper",
                "email": "s@example.com",
                "address_line": "1 Road",
                "city": "Pune",
                "postal_code": "411001",
                "country": "IN",
            },
        }
    )
    barrier = threading.Barrier(2)
    results: list[str] = []

    def buy() -> None:
        with Session(test_engine) as s:
            barrier.wait()
            try:
                orders.place_order(s, data, currency="INR")
                s.commit()
                results.append("ordered")
            except orders.OutOfStock:
                s.rollback()
                results.append("out_of_stock")

    threads = [threading.Thread(target=buy) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert sorted(results) == ["ordered", "out_of_stock"]
    with Session(test_engine) as s:
        product = s.get(Product, last_unit)
        assert product is not None and product.stock == 0
