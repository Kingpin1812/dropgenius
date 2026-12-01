"""Evaluation runs over the API: saved, read by anyone signed in, started only by admins."""

import json
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session_scope
from app.api.v1.evals import optional_llm_provider
from app.core.config import Settings
from app.evals.baseline import baseline_from
from app.evals.datasets import load_dataset
from app.evals.files import save_baseline, save_recording
from app.evals.providers import ReplayProvider
from app.evals.runner import run_dataset
from app.models import AuditEvent, EvalRun
from app.services import evals as eval_service
from tests.conftest import Login, MakeUser
from tests.fakes import FakeProvider

pytestmark = pytest.mark.integration

MODEL = "llama3.2:latest"
GOOD = {
    "name": "USB Neck Fan",
    "category": "Fans",
    "features": [{"feature": "3 speeds", "quote": "3 speed settings"}],
    "missing_information": [],
}
TEXT = "USB Neck Fan with 3 speed settings."
DATASET = {
    "name": "tiny",
    "agent": "product_extraction",
    "version": "v1",
    "description": "test",
    "thresholds": {"schema_valid": {"min_rate": 1.0, "critical": True}},
    "cases": [
        {"id": "fan_ok", "input": {"text": TEXT}, "expect": {"name_contains": "neck fan"}},
        {"id": "fan_two", "critical": True, "input": {"text": TEXT}, "expect": {}},
    ],
}


@pytest.fixture
def evals_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    path = tmp_path / "datasets" / "product_extraction" / "v1.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(DATASET), encoding="utf-8")
    loaded = load_dataset("product_extraction")
    recorded = {"fan_ok": [GOOD], "fan_two": [GOOD]}
    save_recording(loaded, MODEL, recorded)
    replay = ReplayProvider(recorded, model=MODEL)
    report = run_dataset(loaded, replay, Settings(_env_file=None), "replay")
    save_baseline(baseline_from(report, loaded.dataset.thresholds))
    return tmp_path


@pytest.fixture
def admin(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="admin", email="boss@example.com")
    return login("boss@example.com")


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


@pytest.fixture
def viewer(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="viewer", email="view@example.com")
    return login("view@example.com")


@pytest.fixture
def wired(api_client: TestClient, db_session: Session) -> Iterator[TestClient]:
    app: Any = api_client.app
    app.dependency_overrides[get_session_scope] = lambda: lambda: nullcontext(db_session)
    app.dependency_overrides[optional_llm_provider] = lambda: FakeProvider(GOOD)
    yield api_client


def start(client: TestClient, headers: dict[str, str], mode: str = "replay") -> Any:
    return client.post(
        "/api/v1/evals/runs", headers=headers, json={"agent": "product_extraction", "mode": mode}
    )


def test_replay_run_saved_and_listed(
    wired: TestClient, admin: dict[str, str], viewer: dict[str, str], evals_dir: Path
) -> None:
    r = start(wired, admin)
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["status"], body["mode"], body["blocking"], body["case_count"]) == (
        "completed",
        "replay",
        False,
        2,
    )
    listed = wired.get("/api/v1/evals/runs", headers=viewer).json()
    assert [run["id"] for run in listed] == [body["id"]]


def test_run_detail_has_cases_and_comparison(
    wired: TestClient, admin: dict[str, str], evals_dir: Path
) -> None:
    run_id = start(wired, admin).json()["id"]
    detail = wired.get(f"/api/v1/evals/runs/{run_id}", headers=admin).json()
    assert [c["case_id"] for c in detail["cases"]] == ["fan_ok", "fan_two"]
    assert detail["comparison"]["blocking"] is False
    assert detail["dataset_sha256"] == load_dataset("product_extraction").sha256


def test_missing_recording_is_a_failed_run(
    wired: TestClient, admin: dict[str, str], evals_dir: Path
) -> None:
    for f in (evals_dir / "recordings").rglob("*.json"):
        f.unlink()
    body = start(wired, admin).json()
    assert body["status"] == "failed" and "No recording" in body["error"]


