"""Double-click races: two real sessions, two threads, really committing.

The usual `db_session` fixture runs everything in one rolled-back transaction, which
cannot show a race. These tests commit to the test database and clean up after
themselves.
"""

import threading
import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import hash_password
from app.models import AuditEvent, Product, ProductCandidate, ResearchRun, User
from app.research import service
from app.schemas.research import ResearchRunCreate

pytestmark = pytest.mark.integration

SETTINGS = Settings(_env_file=None, app_env="test")  # type: ignore[call-arg]


@pytest.fixture
def committed_user(test_engine: Engine) -> Iterator[User]:
    """A committed operator; everything it created is deleted afterwards."""
    with Session(test_engine, expire_on_commit=False) as db:
        user = User(
            email=f"race-{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("correct horse battery"),
            role="operator",
        )
        db.add(user)
        db.commit()
        db.expunge(user)
    try:
        yield user
    finally:
        with Session(test_engine) as db:
            runs = select(ResearchRun.id).where(ResearchRun.created_by_id == user.id)
            db.execute(delete(ProductCandidate).where(ProductCandidate.run_id.in_(runs)))
            db.execute(delete(ResearchRun).where(ResearchRun.created_by_id == user.id))
            db.execute(delete(Product).where(Product.created_by_id == user.id))
            db.execute(delete(AuditEvent).where(AuditEvent.actor_user_id == user.id))
            db.execute(delete(User).where(User.id == user.id))
            db.commit()


def run_twice(engine: Engine, action: Callable[[Session], Any]) -> list[str]:
    """Run `action` in two threads at the same moment, each in its own session.

    Returns each thread's outcome: "ok" or the exception class name.
    """
    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        with Session(engine) as db:
            barrier.wait()
            try:
                action(db)
                db.commit()
                result = "ok"
            except Exception as exc:  # noqa: BLE001 - the outcome is what we assert on
                db.rollback()
                result = type(exc).__name__
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return sorted(outcomes)


def test_two_simultaneous_starts_create_one_run(
    test_engine: Engine, committed_user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_recover = service.recover_interrupted_runs

    def slow_recover(db: Session, *, boot_id: str) -> int:
        time.sleep(0.2)  # widen the gap between "is a run active?" and the insert
        return real_recover(db, boot_id=boot_id)

    monkeypatch.setattr(service, "recover_interrupted_runs", slow_recover)
    params = ResearchRunCreate(use_trends=False, manual_topics=["Yoga Mat"])

    def start(db: Session) -> None:
        actor = db.get(User, committed_user.id)
        assert actor is not None
        service.start_run(
            db, params=params, actor=actor, settings=SETTINGS, request_id=None, boot_id="b"
        )

    assert run_twice(test_engine, start) == ["RunConflict", "ok"]
    with Session(test_engine) as db:
        runs = db.scalars(
            select(ResearchRun).where(ResearchRun.created_by_id == committed_user.id)
        ).all()
    assert len(runs) == 1


def test_two_simultaneous_shortlists_create_one_product(
    test_engine: Engine, committed_user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = f"Race Lamp {uuid.uuid4().hex[:6]}"
    with Session(test_engine) as db:
        run = ResearchRun(status="completed", params={}, created_by_id=committed_user.id)
        db.add(run)
        db.flush()
        cand = ProductCandidate(
            run_id=run.id,
            name=name,
            normalized_key=name.lower(),
            origin="manual",
            score=10,
            score_breakdown={},
            score_version="research-score-v1",
            confidence="low",
            warnings=[],
        )
        db.add(cand)
        db.commit()
        cand_id = cand.id

    real_audit = service.record_audit

    def slow_audit(*args: Any, **kwargs: Any) -> Any:
        time.sleep(0.2)  # widen the gap between the status check and the commit
        return real_audit(*args, **kwargs)

    monkeypatch.setattr(service, "record_audit", slow_audit)

    def shortlist(db: Session) -> None:
        actor = db.get(User, committed_user.id)
        candidate = db.get(ProductCandidate, cand_id)
        assert actor is not None and candidate is not None
        service.shortlist_candidate(db, candidate, actor=actor, request_id=None)

    assert run_twice(test_engine, shortlist) == ["CandidateAlreadyShortlisted", "ok"]
    with Session(test_engine) as db:
        products = db.scalars(select(Product).where(Product.name == name)).all()
    assert len(products) == 1
