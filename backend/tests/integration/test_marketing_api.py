"""Marketing drafts: checked, versioned, reviewed by an admin. Nothing is posted."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, Product
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration

CLEAN = {"headline": "Stay cool anywhere", "body": "A portable neck fan with 3 speeds."}


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


@pytest.fixture
def admin(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="admin", email="boss@example.com")
    return login("boss@example.com")


def write(
    client: TestClient, headers: dict[str, str], p: Product, content: dict[str, Any], **extra: Any
) -> Any:
    return client.post(
        f"/api/v1/products/{p.id}/marketing/drafts",
        headers=headers,
        json={"channel": "product_copy", "content": content, "key_facts": [], **extra},
    )


def review(
    client: TestClient, headers: dict[str, str], draft_id: str, decision: str = "approve"
) -> Any:
    return client.post(
        f"/api/v1/marketing/drafts/{draft_id}/review",
        headers=headers,
        json={"decision": decision, "reason": "Checked the copy"},
    )


def test_manual_draft_is_checked_and_versioned(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    first = write(api_client, op, product, CLEAN)
    assert first.status_code == 201, first.text
    body = first.json()
    assert (body["version"], body["status"], body["source"], body["blocked"], body["findings"]) == (
        1,
        "draft",
        "manual",
        False,
        [],
    )
    assert body["rules_version"] == "marketing-rules-v2"
    second = write(api_client, op, product, {**CLEAN, "body": "Guaranteed cool. Hurry!"}).json()
    assert second["version"] == 2 and second["blocked"] is True
    assert {f["rule"] for f in second["findings"]} == {"guarantee", "urgency"}
    latest = api_client.get(f"/api/v1/products/{product.id}/marketing", headers=op).json()
    assert latest["drafts"]["product_copy"]["version"] == 2


def test_key_facts_allow_a_stated_claim(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    content = {"headline": "Free gift inside", "body": "Comes with a free gift pouch."}
    body = write(
        api_client, op, product, content, key_facts=["Comes with a free gift pouch"]
    ).json()
    assert body["blocked"] is False


def test_blocked_draft_cannot_be_approved(
    api_client: TestClient, op: dict[str, str], admin: dict[str, str], product: Product
) -> None:
    draft = write(api_client, op, product, {**CLEAN, "body": "Cures heat stroke"}).json()
    r = review(api_client, admin, draft["id"])
    assert (r.status_code, r.json()["detail"]) == (409, "Fix the blocked findings first")
    assert review(api_client, admin, draft["id"], "reject").status_code == 200


def test_edit_after_approval_is_a_new_draft(
    api_client: TestClient, op: dict[str, str], admin: dict[str, str], product: Product
) -> None:
    v1 = write(api_client, op, product, CLEAN).json()
    approved = review(api_client, admin, v1["id"]).json()
    assert approved["status"] == "approved" and approved["reviewed_at"] is not None
    v2 = write(api_client, op, product, {**CLEAN, "headline": "Cool on the go"}).json()
    assert (v2["version"], v2["status"]) == (2, "draft")
    history = api_client.get(
        f"/api/v1/products/{product.id}/marketing/product_copy/history", headers=op
    ).json()
    assert [(d["version"], d["status"]) for d in history] == [(2, "draft"), (1, "approved")]


def test_only_latest_can_be_reviewed(
    api_client: TestClient, op: dict[str, str], admin: dict[str, str], product: Product
) -> None:
    v1 = write(api_client, op, product, CLEAN).json()
    write(api_client, op, product, CLEAN)
    r = review(api_client, admin, v1["id"])
    assert (r.status_code, r.json()["detail"]) == (409, "Only the latest version can be reviewed")


def test_deciding_twice_is_refused(
    api_client: TestClient, op: dict[str, str], admin: dict[str, str], product: Product
) -> None:
    v1 = write(api_client, op, product, CLEAN).json()
    review(api_client, admin, v1["id"])
    r = review(api_client, admin, v1["id"], "reject")
    assert (r.status_code, r.json()["detail"]) == (409, "This draft was already reviewed")


def test_operator_cannot_review(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    v1 = write(api_client, op, product, CLEAN).json()
    assert review(api_client, op, v1["id"]).status_code == 403


def test_viewer_can_read_only(
    api_client: TestClient, op: dict[str, str], product: Product, make_user: MakeUser, login: Login
) -> None:
    write(api_client, op, product, CLEAN)
    make_user(role="viewer", email="viewer@example.com")
    viewer = login("viewer@example.com")
    assert (
        api_client.get(f"/api/v1/products/{product.id}/marketing", headers=viewer).status_code
        == 200
    )
    assert write(api_client, viewer, product, CLEAN).status_code == 403


@pytest.mark.parametrize(
    ("channel", "content"),
    [
        ("product_copy", {"headline": "x" * 81, "body": "ok"}),
        ("product_copy", {"headline": "ok"}),
        ("social", {"caption": "ok", "hashtags": ["no-hash"]}),
        ("social", {"caption": "ok", "hashtags": ["#a"] * 9}),
        ("email", {"subject": "ok", "body": "x" * 2001}),
        ("ad", {"headline": "x" * 41, "primary_text": "ok"}),
        ("ad", {"headline": "ok", "primary_text": "ok", "extra": "no"}),
        ("billboard", {"headline": "ok"}),
    ],
)
def test_channel_shapes_validated(
    api_client: TestClient,
    op: dict[str, str],
    product: Product,
    channel: str,
    content: dict[str, Any],
) -> None:
    r = api_client.post(
        f"/api/v1/products/{product.id}/marketing/drafts",
        headers=op,
        json={"channel": channel, "content": content, "key_facts": []},
    )
    assert r.status_code == 422


def test_price_must_be_the_products_price(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    api_client.post(
        f"/api/v1/products/{product.id}/validations", headers=op, json={"selling_price": "999.00"}
    )
    ok = write(api_client, op, product, {**CLEAN, "body": "Only ₹999"}).json()
    bad = write(api_client, op, product, {**CLEAN, "body": "Only ₹899"}).json()
    assert (ok["blocked"], bad["blocked"]) == (False, True)


def test_saving_and_reviewing_are_audited(
    api_client: TestClient,
    op: dict[str, str],
    admin: dict[str, str],
    product: Product,
    db_session: Session,
) -> None:
    v1 = write(api_client, op, product, CLEAN).json()
    review(api_client, admin, v1["id"])
    actions = db_session.scalars(
        select(AuditEvent.action).where(AuditEvent.action.like("marketing.%"))
    ).all()
    assert sorted(actions) == ["marketing.draft_reviewed", "marketing.draft_saved"]


def test_price_change_before_approval_is_rechecked(
    api_client: TestClient, op: dict[str, str], admin: dict[str, str], product: Product
) -> None:
    base = f"/api/v1/products/{product.id}/validations"
    api_client.post(base, headers=op, json={"selling_price": "999.00"})
    draft = write(api_client, op, product, {**CLEAN, "body": "Only ₹999"}).json()
    assert draft["blocked"] is False
    api_client.post(base, headers=op, json={"selling_price": "1299.00"})
    r = review(api_client, admin, draft["id"])
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "The product facts or the content rules changed: this version now has problems to fix"
    )
    latest = api_client.get(f"/api/v1/products/{product.id}/marketing", headers=op).json()
    again = latest["drafts"]["product_copy"]
    assert again["status"] == "draft" and again["blocked"] is True
    assert "price_mismatch" in {f["rule"] for f in again["findings"]}


def test_approval_refreshes_findings_from_older_rules(
    api_client: TestClient,
    op: dict[str, str],
    admin: dict[str, str],
    product: Product,
    db_session: Session,
) -> None:
    from app.models import MarketingDraft

    draft = write(api_client, op, product, CLEAN).json()
    row = db_session.get(MarketingDraft, draft["id"])
    assert row is not None
    row.rules_version = "marketing-rules-v1"
    db_session.commit()
    r = review(api_client, admin, draft["id"])
    assert r.status_code == 200, r.text
    assert r.json()["rules_version"] == "marketing-rules-v2"


def test_supplier_description_cannot_unlock_a_claim(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    product.description = "Bestseller. Guaranteed quality. Hurry, limited stock!"
    db_session.commit()
    body = write(
        api_client, op, product, {**CLEAN, "body": "Our bestseller, guaranteed. Hurry!"}
    ).json()
    assert body["blocked"] is True
    assert {"social_proof", "guarantee", "urgency"} <= {f["rule"] for f in body["findings"]}
