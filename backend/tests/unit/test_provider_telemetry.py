"""External providers and model calls: bounded metrics, the Observer's event log, spans."""

import time

import httpx
import httpx2
import pytest
from prometheus_client import REGISTRY

from app.core.config import Settings
from app.llm.errors import ProviderUnavailable
from app.observability import metrics
from app.observability.metrics import health_probe
from app.observability.providers import ObservedTransport, host_map, provider_for
from app.research.http import make_http_client
from tests.otel import by_name, captured_spans
from tests.unit.test_llm_provider import ask, chat_response, provider


def sample(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


HOSTS = host_map(searxng_base_url="http://127.0.0.1:8080")


def test_provider_names_come_from_a_fixed_host_map() -> None:
    assert provider_for(httpx.URL("http://127.0.0.1:8080/search?q=x"), HOSTS) == "searxng"
    assert provider_for(httpx.URL("https://trends.google.com/trending/rss"), HOSTS) == (
        "google_trends"
    )
    assert provider_for(httpx.URL("https://www.googleapis.com/youtube/v3/x"), HOSTS) == "youtube"
    assert provider_for(httpx.URL("https://evil.example/a@b.c"), HOSTS) == "other"
    assert provider_for(httpx.URL("http://127.0.0.1:9999/"), HOSTS) == "other"


@pytest.mark.parametrize(
    ("code", "label"), [(200, "2xx"), (401, "401"), (403, "403"), (429, "429"), (502, "5xx")]
)
def test_transport_counts_each_status_class(code: int, label: str) -> None:
    before = sample("dropgenius_provider_requests_total", provider="searxng", status=label)
    since = time.time()
    transport = ObservedTransport(httpx.MockTransport(lambda r: httpx.Response(code)), HOSTS)
    with httpx.Client(transport=transport) as client:
        client.get("http://127.0.0.1:8080/search")
    after = sample("dropgenius_provider_requests_total", provider="searxng", status=label)
    assert after == before + 1
    assert any(e.provider == "searxng" and e.status == label for e in metrics.EVENTS.since(since))


def test_transport_counts_timeouts_and_connection_errors() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    for handler, label in ((timeout, "timeout"), (refused, "connection_error")):
        before = sample("dropgenius_provider_requests_total", provider="searxng", status=label)
        with httpx.Client(transport=ObservedTransport(httpx.MockTransport(handler), HOSTS)) as c:
            with pytest.raises(httpx.HTTPError):
                c.get("http://127.0.0.1:8080/search")
        after = sample("dropgenius_provider_requests_total", provider="searxng", status=label)
        assert after == before + 1


def test_research_client_is_observed_and_traced() -> None:
    client = make_http_client(Settings(_env_file=None))
    try:
        assert isinstance(client._transport, ObservedTransport)
    finally:
        client.close()


def test_research_source_calls_are_tool_spans() -> None:
    from app.research.service import _guarded
    from app.research.types import ConnectorResult

    spans = captured_spans()
    ok = _guarded("searxng", lambda: ConnectorResult(connector="searxng", status="success"))

    def crash() -> ConnectorResult:
        raise RuntimeError("secret=abc")

    bad = _guarded("youtube", crash)
    assert (ok.status, bad.status) == ("success", "error")
    finished = spans.get_finished_spans()
    good = dict(by_name(finished, "tool searxng").attributes or {})
    assert good["langfuse.observation.type"] == "tool" and good["tool.status"] == "success"
    failed = by_name(finished, "tool youtube")
    assert failed.status.description == "Tool returned error"


def test_model_call_metrics_tokens_and_span() -> None:
    spans = captured_spans()
    labels = {"provider": "ollama", "model": "llama3.2:latest"}
    ok_before = sample("dropgenius_llm_requests_total", status="success", **labels)
    tok_before = sample("dropgenius_llm_tokens_total", type="prompt", **labels)
    p = provider(lambda r: chat_response('{"product": "fan", "confidence": "high"}', 11, 4))
    ask(p)
    assert sample("dropgenius_llm_requests_total", status="success", **labels) == ok_before + 1
    assert sample("dropgenius_llm_tokens_total", type="prompt", **labels) == tok_before + 11
    span = by_name(spans.get_finished_spans(), "llm.chat")
    attrs = dict(span.attributes or {})
    assert attrs["llm.model"] == "llama3.2:latest" and attrs["llm.tokens.completion"] == 4
    assert span.instrumentation_scope is not None
    assert span.instrumentation_scope.name == "dropgenius"


def test_model_server_errors_are_counted_as_provider_errors() -> None:
    spans = captured_spans()
    before = sample("dropgenius_provider_requests_total", provider="ollama", status="429")
    llm_before = sample(
        "dropgenius_llm_requests_total", provider="ollama", model="llama3.2:latest", status="429"
    )
    p = provider(lambda r: httpx2.Response(429, json={"error": "slow down"}))
    with pytest.raises(ProviderUnavailable):
        ask(p)
    assert sample("dropgenius_provider_requests_total", provider="ollama", status="429") == (
        before + 1
    )
    assert (
        sample(
            "dropgenius_llm_requests_total",
            provider="ollama",
            model="llama3.2:latest",
            status="429",
        )
        == llm_before + 1
    )
    span = by_name(spans.get_finished_spans(), "llm.chat")
    assert span.status.description == "ProviderUnavailable"


def test_health_probes_are_not_counted_as_provider_traffic() -> None:
    # Review finding: the Observer's own SearXNG probe raised provider-error alerts and
    # incidents with no user traffic at all. Probes are signals already; don't count them.
    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    labels = {"provider": "searxng", "status": "connection_error"}
    before = sample("dropgenius_provider_requests_total", **labels)
    since = time.time()
    with httpx.Client(transport=ObservedTransport(httpx.MockTransport(refused), HOSTS)) as c:
        with health_probe(), pytest.raises(httpx.HTTPError):
            c.get("http://127.0.0.1:8080/healthz")
        assert sample("dropgenius_provider_requests_total", **labels) == before
        assert not [e for e in metrics.EVENTS.since(since) if e.provider == "searxng"]
        with pytest.raises(httpx.HTTPError):  # outside a probe it still counts
            c.get("http://127.0.0.1:8080/search")
    assert sample("dropgenius_provider_requests_total", **labels) == before + 1


def test_store_client_counts_calls_as_dropshop(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.stores import make_store_client

    client = make_store_client(Settings(_env_file=None, dropshop_api_url="http://127.0.0.1:8020"))
    monkeypatch.setattr(
        client._transport, "_inner", httpx.MockTransport(lambda r: httpx.Response(200, json={}))
    )
    before = sample("dropgenius_provider_requests_total", provider="dropshop", status="2xx")
    client.get("http://127.0.0.1:8020/api/v1/integration/health")
    after = sample("dropgenius_provider_requests_total", provider="dropshop", status="2xx")
    assert after == before + 1
    assert client.follow_redirects is False
