"""Observer service + API: incidents open and resolve as audit rows, business data is
never touched, GETs never write, and only admins can trigger an evaluation."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Approval, AuditEvent, Product, User, WorkflowRun
from app.observability.metrics import EVENTS
from app.observer.rules import Thresholds
from app.observer.service import Observer
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def quiet_event_log() -> None:
    """Provider calls made by earlier tests in this process must not become findings."""
    EVENTS.clear()


class RecordingNotifier:
    channel = "dry_run"

    def __init__(self) -> None:
        self.messages: list[str] = []

    def send(self, text: str) -> bool:
        self.messages.append(text)
        return True


def failed_run(db: Session, user: User) -> WorkflowRun:
    product = Product(name=f"Fan {uuid.uuid4().hex[:6]}", status="shortlisted")
    db.add(product)
    db.flush()
    run = WorkflowRun(
        kind="product_pipeline",
        product_id=product.id,
        status="failed",
        error="Save pricing settings first",
        selling_price=Decimal("999.00"),
        resume_count=0,
        created_by_id=user.id,
    )
    db.add(run)
    db.flush()
    return run


def make_observer(db: Session, notifier: RecordingNotifier, **kw: Any) -> Observer:
    return Observer(
        session_factory=lambda: _Unclosed(db),  # type: ignore[arg-type,return-value]
        notifier=notifier,
        thresholds=Thresholds(),
        dependency_checks=kw.get("deps", lambda: {"postgres": "ok", "redis": "ok"}),
        traces_for=kw.get("traces", lambda run_id: ["f" * 32]),
        clock=lambda: datetime.now(UTC),
    )


class _Unclosed:
    """The rollback test session, but `close()` must not end it."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def __getattr__(self, name: str) -> Any:
        return getattr(self._db, name)

    def close(self) -> None:
        return None


def counts(db: Session) -> tuple[int, int, int]:
    return (
        db.scalar(select(func.count()).select_from(Product)) or 0,
        db.scalar(select(func.count()).select_from(WorkflowRun)) or 0,
        db.scalar(select(func.count()).select_from(Approval)) or 0,
    )


def test_failed_run_opens_one_incident_then_it_resolves(
    db_session: Session, make_user: MakeUser
) -> None:
    user = make_user(role="operator")
    run = failed_run(db_session, user)
    notifier = RecordingNotifier()
    observer = make_observer(db_session, notifier)
    business_before = counts(db_session)

    first = observer.run_once()
    assert (first.opened, first.resolved) == (1, 0)
    again = observer.run_once()  # same condition: no duplicate incident, no new message
    assert (again.opened, again.resolved) == (0, 0)
    assert len(notifier.messages) == 1 and "A workflow run failed" in notifier.messages[0]
    assert "f" * 32 in notifier.messages[0]

    opened = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "incident.opened")
    ).all()
    assert len(opened) == 1
    assert opened[0].details["run_ids"] == [str(run.id)]
    assert opened[0].actor_user_id is None

    run.updated_at = datetime.now(UTC) - timedelta(hours=2)  # out of the window
    db_session.flush()
    later = observer.run_once()
    assert (later.opened, later.resolved) == (0, 1)
    # Review finding: the run is still failed; it only left the window. No "RESOLVED" message.
    assert len(notifier.messages) == 1
    resolved = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "incident.resolved")
    ).one()
    assert resolved.details["resolved_reason"] == "no longer in the time window"
    assert counts(db_session) == business_before  # the Observer never changes business data
    db_session.refresh(run)
    assert (run.status, run.error) == ("failed", "Save pricing settings first")


def test_dependency_probe_failure_is_critical(db_session: Session) -> None:
    notifier = RecordingNotifier()
    observer = make_observer(
        db_session, notifier, deps=lambda: {"postgres": "ok", "redis": "error: ConnectionError"}
    )
    assert observer.run_once().opened == 1
    assert notifier.messages[0].startswith("[DropGenius] CRITICAL: redis is unreachable")


def test_database_outage_is_reported_once_and_survived() -> None:
    notifier = RecordingNotifier()

    def broken() -> Session:
        raise ConnectionError("db down")

    observer = Observer(
        session_factory=broken,
        notifier=notifier,
        dependency_checks=lambda: {"postgres": "error: OperationalError"},
    )
    assert observer.run_once().opened == 0
    assert observer.run_once().opened == 0
    assert observer.last_status == "error"
    assert len(notifier.messages) == 1 and "cannot reach the database" in notifier.messages[0]


