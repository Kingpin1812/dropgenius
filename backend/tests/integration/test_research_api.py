import json
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import get_research_connectors, get_research_llm_provider, get_session_scope
from app.llm.errors import ProviderUnavailable
from app.models import AuditEvent, Product, ProductCandidate, ResearchRun
from app.research.service import ResearchConnectors
from app.research.types import ConnectorHealth, ConnectorResult, EvidenceItem, TrendTopic
from tests.conftest import Login, MakeUser
from tests.fakes import FakeProvider

pytestmark = pytest.mark.integration

RUNS = "/api/v1/research/runs"
NOW = datetime.now(UTC)
KEY = "AIza-TEST-KEY"


class FakeTrends:
    name = "google_trends"

    def __init__(self, result: ConnectorResult) -> None:
        self.result = result

    def health_check(self) -> ConnectorHealth:
        return ConnectorHealth(name=self.name, status="configured", detail="Public feed, no key")

    def fetch_topics(self, *, geo: str, limit: int) -> ConnectorResult:
        return self.result.model_copy(update={"topics": self.result.topics[:limit]})


class FakeSearch:
    def __init__(self, name: str, status: str = "success", raises: Exception | None = None):
        self.name = name
        self.status = status
        self.raises = raises
        self.queries: list[str] = []

    def health_check(self) -> ConnectorHealth:
        if self.status == "not_configured":
            return ConnectorHealth(name=self.name, status="not_configured", detail="Set key")
        return ConnectorHealth(name=self.name, status="available", detail="ok")

    def search(self, query: str, *, geo: str, limit: int) -> ConnectorResult:
        self.queries.append(query)
        if self.raises:
            raise self.raises
        if self.status != "success":
            return ConnectorResult(
                connector=self.name,
                status=self.status,
                warnings=[f"{self.name} {self.status}"],  # type: ignore[arg-type]
            )
        slug = query.replace(" ", "-")
        item = EvidenceItem(
            connector=self.name,
            title=f"{query} on {self.name}",
            url=f"https://{self.name}.example.com/{slug}",
            published_at=NOW - timedelta(days=1),
            retrieved_at=NOW,
        )
        return ConnectorResult(connector=self.name, status="success", items=[item])


def trends(*topics: TrendTopic, status: str = "success") -> FakeTrends:
    return FakeTrends(
        ConnectorResult(connector="google_trends", status=status, topics=list(topics))
    )  # type: ignore[arg-type]


NECK_FAN_TOPIC = TrendTopic(
    title="portable neck fan",
    approx_traffic="20K+",
    news=[
        EvidenceItem(
            connector="google_trends",
            title="Portable neck fans sell out",
            url="https://news.example.com/neck-fans",
            retrieved_at=NOW,
        )
    ],
)
CRICKET_TOPIC = TrendTopic(title="city cricket final", approx_traffic="2000+")
LLM_OUT = {
    "topics": [
        {"index": 0, "product_related": True, "products": ["portable neck fan"]},
        {"index": 1, "product_related": False, "products": []},
    ]
}

Setup = Callable[..., TestClient]


@pytest.fixture
def research(api_client: TestClient, db_session: Session) -> Setup:
    def _setup(connectors: ResearchConnectors | None = None, provider: Any = None) -> TestClient:
        conns = connectors or ResearchConnectors(
            trends=trends(NECK_FAN_TOPIC, CRICKET_TOPIC),
            searxng=FakeSearch("searxng"),
            youtube=FakeSearch("youtube", status="not_configured"),
        )
        overrides = api_client.app.dependency_overrides  # type: ignore[attr-defined]
        overrides[get_session_scope] = lambda: lambda: nullcontext(db_session)
        overrides[get_research_connectors] = lambda: conns
        overrides[get_research_llm_provider] = lambda: provider
        return api_client

    return _setup


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


