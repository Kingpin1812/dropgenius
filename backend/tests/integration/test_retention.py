"""Retention rules: only old non-business data goes, and only with --apply."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.cli import run_prune
from app.core.config import Settings
from app.models import AuditEvent, AuthSession, EvalRun, Product, User, WorkflowRun
from app.services import retention
from app.workflows.runner import Checkpoints
from tests.conftest import MakeUser

pytestmark = pytest.mark.integration

NOW = datetime.now(UTC)
OLD = NOW - timedelta(days=400)
SETTINGS = Settings(_env_file=None)


@pytest.fixture(scope="module")
def checkpoint_tables(test_database_url: str) -> None:
    """LangGraph's own tables, created the way the app does at startup (before any test
    transaction is open: its setup waits for open snapshots)."""
    Checkpoints(test_database_url).setup()


def add_checkpoint(db: Session, thread_id: str) -> None:
    db.execute(
        text(
            "INSERT INTO checkpoints (thread_id, checkpoint_ns, checkpoint_id, checkpoint) "
            "VALUES (:t, '', :c, '{}'::jsonb)"
        ),
        {"t": thread_id, "c": uuid.uuid4().hex},
    )


def run(db: Session, user: User, status: str, updated: datetime) -> WorkflowRun:
    product = Product(name=f"Fan {uuid.uuid4().hex[:6]}", status="shortlisted")
    db.add(product)
    db.flush()
    wr = WorkflowRun(
        kind="product_pipeline",
        product_id=product.id,
        status=status,
        selling_price=Decimal("999.00"),
        resume_count=0,
        created_by_id=user.id,
        updated_at=updated,
    )
    db.add(wr)
    db.flush()
    add_checkpoint(db, str(wr.id))
    return wr


@pytest.fixture
def seeded(checkpoint_tables: None, db_session: Session, make_user: MakeUser) -> dict[str, object]:
    user = make_user(role="admin")
    db = db_session
    db.add_all(
        [
            AuthSession(user_id=user.id, token_hash=uuid.uuid4().hex, expires_at=OLD),
            AuthSession(
                user_id=user.id, token_hash=uuid.uuid4().hex, expires_at=NOW + timedelta(hours=8)
            ),
            AuditEvent(
                action="incident.opened",
                entity_type="incident",
                entity_id="k1",
                created_at=OLD,
                details={},
            ),
            AuditEvent(
                action="incident.resolved",
                entity_type="incident",
                entity_id="k1",
                created_at=OLD + timedelta(hours=1),
                details={},
            ),
            AuditEvent(
                action="incident.opened",
                entity_type="incident",
                entity_id="k2",
                created_at=NOW,
                details={},
            ),
            AuditEvent(
                action="approval.decided",
                entity_type="approval",
                entity_id="a1",
                created_at=OLD,
                details={},
            ),
            EvalRun(
                agent="marketing_copy",
                dataset_version="v1",
                mode="replay",
                status="completed",
                finished_at=OLD,
                report={"cases": []},
                metrics={"x": 1},
            ),
            EvalRun(
                agent="marketing_copy",
                dataset_version="v1",
                mode="replay",
                status="completed",
                finished_at=NOW,
                report={"cases": []},
            ),
        ]
    )
    db.flush()
    old_done = run(db, user, "completed", OLD)
    waiting = run(db, user, "waiting_approval", OLD)  # still active: never pruned
    recent = run(db, user, "failed", NOW)
    db.commit()  # saved, so a preview's rollback keeps it (the test transaction still ends it)
    return {"old_done": old_done, "waiting": waiting, "recent": recent}


def counts(db: Session) -> dict[str, int]:
    return {c.name: c.count for c in retention.preview(db, SETTINGS, NOW)}


def test_preview_counts_without_deleting(db_session: Session, seeded: dict[str, object]) -> None:
    before = db_session.scalar(select(func.count()).select_from(AuthSession))
    assert counts(db_session) == {
        "sessions": 1,
        "incidents": 2,
        "eval_reports": 1,
        "checkpoints": 1,
    }
    assert db_session.scalar(select(func.count()).select_from(AuthSession)) == before


def test_apply_removes_only_old_rows(db_session: Session, seeded: dict[str, object]) -> None:
    removed = {c.name: c.count for c in retention.apply(db_session, SETTINGS, NOW)}
    assert removed == {"sessions": 1, "incidents": 2, "eval_reports": 1, "checkpoints": 1}
    assert counts(db_session) == {
        "sessions": 0,
        "incidents": 0,
        "eval_reports": 0,
        "checkpoints": 0,
    }


def test_prune_keeps_business_records_and_active_runs(
    db_session: Session, seeded: dict[str, object]
) -> None:
    runs_before = db_session.scalar(select(func.count()).select_from(WorkflowRun))
    products_before = db_session.scalar(select(func.count()).select_from(Product))
    retention.apply(db_session, SETTINGS, NOW)
    assert db_session.scalar(select(func.count()).select_from(WorkflowRun)) == runs_before
    assert db_session.scalar(select(func.count()).select_from(Product)) == products_before
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.action == "approval.decided")
        )
        == 1
    )
    left = {str(r) for r in db_session.scalars(text("SELECT DISTINCT thread_id FROM checkpoints"))}
    waiting = seeded["waiting"]
    recent = seeded["recent"]
    assert isinstance(waiting, WorkflowRun) and isinstance(recent, WorkflowRun)
    assert {str(waiting.id), str(recent.id)} <= left
    old_done = seeded["old_done"]
    assert isinstance(old_done, WorkflowRun) and str(old_done.id) not in left


def test_eval_report_body_dropped_summary_kept(
    db_session: Session, seeded: dict[str, object]
) -> None:
    retention.apply(db_session, SETTINGS, NOW)
    old = db_session.scalars(select(EvalRun).where(EvalRun.finished_at == OLD)).one()
    assert old.report is None and old.metrics == {"x": 1} and old.status == "completed"


def test_cli_prune_is_dry_run_by_default_and_apply_is_audited(
    db_session: Session, seeded: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_prune(db_session, SETTINGS, apply=False) == 0
    assert "Would remove" in capsys.readouterr().out
    assert counts(db_session)["sessions"] == 1
    assert run_prune(db_session, SETTINGS, apply=True) == 0
    assert "Removed" in capsys.readouterr().out
    audit = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "retention.pruned")
    ).one()
    assert audit.details["sessions"] == 1


def test_open_incidents_are_kept_however_old(checkpoint_tables: None, db_session: Session) -> None:
    # Review finding: pruning an old but still-open incident made the Observer open it
    # again and send a second notification.
    db = db_session
    db.add_all(
        [
            AuditEvent(
                action="incident.opened",
                entity_type="incident",
                entity_id="still-open",
                created_at=OLD,
                details={},
            ),
            AuditEvent(
                action="incident.opened",
                entity_type="incident",
                entity_id="closed",
                created_at=OLD,
                details={},
            ),
            AuditEvent(
                action="incident.resolved",
                entity_type="incident",
                entity_id="closed",
                created_at=OLD + timedelta(days=1),
                details={},
            ),
        ]
    )
    db.flush()
    removed = {c.name: c.count for c in retention.apply(db, SETTINGS, NOW)}
    assert removed["incidents"] == 2
    left = db.scalars(
        select(AuditEvent.entity_id).where(AuditEvent.entity_type == "incident")
    ).all()
    assert left == ["still-open"]
