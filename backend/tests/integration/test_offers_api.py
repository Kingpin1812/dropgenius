import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent, Product, Supplier
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


@pytest.fixture
def product(db_session: Session) -> Product:
    p = Product(name="Portable neck fan", status="shortlisted")
    db_session.add(p)
    db_session.flush()
    return p


def offers_url(product: Product) -> str:
    return f"/api/v1/products/{product.id}/offers"


def post_offer(
    client: TestClient, headers: dict[str, str], product: Product, **body: Any
) -> dict[str, Any]:
    payload: dict[str, Any] = {"supplier": {"name": "Fan Factory"}, "product_match": "USB neck fan"}
    payload.update(body)
    r = client.post(offers_url(product), headers=headers, json=payload)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


# --- Task 2: manual entry -------------------------------------------------------------


def test_create_offer_with_new_supplier_creates_unverified_supplier(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    offer = post_offer(api_client, op, product, supplier={"name": "Brand New Supplies"})
    assert offer["supplier"]["name"] == "Brand New Supplies"
    assert offer["supplier"]["verification_status"] == "unverified"
    assert offer["source"] == "manual"


def test_create_offer_reuses_supplier_by_name_case_insensitive(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    a = post_offer(api_client, op, product, supplier={"name": "Fan Factory"})
    b = post_offer(api_client, op, product, supplier={"name": "  fan FACTORY "})
    assert a["supplier"]["id"] == b["supplier"]["id"]
    assert db_session.scalar(select(func.count()).select_from(Supplier)) == 1


def test_create_offer_with_existing_supplier_id(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    s = Supplier(name="Known Co")
    db_session.add(s)
    db_session.flush()
    r = api_client.post(
        offers_url(product),
        headers=op,
        json={"supplier_id": str(s.id), "product_match": "Neck fan"},
    )
    assert r.status_code == 201
    assert r.json()["supplier"]["id"] == str(s.id)


def test_unknown_supplier_id_404(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    r = api_client.post(
        offers_url(product),
        headers=op,
        json={"supplier_id": str(uuid.uuid4()), "product_match": "Neck fan"},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Supplier not found"


def test_offer_unknown_fields_stay_null(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    offer = post_offer(api_client, op, product)
    for field in (
        "unit_price",
        "currency",
        "moq",
        "shipping_cost",
        "delivery_min_days",
        "delivery_max_days",
        "return_policy",
        "rating",
        "source_url",
        "quoted_at",
    ):
        assert offer[field] is None, field


def test_money_round_trips_exactly(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    offer = post_offer(
        api_client, op, product, unit_price="0.10", shipping_cost="0.20", currency="INR"
    )
    assert (offer["unit_price"], offer["shipping_cost"]) == ("0.10", "0.20")
    listed = api_client.get(offers_url(product), headers=op).json()
    assert [o["unit_price"] for o in listed] == ["0.10"]


def test_offer_created_is_audited(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    offer = post_offer(api_client, op, product)
    event = db_session.scalars(select(AuditEvent).where(AuditEvent.action == "offer.created")).one()
    assert event.entity_id == offer["id"]
    assert event.details == {
        "product_id": str(product.id),
        "supplier_id": offer["supplier"]["id"],
        "source": "manual",
    }


def test_viewer_can_list_but_not_create(
    api_client: TestClient, make_user: MakeUser, login: Login, product: Product
) -> None:
    make_user(role="viewer", email="v@example.com")
    viewer = login("v@example.com")
    assert api_client.get(offers_url(product), headers=viewer).status_code == 200
    r = api_client.post(
        offers_url(product),
        headers=viewer,
        json={"supplier": {"name": "X Co"}, "product_match": "Neck fan"},
    )
    assert r.status_code == 403


def test_unknown_product_404(api_client: TestClient, op: dict[str, str]) -> None:
    missing = f"/api/v1/products/{uuid.uuid4()}/offers"
    assert api_client.get(missing, headers=op).status_code == 404
    r = api_client.post(
        missing, headers=op, json={"supplier": {"name": "X Co"}, "product_match": "Neck fan"}
    )
    assert r.status_code == 404


# --- Task 3: comparison ---------------------------------------------------------------


def test_comparison_groups_by_currency_with_exact_money(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    cheap = post_offer(
        api_client, op, product, unit_price="100.00", shipping_cost="20.50", currency="INR"
    )
    unknown = post_offer(api_client, op, product, unit_price="90.00", currency="INR")
    usd = post_offer(
        api_client, op, product, unit_price="2.00", shipping_cost="1.00", currency="USD"
    )
    body = api_client.get(f"/api/v1/products/{product.id}/comparison", headers=op).json()
    assert body["version"] == "supplier-compare-v1"
    assert body["currencies"] == ["INR", "USD"]
    rows = {row["offer"]["id"]: row["compared"] for row in body["offers"]}
    assert rows[cheap["id"]]["landed_cost"] == "120.50"
    assert rows[cheap["id"]]["rank"] == 1
    assert rows[usd["id"]]["rank"] == 1
    assert rows[unknown["id"]]["rank"] is None
    assert "shipping_cost" in rows[unknown["id"]]["missing"]
    assert [row["offer"]["id"] for row in body["offers"]][-1] == unknown["id"]


def test_confidence_uses_current_supplier_status(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    offer = post_offer(
        api_client,
        op,
        product,
        unit_price="100.00",
        shipping_cost="10.00",
        currency="INR",
        moq=10,
        delivery_min_days=3,
        delivery_max_days=7,
        return_policy="30 days",
        rating="4.5",
        source_url="https://supplier.example.com/fan",
    )
    url = f"/api/v1/products/{product.id}/comparison"
    before = api_client.get(url, headers=op).json()["offers"][0]["compared"]
    assert before["confidence"] == "medium"  # unverified, complete, has source

    supplier = db_session.get(Supplier, uuid.UUID(offer["supplier"]["id"]))
    assert supplier is not None
    supplier.verification_status = "verified"
    db_session.flush()
    after = api_client.get(url, headers=op).json()["offers"][0]["compared"]
    assert after["confidence"] == "high"


# --- Task 4: CSV import ---------------------------------------------------------------

CSV_OK = (
    "supplier_name,product_match,unit_price,currency,shipping_cost\n"
    "Fan Factory,USB neck fan,100.00,INR,20.00\n"
    "fan factory,Bladeless neck fan,150.00,INR,\n"
    "Breeze Ltd,Neck fan,2.50,USD,1.00\n"
)


def import_url(product: Product) -> str:
    return f"/api/v1/products/{product.id}/offers/import"


def offer_count(db: Session) -> int:
    from app.models import SupplierOffer

    return db.scalar(select(func.count()).select_from(SupplierOffer)) or 0


def test_preview_writes_nothing(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    r = api_client.post(import_url(product), headers=op, json={"csv": CSV_OK, "preview": True})
    assert r.status_code == 200
    body = r.json()
    assert (body["rows"], body["created"], body["errors"]) == (3, 0, [])
    assert [p["product_match"] for p in body["preview"]] == [
        "USB neck fan",
        "Bladeless neck fan",
        "Neck fan",
    ]
    assert offer_count(db_session) == 0
    assert db_session.scalar(select(func.count()).select_from(Supplier)) == 0


def test_import_with_errors_writes_nothing_422(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    bad = CSV_OK + "Bad Co,Neck fan,lots,INR,\n"
    r = api_client.post(import_url(product), headers=op, json={"csv": bad, "preview": False})
    assert r.status_code == 422
    assert r.json()["errors"] == [
        {"row": 5, "field": "unit_price", "message": "Use a plain number like 1299.50"}
    ]
    assert "lots" not in r.text
    assert offer_count(db_session) == 0


def test_import_creates_offers_and_reuses_suppliers(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    r = api_client.post(import_url(product), headers=op, json={"csv": CSV_OK, "preview": False})
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 3
    offers = api_client.get(f"/api/v1/products/{product.id}/offers", headers=op).json()
    assert {o["source"] for o in offers} == {"csv"}
    assert len({o["supplier"]["id"] for o in offers}) == 2  # "Fan Factory" reused


def test_import_is_audited_once(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    api_client.post(import_url(product), headers=op, json={"csv": CSV_OK, "preview": False})
    events = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "offer.imported")
    ).all()
    assert [(e.entity_id, e.details) for e in events] == [(str(product.id), {"rows": 3})]
    assert (
        db_session.scalars(select(AuditEvent).where(AuditEvent.action == "offer.created")).all()
        == []
    )


def test_viewer_cannot_import(
    api_client: TestClient, make_user: MakeUser, login: Login, product: Product
) -> None:
    make_user(role="viewer", email="v2@example.com")
    r = api_client.post(import_url(product), headers=login("v2@example.com"), json={"csv": CSV_OK})
    assert r.status_code == 403


# --- Task 5: preferred offer and admin verification ---------------------------------


def test_prefer_moves_the_flag_and_audits(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    first = post_offer(api_client, op, product)
    second = post_offer(api_client, op, product, product_match="Bladeless neck fan")
    assert api_client.post(f"/api/v1/offers/{first['id']}/prefer", headers=op).status_code == 200
    r = api_client.post(f"/api/v1/offers/{second['id']}/prefer", headers=op)
    assert r.status_code == 200
    assert r.json()["is_preferred"] is True
    flags = {
        o["id"]: o["is_preferred"] for o in api_client.get(offers_url(product), headers=op).json()
    }
    assert flags == {first["id"]: False, second["id"]: True}
    events = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "offer.preferred").order_by(AuditEvent.id)
    ).all()
    details = [e.details for e in events]
    assert {"previous_offer_id": None} in details
    assert {"previous_offer_id": first["id"]} in details


def test_prefer_unknown_offer_404_and_viewer_403(
    api_client: TestClient, op: dict[str, str], make_user: MakeUser, login: Login, product: Product
) -> None:
    assert api_client.post(f"/api/v1/offers/{uuid.uuid4()}/prefer", headers=op).status_code == 404
    offer = post_offer(api_client, op, product)
    make_user(role="viewer", email="v3@example.com")
    r = api_client.post(f"/api/v1/offers/{offer['id']}/prefer", headers=login("v3@example.com"))
    assert r.status_code == 403


def verify_url(supplier_id: str) -> str:
    return f"/api/v1/suppliers/{supplier_id}/verification"


def test_operator_cannot_verify_403(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    offer = post_offer(api_client, op, product)
    r = api_client.post(
        verify_url(offer["supplier"]["id"]),
        headers=op,
        json={"status": "verified", "reason": "Sample order checked"},
    )
    assert r.status_code == 403


def test_admin_verifies_with_reason_and_audit(
    api_client: TestClient,
    op: dict[str, str],
    make_user: MakeUser,
    login: Login,
    product: Product,
    db_session: Session,
) -> None:
    offer = post_offer(api_client, op, product)
    make_user(role="admin", email="boss@example.com")
    admin = login("boss@example.com")
    r = api_client.post(
        verify_url(offer["supplier"]["id"]),
        headers=admin,
        json={"status": "verified", "reason": "Sample order received and checked"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["verification_status"] == "verified"
    event = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "supplier.verification_changed")
    ).one()
    assert event.entity_id == offer["supplier"]["id"]
    assert event.details == {
        "old": "unverified",
        "new": "verified",
        "reason": "Sample order received and checked",
    }


@pytest.mark.parametrize(
    "body",
    [
        {"status": "verified"},
        {"status": "verified", "reason": "ok"},
        {"status": "trusted", "reason": "Looks fine to me"},
    ],
)
def test_verification_needs_valid_status_and_reason_422(
    api_client: TestClient,
    op: dict[str, str],
    make_user: MakeUser,
    login: Login,
    product: Product,
    body: dict[str, str],
) -> None:
    offer = post_offer(api_client, op, product)
    make_user(role="admin", email="boss2@example.com")
    r = api_client.post(
        verify_url(offer["supplier"]["id"]), headers=login("boss2@example.com"), json=body
    )
    assert r.status_code == 422


def test_offer_create_cannot_set_verification(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    r = api_client.post(
        offers_url(product),
        headers=op,
        json={
            "supplier": {"name": "Sneaky Co", "verification_status": "verified"},
            "product_match": "Neck fan",
        },
    )
    assert r.status_code == 422


# --- Task 6: supplier leads -----------------------------------------------------------


def use_search(client: TestClient, search: Any) -> None:
    from app.api.deps import get_research_connectors
    from app.research.service import ResearchConnectors
    from tests.integration.test_research_api import FakeSearch, trends

    conns = ResearchConnectors(trends=trends(), searxng=search, youtube=FakeSearch("youtube"))
    client.app.dependency_overrides[get_research_connectors] = lambda: conns  # type: ignore[attr-defined]


def test_leads_come_from_search_and_are_not_stored(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    from tests.integration.test_research_api import FakeSearch

    search = FakeSearch("searxng")
    use_search(api_client, search)
    r = api_client.get(f"/api/v1/products/{product.id}/supplier-leads", headers=op)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "success"
    assert body["query"] == "Portable neck fan supplier wholesale"
    assert search.queries == ["Portable neck fan supplier wholesale"]
    [lead] = body["leads"]
    assert lead["url"].startswith("https://searxng.example.com/")
    assert lead["retrieved_at"]
    assert offer_count(db_session) == 0


def test_leads_report_unavailable_without_error(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    from tests.integration.test_research_api import FakeSearch

    use_search(api_client, FakeSearch("searxng", status="unavailable"))
    r = api_client.get(f"/api/v1/products/{product.id}/supplier-leads", headers=op)
    assert r.status_code == 200
    body = r.json()
    assert (body["status"], body["leads"]) == ("unavailable", [])
    assert body["warnings"] == ["searxng unavailable"]


def test_leads_survive_a_crashing_search(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    from tests.integration.test_research_api import FakeSearch

    use_search(api_client, FakeSearch("searxng", raises=RuntimeError("boom with secret")))
    r = api_client.get(f"/api/v1/products/{product.id}/supplier-leads", headers=op)
    assert r.status_code == 200
    assert r.json()["status"] == "error"
    assert "secret" not in r.text


def test_viewer_cannot_search_leads(
    api_client: TestClient, make_user: MakeUser, login: Login, product: Product
) -> None:
    make_user(role="viewer", email="v4@example.com")
    r = api_client.get(
        f"/api/v1/products/{product.id}/supplier-leads", headers=login("v4@example.com")
    )
    assert r.status_code == 403


# --- final review fixes ---------------------------------------------------------------


def test_same_name_but_different_website_or_country_is_a_new_supplier(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    # Review I-3: a different company with the same name must not inherit "Verified".
    known = Supplier(
        name="Fan Factory",
        website="https://fanfactory.example.com/",
        country="CN",
        verification_status="verified",
    )
    db_session.add(known)
    db_session.flush()
    # Everything in this test shares one transaction, so now() is identical for every row;
    # make "known" clearly the oldest, as it would be in real use.
    from datetime import UTC, datetime

    known.created_at = datetime(2026, 1, 1, tzinfo=UTC)
    db_session.flush()

    other_site = post_offer(
        api_client,
        op,
        product,
        supplier={"name": "fan factory", "website": "https://other.example.com"},
    )
    other_country = post_offer(
        api_client, op, product, supplier={"name": "FAN FACTORY", "country": "IN"}
    )
    same_site = post_offer(
        api_client,
        op,
        product,
        supplier={"name": "Fan Factory", "website": "https://fanfactory.example.com"},
    )
    name_only = post_offer(api_client, op, product, supplier={"name": "Fan Factory"})

    assert other_site["supplier"]["id"] != str(known.id)
    assert other_site["supplier"]["verification_status"] == "unverified"
    assert other_country["supplier"]["id"] != str(known.id)
    assert same_site["supplier"]["id"] == str(known.id)
    assert name_only["supplier"]["id"] == str(known.id)
