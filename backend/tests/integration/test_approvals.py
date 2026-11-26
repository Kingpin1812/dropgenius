"""Approval service: payload hashing, idempotent requests, guarded decisions, execute-once."""

from typing import Any

import pytest
from alembic import command
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Approval, AuditEvent, Product, User, WorkflowRun
from app.workflows import approvals
from tests.conftest import MakeUser
from tests.db_fixtures import alembic_config

pytestmark = pytest.mark.integration

PAYLOAD: dict[str, Any] = {"product_id": "p1", "selling_price": "999.00", "offer_id": "o1"}


@pytest.fixture
def run(db_session: Session) -> WorkflowRun:
    product = Product(name="Neck fan", status="approved")
    db_session.add(product)
    db_session.flush()
    r = WorkflowRun(kind="product_pipeline", product_id=product.id, status="running")
    db_session.add(r)
    db_session.flush()
    return r


@pytest.fixture
def admin(make_user: MakeUser) -> User:
    return make_user(role="admin", email="boss@example.com")


def test_hash_is_stable_across_key_order() -> None:
    a = approvals.payload_hash({"b": 1, "a": "x"})
    b = approvals.payload_hash({"a": "x", "b": 1})
    assert a == b and len(a) == 64
    assert approvals.payload_hash({"a": "y", "b": 1}) != a


def test_request_is_idempotent_and_audited(
    db_session: Session, run: WorkflowRun, admin: User
) -> None:
    first = approvals.request_approval(
        db_session, run, "mark_ready_for_listing", PAYLOAD, actor=admin
    )
    second = approvals.request_approval(
        db_session, run, "mark_ready_for_listing", dict(reversed(PAYLOAD.items())), actor=admin
    )
    assert first.id == second.id
    assert first.status == "pending" and first.payload_hash == approvals.payload_hash(PAYLOAD)
    assert db_session.scalar(select(func.count()).select_from(Approval)) == 1
    actions = db_session.scalars(select(AuditEvent.action)).all()
    assert actions.count("approval.requested") == 1


def test_decision_with_the_wrong_hash_is_refused(
    db_session: Session, run: WorkflowRun, admin: User
) -> None:
    a = approvals.request_approval(db_session, run, "mark_ready_for_listing", PAYLOAD, actor=admin)
    with pytest.raises(approvals.HashMismatch):
        approvals.decide(db_session, a, "approve", "Looks right", "0" * 64, actor=admin)
    assert a.status == "pending"


def test_deciding_twice_is_refused(db_session: Session, run: WorkflowRun, admin: User) -> None:
    a = approvals.request_approval(db_session, run, "mark_ready_for_listing", PAYLOAD, actor=admin)
    approvals.decide(db_session, a, "approve", "Looks right", a.payload_hash, actor=admin)
    assert (a.status, a.decided_by_id, a.reason) == ("approved", admin.id, "Looks right")
    assert a.decided_at is not None
    with pytest.raises(approvals.AlreadyDecided):
        approvals.decide(db_session, a, "reject", "Changed my mind", a.payload_hash, actor=admin)


def test_execution_is_claimed_once(db_session: Session, run: WorkflowRun, admin: User) -> None:
    a = approvals.request_approval(db_session, run, "mark_ready_for_listing", PAYLOAD, actor=admin)
    assert approvals.claim_execution(db_session, a) is False  # not approved yet
    approvals.decide(db_session, a, "approve", "Looks right", a.payload_hash, actor=admin)
    assert approvals.claim_execution(db_session, a) is True
    assert approvals.claim_execution(db_session, a) is False
    db_session.refresh(a)
    assert a.executed_at is not None


def test_mark_stale(db_session: Session, run: WorkflowRun, admin: User) -> None:
    a = approvals.request_approval(db_session, run, "mark_ready_for_listing", PAYLOAD, actor=admin)
    approvals.decide(db_session, a, "approve", "Looks right", a.payload_hash, actor=admin)
    approvals.mark_stale(db_session, a, actor=admin)
    assert a.status == "stale"
    assert approvals.claim_execution(db_session, a) is False


def test_migration_roundtrip_includes_0007(test_database_url: str) -> None:
    cfg = alembic_config(test_database_url)
    command.downgrade(cfg, "0006")
    command.upgrade(cfg, "head")