def start(client: TestClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    r = client.post(RUNS, headers=headers, json=body)
    assert r.status_code == 202, r.text
    run = client.get(f"{RUNS}/{r.json()['id']}", headers=headers).json()
    return run  # background task has run by the time TestClient returns


def test_trends_run_end_to_end_with_fakes(research: Setup, op: dict[str, str]) -> None:
    client = research(provider=FakeProvider(LLM_OUT))
    run = start(client, op, use_trends=True, max_candidates=3)
    assert run["status"] == "completed"
    assert run["connector_status"] == {
        "google_trends": "success",
        "searxng": "success",
        "youtube": "not_configured",
    }
    assert run["candidate_count"] == 1
    cands = client.get(f"{RUNS}/{run['id']}/candidates", headers=op).json()
    [c] = cands
    assert (c["name"], c["origin"], c["score_version"]) == (
        "portable neck fan",
        "trend",
        "research-score-v1",
    )
    assert c["score"] == sum(c["score_breakdown"].values())
    detail = client.get(f"/api/v1/research/candidates/{c['id']}", headers=op).json()
    urls = {e["url"] for e in detail["evidence"]}
    assert urls == {
        "https://news.example.com/neck-fans",
        "https://searxng.example.com/portable-neck-fan",
    }
    assert all(e["retrieved_at"] for e in detail["evidence"])


def test_manual_topics_run_without_llm(research: Setup, op: dict[str, str]) -> None:
    llm = FakeProvider(error=AssertionError("LLM must not be called"))
    client = research(provider=llm)
    run = start(client, op, use_trends=False, manual_topics=["Desk Lamp", "desk-lamp", "Yoga Mat"])
    assert run["status"] == "completed"
    assert llm.calls == 0
    names = [c["name"] for c in client.get(f"{RUNS}/{run['id']}/candidates", headers=op).json()]
    assert sorted(names) == ["Desk Lamp", "Yoga Mat"]  # duplicates merged
    assert "google_trends" not in run["connector_status"]


def test_run_continues_when_a_connector_fails(research: Setup, op: dict[str, str]) -> None:
    conns = ResearchConnectors(
        trends=trends(NECK_FAN_TOPIC),
        searxng=FakeSearch("searxng", status="unavailable"),
        youtube=FakeSearch("youtube"),
    )
    client = research(conns, provider=FakeProvider(LLM_OUT))
    run = start(client, op, use_trends=True)
    assert run["status"] == "completed"
    assert run["connector_status"]["searxng"] == "unavailable"
    assert "searxng unavailable" in run["warnings"]
    [c] = client.get(f"{RUNS}/{run['id']}/candidates", headers=op).json()
    detail = client.get(f"/api/v1/research/candidates/{c['id']}", headers=op).json()
    assert "https://youtube.example.com/portable-neck-fan" in {e["url"] for e in detail["evidence"]}


def test_trends_run_fails_cleanly_when_llm_unavailable(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    client = research(provider=FakeProvider(error=ProviderUnavailable("x")))
    run = start(client, op, use_trends=True)
    assert run["status"] == "failed"
    assert run["error"] == "AI model unavailable (ProviderUnavailable)"
    assert run["candidate_count"] == 0
    assert db_session.scalars(select(ProductCandidate)).all() == []


def test_llm_down_but_manual_topics_continue(research: Setup, op: dict[str, str]) -> None:
    client = research(provider=None)
    run = start(client, op, use_trends=True, manual_topics=["Yoga Mat"])
    assert run["status"] == "completed"
    assert any(w.startswith("AI model unavailable") for w in run["warnings"])
    assert run["candidate_count"] == 1


def test_no_candidates_found_is_completed_with_warning(research: Setup, op: dict[str, str]) -> None:
    out = {"topics": [{"index": 0, "product_related": False, "products": []}]}
    client = research(
        ResearchConnectors(
            trends=trends(CRICKET_TOPIC),
            searxng=FakeSearch("searxng"),
            youtube=FakeSearch("youtube"),
        ),
        provider=FakeProvider(out),
    )
    run = start(client, op, use_trends=True)
    assert run["status"] == "completed"
    assert "No product candidates found." in run["warnings"]


def test_second_run_conflicts_while_active(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    db_session.add(ResearchRun(status="running", params={}))
    db_session.flush()
    client = research(provider=FakeProvider(LLM_OUT))
    r = client.post(RUNS, headers=op, json={"use_trends": True})
    assert r.status_code == 409
    assert r.json() == {"detail": "A research run is already in progress."}


def test_stale_run_does_not_block_new_run(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    stale = ResearchRun(status="running", params={})
    db_session.add(stale)
    db_session.flush()
    db_session.execute(
        update(ResearchRun)
        .where(ResearchRun.id == stale.id)
        .values(updated_at=datetime.now(UTC) - timedelta(minutes=31))
    )
    client = research(provider=FakeProvider(LLM_OUT))
    assert client.post(RUNS, headers=op, json={"use_trends": True}).status_code == 202


def test_connector_status_never_contains_key(research: Setup, op: dict[str, str]) -> None:
    import httpx
    from pydantic import SecretStr

    from app.research.connectors.youtube import YouTubeConnector

    def leaky(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {req.url}")

    yt = YouTubeConnector(
        httpx.Client(transport=httpx.MockTransport(leaky)), api_key=SecretStr(KEY)
    )
    client = research(
        ResearchConnectors(trends=trends(), searxng=FakeSearch("searxng"), youtube=yt),
        provider=FakeProvider(LLM_OUT),
    )
    run = start(client, op, use_trends=False, manual_topics=["Yoga Mat"])
    assert KEY not in json.dumps(run)
    assert run["connector_status"]["youtube"] == "unavailable"


def test_crashing_source_does_not_fail_the_run(research: Setup, op: dict[str, str]) -> None:
    # Review finding: one broken source used to fail the whole run and lose all evidence.
    client = research(
        ResearchConnectors(
            trends=trends(),
            searxng=FakeSearch("searxng", raises=RuntimeError("boom secret")),
            youtube=FakeSearch("youtube"),
        )
    )
    run = start(client, op, use_trends=False, manual_topics=["Yoga Mat"])
    assert run["status"] == "completed"
    assert run["connector_status"]["searxng"] == "error"
    assert "searxng failed unexpectedly (RuntimeError)" in run["warnings"]
    assert "boom secret" not in json.dumps(run)
    [c] = client.get(f"{RUNS}/{run['id']}/candidates", headers=op).json()
    assert c["evidence_count"] == 1  # YouTube evidence kept


def test_crashing_trends_source_does_not_fail_manual_run(
    research: Setup, op: dict[str, str]
) -> None:
    class BrokenTrends(FakeTrends):
        def fetch_topics(self, *, geo: str, limit: int) -> ConnectorResult:
            raise ValueError("bad feed")

    conns = ResearchConnectors(
        trends=BrokenTrends(ConnectorResult(connector="google_trends", status="success")),
        searxng=FakeSearch("searxng"),
        youtube=FakeSearch("youtube"),
    )
    run = start(research(conns), op, use_trends=True, manual_topics=["Yoga Mat"])
    assert run["status"] == "completed"
    assert run["connector_status"]["google_trends"] == "error"
    assert "google_trends failed unexpectedly (ValueError)" in run["warnings"]


def test_run_started_is_audited(research: Setup, op: dict[str, str], db_session: Session) -> None:
    client = research()
    start(client, op, use_trends=False, manual_topics=["Yoga Mat"])
    actions = db_session.scalars(select(AuditEvent.action)).all()
    assert "research.run_started" in actions


def test_shortlist_creates_product_and_audits(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    client = research()
    run = start(client, op, use_trends=False, manual_topics=["Yoga Mat"])
    [c] = client.get(f"{RUNS}/{run['id']}/candidates", headers=op).json()
    r = client.post(f"/api/v1/research/candidates/{c['id']}/shortlist", headers=op)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "shortlisted" and body["product_id"]
    product = db_session.get(Product, __import__("uuid").UUID(body["product_id"]))
    assert product is not None and (product.name, product.status) == ("Yoga Mat", "shortlisted")
    assert "research.candidate_shortlisted" in db_session.scalars(select(AuditEvent.action)).all()
    again = client.post(f"/api/v1/research/candidates/{c['id']}/shortlist", headers=op)
    assert again.status_code == 409


def test_dismiss(research: Setup, op: dict[str, str]) -> None:
    client = research()
    run = start(client, op, use_trends=False, manual_topics=["Yoga Mat"])
    [c] = client.get(f"{RUNS}/{run['id']}/candidates", headers=op).json()
    r = client.post(f"/api/v1/research/candidates/{c['id']}/dismiss", headers=op)
    assert r.status_code == 200 and r.json()["status"] == "dismissed"


def test_viewer_can_read_but_not_start_or_shortlist(
    research: Setup, op: dict[str, str], make_user: MakeUser, login: Login
) -> None:
    client = research()
    run = start(client, op, use_trends=False, manual_topics=["Yoga Mat"])
    make_user(role="viewer", email="v@example.com")
    v = login("v@example.com")
    assert client.get(RUNS, headers=v).status_code == 200
    [c] = client.get(f"{RUNS}/{run['id']}/candidates", headers=v).json()
    assert client.post(RUNS, headers=v, json={"use_trends": True}).status_code == 403
    assert (
        client.post(f"/api/v1/research/candidates/{c['id']}/shortlist", headers=v).status_code
        == 403
    )
    assert client.get("/api/v1/research/connectors", headers=v).status_code == 403


def test_run_input_validation_422(research: Setup, op: dict[str, str]) -> None:
    client = research()
    bad = [
        {"use_trends": False},
        {"use_trends": False, "manual_topics": []},
        {"geo": "india"},
        {"max_candidates": 11},
        {"manual_topics": ["x"]},
        {"manual_topics": ["ok topic"] * 21},
        {"extra": 1},
    ]
    assert [client.post(RUNS, headers=op, json=b).status_code for b in bad] == [422] * len(bad)


def test_connectors_endpoint_reports_youtube_not_configured(
    research: Setup, op: dict[str, str]
) -> None:
    r = research().get("/api/v1/research/connectors", headers=op)
    assert r.status_code == 200
    by_name = {c["name"]: c["status"] for c in r.json()}
    assert by_name == {
        "google_trends": "configured",
        "searxng": "available",
        "youtube": "not_configured",
    }


def test_unknown_ids_404(research: Setup, op: dict[str, str]) -> None:
    client = research()
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"{RUNS}/{missing}", headers=op).status_code == 404
    assert client.get(f"/api/v1/research/candidates/{missing}", headers=op).status_code == 404
    assert (
        client.post(f"/api/v1/research/candidates/{missing}/shortlist", headers=op).status_code
        == 404
    )


INTERRUPTED = "Interrupted (server restarted)"


def test_run_from_previous_server_process_does_not_block(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    old = ResearchRun(status="running", params={}, executor_id="previous-boot")
    db_session.add(old)
    db_session.flush()
    client = research()
    r = client.post(RUNS, headers=op, json={"use_trends": False, "manual_topics": ["Yoga Mat"]})
    assert r.status_code == 202
    db_session.refresh(old)
    assert (old.status, old.error) == ("failed", INTERRUPTED)
    assert old.finished_at is not None


def test_interrupted_run_shows_failed_when_read(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    old = ResearchRun(status="queued", params={}, executor_id="previous-boot")
    db_session.add(old)
    db_session.flush()
    client = research()
    body = client.get(f"{RUNS}/{old.id}", headers=op).json()
    assert (body["status"], body["error"]) == ("failed", INTERRUPTED)
    listed = {r["id"]: r["status"] for r in client.get(RUNS, headers=op).json()}
    assert listed[str(old.id)] == "failed"


def test_run_records_this_process_boot_id(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    client = research()
    run = start(client, op, use_trends=False, manual_topics=["Yoga Mat"])
    stored = db_session.get(ResearchRun, __import__("uuid").UUID(run["id"]))
    assert stored is not None
    assert stored.executor_id == client.app.state.boot_id  # type: ignore[attr-defined]


def test_active_run_of_this_process_still_conflicts(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    client = research()
    boot = client.app.state.boot_id  # type: ignore[attr-defined]
    db_session.add(ResearchRun(status="running", params={}, executor_id=boot))
    db_session.flush()
    r = client.post(RUNS, headers=op, json={"use_trends": True})
    assert r.status_code == 409


def test_heartbeat_moves_updated_at_each_step(
    research: Setup, op: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Review finding: re-assigning an equal dict emitted no UPDATE, so updated_at froze.
    from app.research import service

    beats: list[datetime] = []
    real = service._heartbeat

    def spy(db: Session, run: ResearchRun) -> None:
        real(db, run)
        beats.append(run.updated_at)

    monkeypatch.setattr(service, "_heartbeat", spy)
    start(research(), op, use_trends=False, manual_topics=["Yoga Mat", "Desk Lamp"])
    assert len(beats) == 3  # after topic selection + after each of 2 candidates
    assert beats == sorted(beats)
    assert beats[-1] > beats[0]


# --- security hardening S1: the AGENTS_ENABLED kill switch also covers research -----

DISABLED = "AI features are disabled (AGENTS_ENABLED=false)"


def _disable_agents(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    state = client.app.state  # type: ignore[attr-defined]
    monkeypatch.setattr(
        state, "settings", state.settings.model_copy(update={"agents_enabled": False})
    )


def test_kill_switch_blocks_new_research_runs(
    research: Setup, op: dict[str, str], db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    searx = FakeSearch("searxng")
    client = research(
        connectors=ResearchConnectors(
            trends=trends(NECK_FAN_TOPIC), searxng=searx, youtube=FakeSearch("youtube")
        ),
        provider=FakeProvider(LLM_OUT),
    )
    _disable_agents(client, monkeypatch)
    r = client.post(RUNS, headers=op, json={"use_trends": False, "manual_topics": ["Yoga Mat"]})
    assert r.status_code == 503
    assert r.json()["detail"] == DISABLED
    assert db_session.scalars(select(ResearchRun)).all() == []
    assert searx.queries == []


def test_kill_switch_stops_research_before_sources(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    # A run queued while enabled must not touch any source once the switch is off.
    from app.core.config import Settings
    from app.observability.tracing import TracingState
    from app.research import service

    trends_src = trends(NECK_FAN_TOPIC)
    calls: list[str] = []
    real_fetch = trends_src.fetch_topics

    def spy_fetch(*, geo: str, limit: int) -> ConnectorResult:
        calls.append("trends")
        return real_fetch(geo=geo, limit=limit)

    trends_src.fetch_topics = spy_fetch  # type: ignore[method-assign]
    searx, yt = FakeSearch("searxng"), FakeSearch("youtube")
    llm = FakeProvider(LLM_OUT)
    run = ResearchRun(status="queued", params={"use_trends": True, "manual_topics": ["Yoga Mat"]})
    db_session.add(run)
    db_session.flush()

    service.execute_run(
        run.id,
        session_scope=lambda: nullcontext(db_session),
        connectors=ResearchConnectors(trends=trends_src, searxng=searx, youtube=yt),
        provider=llm,
        tracing=TracingState(False, None),
        settings=Settings(_env_file=None, app_env="test", agents_enabled=False),  # type: ignore[call-arg]
        user_id="test",
        request_id=None,
    )
    db_session.refresh(run)
    assert (run.status, run.error) == ("failed", DISABLED)
    assert calls == [] and searx.queries == [] and yt.queries == [] and llm.calls == 0


def test_reading_runs_does_not_write(
    research: Setup, op: dict[str, str], db_session: Session
) -> None:
    # S7: a GET only *shows* a run from an earlier server process as interrupted; the
    # stored row is fixed by the next POST /runs, never by someone reading.
    old = ResearchRun(status="running", params={}, executor_id="previous-boot")
    db_session.add(old)
    db_session.flush()
    client = research()
    body = client.get(f"{RUNS}/{old.id}", headers=op).json()
    listed = {r["id"]: r for r in client.get(RUNS, headers=op).json()}
    assert (body["status"], body["error"]) == ("failed", INTERRUPTED)
    assert listed[str(old.id)]["status"] == "failed"
    db_session.refresh(old)
    assert (old.status, old.error, old.finished_at) == ("running", None, None)
