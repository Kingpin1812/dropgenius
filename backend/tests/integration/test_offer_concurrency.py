"""Two operators mark different offers preferred at the same moment: exactly one stays
preferred and neither gets an error (two real sessions, really committing)."""

import time
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import AuditEvent, Product, Supplier, SupplierOffer, User
from app.services import offers as offer_service
from tests.integration.test_research_concurrency import run_twice

pytestmark = pytest.mark.integration


@pytest.fixture
def setup(test_engine: Engine) -> Iterator[dict[str, Any]]:
    with Session(test_engine, expire_on_commit=False) as db:
        user = User(
            email=f"prefer-{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("correct horse battery"),
            role="operator",
        )
        product = Product(name=f"Race fan {uuid.uuid4().hex[:6]}", status="shortlisted")
        supplier = Supplier(name=f"Race supplier {uuid.uuid4().hex[:6]}")
        db.add_all([user, product, supplier])
        db.flush()
        a = SupplierOffer(
            product_id=product.id, supplier_id=supplier.id, source="manual", product_match="A"
        )
        b = SupplierOffer(
            product_id=product.id, supplier_id=supplier.id, source="manual", product_match="B"
        )
        db.add_all([a, b])
        db.commit()
        ids = {
            "user": user.id,
            "product": product.id,
            "supplier": supplier.id,
            "offers": [a.id, b.id],
        }
    try:
        yield ids
    finally:
        with Session(test_engine) as db:
            db.execute(delete(SupplierOffer).where(SupplierOffer.product_id == ids["product"]))
            db.execute(delete(AuditEvent).where(AuditEvent.actor_user_id == ids["user"]))
            db.execute(delete(Product).where(Product.id == ids["product"]))
            db.execute(delete(Supplier).where(Supplier.id == ids["supplier"]))
            db.execute(delete(User).where(User.id == ids["user"]))
            db.commit()


def test_two_simultaneous_prefers_leave_one_preferred(
    test_engine: Engine, setup: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    real_clear = offer_service._clear_other_preferred

    def slow_clear(db: Session, offer: SupplierOffer) -> uuid.UUID | None:
        previous = real_clear(db, offer)
        # Both requests have now cleared the *other* offer's row. Without the product
        # lock, each next waits for the row the other holds: a deadlock.
        time.sleep(0.3)
        return previous

    monkeypatch.setattr(offer_service, "_clear_other_preferred", slow_clear)
    pending = list(setup["offers"])

    def prefer(db: Session) -> None:
        offer = db.get(SupplierOffer, pending.pop())
        actor = db.get(User, setup["user"])
        assert offer is not None and actor is not None
        offer_service.prefer_offer(db, offer, actor=actor, request_id=None)

    assert run_twice(test_engine, prefer) == ["ok", "ok"]
    with Session(test_engine) as db:
        preferred = db.scalars(
            select(SupplierOffer).where(
                SupplierOffer.product_id == setup["product"], SupplierOffer.is_preferred
            )
        ).all()
    assert len(preferred) == 1


def test_prefer_with_a_stale_offer_still_ends_with_one_preferred(
    test_engine: Engine, setup: dict[str, Any]
) -> None:
    # Review I-2: request 1 loads offer A while A is preferred; request 2 then prefers B.
    # When request 1 goes on to prefer A, "set A = true" looked unchanged to the ORM, so
    # no UPDATE was sent after B's flag was cleared: zero preferred offers.
    a_id, b_id = setup["offers"]
    with Session(test_engine) as db:
        actor = db.get(User, setup["user"])
        a = db.get(SupplierOffer, a_id)
        assert actor is not None and a is not None
        offer_service.prefer_offer(db, a, actor=actor, request_id=None)
        db.commit()

    request1 = Session(test_engine)
    try:
        stale_a = request1.get(SupplierOffer, a_id)
        assert stale_a is not None and stale_a.is_preferred
        # request 1's transaction stays open, as in a real request (a plain SELECT holds
        # no row locks, so request 2 is not blocked).

        with Session(test_engine) as request2:
            actor2 = request2.get(User, setup["user"])
            b = request2.get(SupplierOffer, b_id)
            assert actor2 is not None and b is not None
            offer_service.prefer_offer(request2, b, actor=actor2, request_id=None)
            request2.commit()

        actor1 = request1.get(User, setup["user"])
        assert actor1 is not None
        offer_service.prefer_offer(request1, stale_a, actor=actor1, request_id=None)
        request1.commit()
    finally:
        request1.close()

    with Session(test_engine) as db:
        preferred = db.scalars(
            select(SupplierOffer.id).where(
                SupplierOffer.product_id == setup["product"], SupplierOffer.is_preferred
            )
        ).all()
    assert preferred == [a_id]
