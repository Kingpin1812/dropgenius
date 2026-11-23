from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Product, Supplier, SupplierOffer
from tests.db_fixtures import alembic_config

pytestmark = pytest.mark.integration


@pytest.fixture
def pair(db_session: Session) -> tuple[Product, Supplier]:
    product = Product(name="Neck fan", status="shortlisted")
    supplier = Supplier(name="Fan Factory")
    db_session.add_all([product, supplier])
    db_session.flush()
    return product, supplier


def _offer(pair: tuple[Product, Supplier], **kw: object) -> SupplierOffer:
    product, supplier = pair
    data: dict[str, object] = {
        "product_id": product.id,
        "supplier_id": supplier.id,
        "source": "manual",
        "product_match": "USB neck fan, white",
    }
    data.update(kw)
    return SupplierOffer(**data)


def test_offer_table_exists(db_session: Session) -> None:
    assert "supplier_offers" in inspect(db_session.get_bind()).get_table_names()


def test_offer_defaults_keep_unknowns_null(
    db_session: Session, pair: tuple[Product, Supplier]
) -> None:
    offer = _offer(pair)
    db_session.add(offer)
    db_session.flush()
    db_session.refresh(offer)
    assert offer.is_preferred is False
    assert (offer.unit_price, offer.currency, offer.moq, offer.shipping_cost) == (
        None,
        None,
        None,
        None,
    )


def test_money_is_exact(db_session: Session, pair: tuple[Product, Supplier]) -> None:
    offer = _offer(pair, unit_price=Decimal("0.10"), shipping_cost=Decimal("0.20"), currency="INR")
    db_session.add(offer)
    db_session.flush()
    db_session.refresh(offer)
    assert offer.unit_price + offer.shipping_cost == Decimal("0.30")


@pytest.mark.parametrize(
    "fields",
    [
        {"unit_price": Decimal("10.00")},  # price without currency
        {"shipping_cost": Decimal("5.00")},  # shipping without currency
        {"delivery_min_days": 9, "delivery_max_days": 3},
        {"rating": Decimal("5.5")},
        {"moq": 0},
        {"unit_price": Decimal("-1.00"), "currency": "INR"},
        {"source": "scraped"},
    ],
)
def test_offer_constraints(
    db_session: Session, pair: tuple[Product, Supplier], fields: dict[str, object]
) -> None:
    db_session.add(_offer(pair, **fields))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_one_preferred_offer_per_product(
    db_session: Session, pair: tuple[Product, Supplier]
) -> None:
    db_session.add(_offer(pair, is_preferred=True))
    db_session.flush()
    db_session.add(_offer(pair, is_preferred=True, product_match="Another fan"))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_migration_roundtrip_includes_0004(test_database_url: str) -> None:
    cfg = alembic_config(test_database_url)
    command.downgrade(cfg, "0003")
    command.upgrade(cfg, "head")
