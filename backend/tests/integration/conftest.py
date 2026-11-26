"""Fixtures shared by integration tests."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.models import PricingAssumptions, Product, Supplier, SupplierOffer

NOW = datetime.now(UTC)


@pytest.fixture
def product(db_session: Session) -> Product:
    p = Product(name="Portable neck fan", status="shortlisted")
    s = Supplier(name="Fan Factory", verification_status="verified")
    db_session.add_all([p, s])
    db_session.flush()
    db_session.add_all(
        [
            SupplierOffer(
                product_id=p.id,
                supplier_id=s.id,
                source="manual",
                product_match="USB neck fan",
                unit_price=Decimal("250.00"),
                shipping_cost=Decimal("60.00"),
                currency="INR",
                quoted_at=NOW - timedelta(days=2),
                is_preferred=True,
            ),
            PricingAssumptions(
                currency="INR",
                price_includes_tax=True,
                tax_rate=Decimal("0.18"),
                duty_rate=Decimal("0.10"),
                return_rate=Decimal("0.05"),
                payment_fee_rate=Decimal("0.02"),
                payment_fee_fixed=Decimal("3.00"),
                store_fee_rate=Decimal("0.01"),
                packaging_cost=Decimal("15.00"),
                fulfillment_cost=Decimal("20.00"),
                ad_cost_per_order=Decimal("150.00"),
                target_margin=Decimal("0.15"),
                created_at=NOW - timedelta(hours=1),
            ),
        ]
    )
    db_session.flush()
    return p