@pytest.fixture
def wired(api_client: TestClient, db_session: Session) -> TestClient:
    notifier = RecordingNotifier()
    app = api_client.app  # type: ignore[attr-defined]
    app.state.observer = make_observer(db_session, notifier)
    return api_client


def test_api_roles_and_reads_never_write(
    wired: TestClient, db_session: Session, make_user: MakeUser, login: Login
) -> None:
    admin_user = make_user(role="admin", email="obs-admin@example.com")
    make_user(role="operator", email="obs-op@example.com")
    make_user(role="viewer", email="obs-viewer@example.com")
    admin, op = login("obs-admin@example.com"), login("obs-op@example.com")
    viewer = login("obs-viewer@example.com")
    failed_run(db_session, admin_user)

    assert wired.get("/api/v1/observer/incidents", headers=viewer).status_code == 403
    assert wired.post("/api/v1/observer/evaluate", headers=op).status_code == 403
    assert wired.get("/api/v1/observer/incidents", headers=op).json() == []  # GET wrote nothing

    r = wired.post("/api/v1/observer/evaluate", headers=admin)
    assert r.status_code == 200 and r.json()["opened"] == 1
    [incident] = wired.get("/api/v1/observer/incidents", headers=op).json()
    assert (incident["rule"], incident["status"], incident["severity"]) == (
        "workflow_failed",
        "open",
        "warning",
    )
    assert incident["trace_ids"] == ["f" * 32]
    st = wired.get("/api/v1/observer/status", headers=op).json()
    assert st["open_incidents"] == 1 and st["notifier"] == "dry_run"
    assert st["last_status"] == "ok"
    assert wired.get("/api/v1/observer/incidents?status=bogus", headers=op).status_code == 422


def test_lifespan_runs_the_loop_and_stops_it(monkeypatch: pytest.MonkeyPatch) -> None:
    import time

    from app.core.config import Settings
    from app.main import create_app

    monkeypatch.setattr("app.workflows.runner.Checkpoints.setup", lambda self: None)
    app = create_app(Settings(_env_file=None, app_env="test", observer_interval_seconds=1))
    calls: list[int] = []
    monkeypatch.setattr(app.state.observer, "run_once", lambda: calls.append(1))
    with TestClient(app):
        assert app.state.observer_running is True
        deadline = time.monotonic() + 5
        while not calls and time.monotonic() < deadline:
            time.sleep(0.1)
    assert calls and app.state.observer_running is False

    off = create_app(Settings(_env_file=None, app_env="test", observer_interval_seconds=0))
    with TestClient(off):
        assert off.state.observer_running is False


def test_an_evaluation_is_one_trace_kept_out_of_langfuse(db_session: Session) -> None:
    from app.observability.tracing import export_to_langfuse
    from tests.otel import by_name, captured_spans

    spans = captured_spans()
    make_observer(db_session, RecordingNotifier()).run_once()
    root = by_name(spans.get_finished_spans(), "observer evaluate")
    assert root.parent is None
    assert root.instrumentation_scope is not None
    assert root.instrumentation_scope.name == "dropgenius.observer"
    assert export_to_langfuse(root) is False  # every 60 s would flood Langfuse


def test_a_burst_of_failures_sends_one_spike_message(
    db_session: Session, make_user: MakeUser
) -> None:
    user = make_user(role="operator")
    for _ in range(4):
        failed_run(db_session, user)
    notifier = RecordingNotifier()
    result = make_observer(db_session, notifier).run_once()
    assert result.opened == 5  # 4 per-run incidents + the spike, all recorded
    assert len(notifier.messages) == 1
    assert "Workflow failures are spiking" in notifier.messages[0]


def test_old_open_incident_is_listed_and_not_reopened(
    db_session: Session, make_user: MakeUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Review finding: the list read the OLDEST rows, so new incidents vanished after 2000
    # rows, and an old open one could be opened (and announced) again.
    from app.observer import service

    user = make_user(role="operator")
    run = failed_run(db_session, user)
    notifier = RecordingNotifier()
    observer = make_observer(db_session, notifier)
    observer.run_once()
    monkeypatch.setattr(service, "SCAN_LIMIT", 1)
    for i in range(3):  # newer incident rows push the open one out of the scan window
        service.record_audit(
            db_session,
            action="incident.resolved",
            actor_user_id=None,
            request_id=None,
            entity_type=service.ENTITY,
            entity_id=f"other-{i}",
            details={"rule": "provider_errors"},
        )
    db_session.flush()
    listed = service.list_incidents(db_session, status="open")
    assert [i.run_ids for i in listed] == [[str(run.id)]]
    again = observer.run_once()
    assert again.opened == 0 and len(notifier.messages) == 1
