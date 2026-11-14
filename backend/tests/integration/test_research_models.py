import pytest
from alembic import command
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import CandidateEvidence, ProductCandidate, ResearchRun
from tests.db_fixtures import alembic_config

pytestmark = pytest.mark.integration


def _candidate(run: ResearchRun, **kw: object) -> ProductCandidate:
    data: dict[str, object] = {
        "run_id": run.id,
        "name": "Neck fan",
        "normalized_key": "neck fan",
        "origin": "manual",
        "score": 10,
        "score_breakdown": {},
        "score_version": "research-score-v1",
        "confidence": "low",
    }
    data.update(kw)
    return ProductCandidate(**data)


def test_research_tables_exist(db_session: Session) -> None:
    names = set(inspect(db_session.connection()).get_table_names())
    assert {"research_runs", "product_candidates", "candidate_evidence"} <= names


def test_run_status_check_constraint(db_session: Session) -> None:
    db_session.add(ResearchRun(status="paused", params={}))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_run_defaults(db_session: Session) -> None:
    run = ResearchRun(params={"geo": "IN"})
    db_session.add(run)
    db_session.flush()
    db_session.refresh(run)
    assert run.status == "queued"
    assert run.connector_status == {}
    assert run.warnings == []


def test_candidate_score_range_check(db_session: Session) -> None:
    run = ResearchRun(params={})
    db_session.add(run)
    db_session.flush()
    db_session.add(_candidate(run, score=101))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_evidence_cascades_with_run(db_session: Session) -> None:
    from datetime import UTC, datetime

    run = ResearchRun(params={})
    db_session.add(run)
    db_session.flush()
    cand = _candidate(run)
    db_session.add(cand)
    db_session.flush()
    db_session.add(
        CandidateEvidence(
            candidate_id=cand.id,
            connector="searxng",
            title="t",
            url="https://example.com",
            retrieved_at=datetime.now(UTC),
        )
    )
    db_session.flush()
    db_session.delete(run)
    db_session.flush()
    db_session.expire_all()
    assert db_session.scalars(select(ProductCandidate)).all() == []
    assert db_session.scalars(select(CandidateEvidence)).all() == []


def test_migration_roundtrip_includes_0002(test_database_url: str) -> None:
    cfg = alembic_config(test_database_url)
    command.downgrade(cfg, "0001")
    command.upgrade(cfg, "head")
