"""Phase 8 exit criterion: a failed workflow can be traced from the API request through the
graph, the agent and the tool to the external provider — one trace id, parent by parent.

The provider is a real SearxngConnector on a real (instrumented, observed) httpx client
whose transport answers 503; the run then fails because no pricing settings exist.
"""

import uuid
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.trace import SpanKind, StatusCode
from prometheus_client import REGISTRY
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.api.deps import get_checkpointer, get_research_connectors, get_session_scope
from app.models import Product, Supplier, SupplierOffer
from app.observability.providers import ObservedTransport, host_map
from app.observability.telemetry import instrument_engine, instrument_http_client
from app.research.connectors.searxng import SearxngConnector
from app.research.service import ResearchConnectors
from tests.conftest import Login, MakeUser
from tests.integration.test_research_api import FakeSearch, trends
from tests.otel import by_name, captured_spans

pytestmark = pytest.mark.integration

SEARXNG = "http://127.0.0.1:8080"


def sample(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


@pytest.fixture
def product_without_pricing(db_session: Session) -> Product:
    p = Product(name="Portable neck fan", status="shortlisted")
    s = Supplier(name="Fan Factory", verification_status="verified")
    db_session.add_all([p, s])
    db_session.flush()
    db_session.add(
        SupplierOffer(
            product_id=p.id,
            supplier_id=s.id,
            source="manual",
            product_match="USB neck fan",
            unit_price=Decimal("250.00"),
            shipping_cost=Decimal("60.00"),
            currency="INR",
            quoted_at=datetime.now(UTC) - timedelta(days=1),
            is_preferred=True,
        )
    )
    db_session.flush()
    return p


@pytest.fixture
def broken_provider_client(api_client: TestClient, db_session: Session) -> TestClient:
    transport = ObservedTransport(
        httpx.MockTransport(lambda r: httpx.Response(503, text="maintenance")),
        host_map(searxng_base_url=SEARXNG),
    )
    http = httpx.Client(transport=transport)
    instrument_http_client(http)
    connectors = ResearchConnectors(
        trends=trends(),
        searxng=SearxngConnector(http, base_url=SEARXNG),
        youtube=FakeSearch("youtube"),
    )
    overrides = api_client.app.dependency_overrides  # type: ignore[attr-defined]
    saver = InMemorySaver()
    overrides[get_checkpointer] = lambda: saver
    overrides[get_session_scope] = lambda: lambda: nullcontext(db_session)
    overrides[get_research_connectors] = lambda: connectors
    return api_client


def ancestors(span: ReadableSpan, spans: dict[int, ReadableSpan]) -> list[str]:
    chain = []
    current: ReadableSpan | None = span
    while current is not None:
        chain.append(current.name)
        parent = current.parent
        current = spans.get(parent.span_id) if parent is not None else None
    return chain


def test_failed_workflow_is_traced_from_request_to_provider(
    broken_provider_client: TestClient,
    product_without_pricing: Product,
    make_user: MakeUser,
    login: Login,
) -> None:
    client = broken_provider_client
    make_user(role="operator", email="tracer@example.com")
    headers = login("tracer@example.com")
    failed_before = sample(
        "dropgenius_workflow_runs_total", kind="product_pipeline", status="failed"
    )
    provider_5xx_before = sample(
        "dropgenius_provider_requests_total", provider="searxng", status="5xx"
    )
    spans = captured_spans()

    r = client.post(
        "/api/v1/workflows/product-pipeline",
        headers=headers,
        json={"product_id": str(product_without_pricing.id), "selling_price": "999.00"},
    )
    assert r.status_code == 202, r.text
    trace_id = r.headers["X-Trace-ID"]
    run_id = r.json()["id"]
    run = client.get(f"/api/v1/workflows/{run_id}", headers=headers).json()
    assert (run["status"], run["error"]) == ("failed", "Save pricing settings first")

    finished = [
        s for s in spans.get_finished_spans() if format(s.context.trace_id, "032x") == trace_id
    ]
    by_id = {s.context.span_id: s for s in finished}
    http_calls = [
        s
        for s in finished
        if s.kind is SpanKind.CLIENT
        and s.instrumentation_scope is not None
        and s.instrumentation_scope.name == "opentelemetry.instrumentation.httpx"
    ]
    assert len(http_calls) == 1
    provider_call = http_calls[0]
    attrs = dict(provider_call.attributes or {})
    assert attrs.get("http.response.status_code", attrs.get("http.status_code")) == 503

    chain = ancestors(provider_call, by_id)
    assert chain[1:] == [
        "tool searxng.search",
        "agent supplier_discovery",
        "graph.node gather_leads",
        "workflow product_pipeline",
        "POST /api/v1/workflows/product-pipeline",
    ]
    assert by_name(finished, "tool searxng.search").status.status_code is StatusCode.ERROR
    assert by_name(finished, "agent supplier_discovery").status.status_code is StatusCode.ERROR
    validate = by_name(finished, "graph.node validate")
    assert validate.status.status_code is StatusCode.ERROR
    workflow = by_name(finished, "workflow product_pipeline")
    assert workflow.status.status_code is StatusCode.ERROR
    wattrs = dict(workflow.attributes or {})
    assert wattrs["workflow.run_id"] == run_id and wattrs["workflow.status"] == "failed"

    assert (
        sample("dropgenius_workflow_runs_total", kind="product_pipeline", status="failed")
        == failed_before + 1
    )
    assert (
        sample("dropgenius_provider_requests_total", provider="searxng", status="5xx")
        == provider_5xx_before + 1
    )

    traces = client.get(f"/api/v1/workflows/{run_id}/traces", headers=headers)
    assert traces.status_code == 200, traces.text
    assert [t["trace_id"] for t in traces.json()] == [trace_id]
    assert traces.json()[0]["jaeger_url"].endswith(f"/trace/{trace_id}")


def test_traces_of_an_unknown_run_is_404(
    broken_provider_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(role="viewer", email="v-trace@example.com")
    headers = login("v-trace@example.com")
    r = broken_provider_client.get(f"/api/v1/workflows/{uuid.uuid4()}/traces", headers=headers)
    assert r.status_code == 404


def test_database_calls_are_spans_with_sql_text_only(test_engine: Engine) -> None:
    instrument_engine(test_engine)
    spans = captured_spans()
    with test_engine.connect() as conn:
        conn.execute(text("SELECT :secret_value AS v"), {"secret_value": "hunter2-db"})
    db_spans = [
        s
        for s in spans.get_finished_spans()
        if s.instrumentation_scope is not None
        and s.instrumentation_scope.name == "opentelemetry.instrumentation.sqlalchemy"
    ]
    assert db_spans, "SQLAlchemy 2.1 engine produced no spans"
    dumped = str([dict(s.attributes or {}) for s in db_spans])
    assert "SELECT" in dumped and "hunter2-db" not in dumped