def test_operator_cannot_start_run(wired: TestClient, op: dict[str, str], evals_dir: Path) -> None:
    assert start(wired, op).status_code == 403


def test_viewer_can_read_datasets(wired: TestClient, viewer: dict[str, str]) -> None:
    datasets = wired.get("/api/v1/evals/datasets", headers=viewer).json()
    assert {d["agent"] for d in datasets} == {
        "product_extraction",
        "trend_candidates",
        "marketing_copy",
    }
    assert all(len(d["sha256"]) == 64 and d["case_count"] >= 1 for d in datasets)


def test_live_run_with_fake_provider_completes(
    wired: TestClient, admin: dict[str, str], evals_dir: Path, db_session: Session
) -> None:
    r = start(wired, admin, "live")
    assert r.status_code == 202, r.text
    run = db_session.get(EvalRun, r.json()["id"])
    assert run is not None
    db_session.refresh(run)
    assert (run.status, run.mode, run.model, run.blocking) == ("completed", "live", MODEL, False)
    assert not eval_service.LIVE_LOCK.locked()


def test_live_run_disabled_is_503(
    wired: TestClient, admin: dict[str, str], evals_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app: Any = wired.app
    monkeypatch.setattr(app.state.settings, "agents_enabled", False)
    assert start(wired, admin, "live").status_code == 503


def test_live_run_without_model_is_503(
    wired: TestClient, admin: dict[str, str], evals_dir: Path
) -> None:
    app: Any = wired.app
    app.dependency_overrides[optional_llm_provider] = lambda: None
    r = start(wired, admin, "live")
    assert r.status_code == 503 and "Ollama" in r.json()["detail"]


def test_second_live_run_is_409(wired: TestClient, admin: dict[str, str], evals_dir: Path) -> None:
    assert eval_service.LIVE_LOCK.acquire(blocking=False)  # a live run is in progress
    try:
        r = start(wired, admin, "live")
        assert r.status_code == 409 and "already running" in r.json()["detail"]
    finally:
        eval_service.LIVE_LOCK.release()


def test_interrupted_run_is_failed_after_restart(
    wired: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    stale = EvalRun(
        agent="product_extraction",
        dataset_version="v1",
        mode="live",
        status="running",
        executor_id="an-earlier-boot",
    )
    db_session.add(stale)
    db_session.commit()
    listed = wired.get("/api/v1/evals/runs", headers=admin).json()
    assert listed[0]["status"] == "failed" and "restarted" in listed[0]["error"]


def test_unknown_agent_is_422(wired: TestClient, admin: dict[str, str]) -> None:
    r = wired.post("/api/v1/evals/runs", headers=admin, json={"agent": "nope", "mode": "replay"})
    assert r.status_code == 422


def test_audit_events_written(
    wired: TestClient, admin: dict[str, str], evals_dir: Path, db_session: Session
) -> None:
    start(wired, admin)
    actions = db_session.scalars(
        select(AuditEvent.action).where(AuditEvent.action.like("eval.%"))
    ).all()
    assert sorted(actions) == ["eval.run_finished", "eval.run_started"]


def test_lock_released_when_starting_fails(
    wired: TestClient, admin: dict[str, str], evals_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Review finding: an error after the lock was taken left it held until a restart.
    from app.api.v1 import evals as route

    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(route.EvalRunOut, "model_validate", broken)
    with pytest.raises(RuntimeError):
        start(wired, admin, "live")
    assert not eval_service.LIVE_LOCK.locked()


def test_unsaved_live_result_is_marked_failed(
    wired: TestClient,
    admin: dict[str, str],
    evals_dir: Path,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("db gone")

    monkeypatch.setattr(eval_service, "_finish", broken)
    r = start(wired, admin, "live")
    run = db_session.get(EvalRun, r.json()["id"])
    assert run is not None
    db_session.refresh(run)
    assert run.status == "failed" and "Could not save" in (run.error or "")
    assert not eval_service.LIVE_LOCK.locked()
