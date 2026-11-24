import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.offers import OfferCreate, OfferOut

SUPPLIER_ID = uuid.uuid4()


def make(**kw: Any) -> OfferCreate:
    data: dict[str, Any] = {"supplier_id": str(SUPPLIER_ID), "product_match": "USB neck fan"}
    data.update(kw)
    return OfferCreate.model_validate(data)


def test_minimal_offer_leaves_everything_unknown() -> None:
    offer = make()
    assert offer.unit_price is None and offer.currency is None and offer.moq is None


def test_supplier_id_or_new_supplier_exactly_one() -> None:
    with pytest.raises(ValidationError):
        OfferCreate.model_validate({"product_match": "USB neck fan"})
    with pytest.raises(ValidationError):
        make(supplier={"name": "Fan Factory"})
    ok = OfferCreate.model_validate({"supplier": {"name": "Fan Factory"}, "product_match": "Fan"})
    assert ok.supplier is not None and ok.supplier.name == "Fan Factory"


@pytest.mark.parametrize(
    "fields",
    [
        {"unit_price": "10.00", "currency": "inr"},
        {"unit_price": "1,299.50", "currency": "INR"},
        {"unit_price": "-1", "currency": "INR"},
        {"unit_price": "1.234", "currency": "INR"},
        {"unit_price": "10.00"},  # currency required with a price
        {"shipping_cost": "5.00"},  # currency required with shipping
        {"delivery_min_days": 9, "delivery_max_days": 3},
        {"rating": "5.5"},
        {"moq": 0},
        {"source_url": "javascript:alert(1)"},
        {"verification_status": "verified"},  # never settable from an offer
        {"product_match": "ab"},
    ],
)
def test_offer_create_rejects(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make(**fields)


def test_offer_out_serialises_money_as_exact_strings() -> None:
    now = datetime.now(UTC)
    out = OfferOut.model_validate(
        {
            "id": uuid.uuid4(),
            "product_id": uuid.uuid4(),
            "supplier": {
                "id": SUPPLIER_ID,
                "name": "Fan Factory",
                "website": None,
                "country": None,
                "verification_status": "unverified",
                "created_at": now,
            },
            "source": "manual",
            "product_match": "USB neck fan",
            "unit_price": Decimal("1299.50"),
            "currency": "INR",
            "moq": None,
            "shipping_cost": None,
            "shipping_destination": None,
            "delivery_min_days": None,
            "delivery_max_days": None,
            "return_policy": None,
            "rating": None,
            "rating_count": None,
            "source_url": None,
            "quoted_at": None,
            "expires_at": None,
            "notes": None,
            "is_preferred": False,
            "created_at": now,
        }
    )
    dumped = out.model_dump(mode="json")
    assert dumped["unit_price"] == "1299.50"
    assert dumped["shipping_cost"] is None


# --- final review fixes ---------------------------------------------------------------


def test_expiry_before_quote_refused() -> None:
    # Review I-4: an expiry earlier than the quote date was accepted.
    with pytest.raises(ValidationError):
        make(quoted_at="2026-11-23T00:00:00Z", expires_at="2026-11-01T00:00:00Z")


def test_dates_without_a_time_zone_are_read_as_utc() -> None:
    # CLAUDE.md §10: timestamps are UTC. "2026-11-23" from a CSV has no zone.
    offer = make(quoted_at="2026-11-23", expires_at="2026-12-01T10:00:00")
    assert offer.quoted_at == datetime(2026, 11, 23, tzinfo=UTC)
    assert offer.expires_at == datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
