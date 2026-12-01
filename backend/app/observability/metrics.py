"""Prometheus metrics (scraped from GET /metrics).

Label values are always from small fixed sets: route templates (never raw paths, so no ids
or emails), HTTP status codes, provider names from a fixed map, configured model names.
Never put a user, key, token, email or free text in a label.
"""

import time
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from threading import Lock

from prometheus_client import Counter, Gauge, Histogram
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HTTP_REQUESTS = Counter(
    "dropgenius_http_requests_total", "API requests", ["method", "route", "status"]
)
HTTP_DURATION = Histogram(
    "dropgenius_http_request_duration_seconds",
    "API request duration until the response is sent (background work excluded)",
    ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
)
WORKFLOW_PASSES = Counter(
    "dropgenius_workflow_runs_total",
    "Workflow passes, by the run status after the pass (completed, failed, waiting_*)",
    ["kind", "status"],
)
WORKFLOW_DURATION = Histogram(
    "dropgenius_workflow_pass_duration_seconds",
    "Duration of one workflow pass (start or continue until it stops or waits)",
    ["kind"],
    buckets=(0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300),
)
WORKFLOW_NODES = Counter(
    "dropgenius_workflow_node_runs_total", "Workflow graph node executions", ["node", "status"]
)
AGENT_RUNS = Counter("dropgenius_agent_runs_total", "Agent runs", ["agent", "status"])
LLM_REQUESTS = Counter(
    "dropgenius_llm_requests_total", "Model calls", ["provider", "model", "status"]
)
LLM_DURATION = Histogram(
    "dropgenius_llm_request_duration_seconds",
    "Model call duration",
    ["provider", "model"],
    buckets=(0.5, 1, 2.5, 5, 10, 20, 30, 60, 120, 300),
)
LLM_TOKENS = Counter(
    "dropgenius_llm_tokens_total", "Model tokens used", ["provider", "model", "type"]
)
PROVIDER_REQUESTS = Counter(
    "dropgenius_provider_requests_total",
    "Calls to external providers; status is 2xx/3xx/4xx/5xx, or 401/403/404/429, "
    "or timeout/connection_error/error",
    ["provider", "status"],
)
PROVIDER_DURATION = Histogram(
    "dropgenius_provider_request_duration_seconds",
    "External provider call duration",
    ["provider"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
DEPENDENCY_UP = Gauge(
    "dropgenius_dependency_up", "1 when a dependency answered at scrape time", ["dependency"]
)
BUILD_INFO = Gauge("dropgenius_build_info", "Backend version", ["version", "env"])
OBSERVER_ENABLED = Gauge("dropgenius_observer_enabled", "1 when the Observer loop runs")
OBSERVER_LAST_RUN = Gauge(
    "dropgenius_observer_last_evaluation_timestamp_seconds",
    "Unix time of the Observer's last finished evaluation (0 = never)",
)
OBSERVER_EVALUATIONS = Counter(
    "dropgenius_observer_evaluations_total", "Observer evaluations", ["status"]
)
OBSERVER_OPEN = Gauge("dropgenius_observer_open_incidents", "Open Observer incidents", ["severity"])
NOTIFICATIONS = Counter(
    "dropgenius_observer_notifications_total", "Incident notifications", ["channel", "status"]
)
CACHE_REQUESTS = Counter(
    "dropgenius_cache_requests_total",
    "Research cache lookups and writes: hit, miss, store, skip (not cacheable) or error",
    ["cache", "result"],
)

_KEPT_CODES = {401, 403, 404, 429}

# Start the series alerts depend on at 0: Prometheus' increase() cannot see the first
# event of a series that did not exist before it.
for _kind in ("product_pipeline", "publish_listing"):
    for _status in ("completed", "failed", "waiting_approval", "waiting_input"):
        WORKFLOW_PASSES.labels(_kind, _status)
for _provider in ("searxng", "google_trends", "youtube", "ollama", "telegram", "dropshop"):
    for _status in ("2xx", "401", "403", "429", "5xx", "timeout", "connection_error"):
        PROVIDER_REQUESTS.labels(_provider, _status)
for _agent in ("supplier_discovery", "product_research"):
    for _status in ("success", "failure"):
        AGENT_RUNS.labels(_agent, _status)
for _cache in ("trends", "searxng", "youtube"):
    for _result in ("hit", "miss", "store", "skip", "error"):
        CACHE_REQUESTS.labels(_cache, _result)


def status_class(code: int) -> str:
    """Bounded label for a provider's HTTP status."""
    return str(code) if code in _KEPT_CODES else f"{code // 100}xx"


# --- recent provider and model events (read by the Observer) -----------------------


@dataclass(frozen=True)
class ProviderEvent:
    at: float  # time.time()
    kind: str  # "provider" or "llm"
    provider: str
    status: str
    tokens: int = 0
    latency_s: float = 0.0


class EventLog:
    """Bounded in-memory log of recent provider and model calls (newest last)."""

    def __init__(self, maxlen: int = 2000) -> None:
        self._events: deque[ProviderEvent] = deque(maxlen=maxlen)
        self._lock = Lock()

    def add(self, event: ProviderEvent) -> None:
        with self._lock:
            self._events.append(event)

    def since(self, at: float) -> list[ProviderEvent]:
        with self._lock:
            return [e for e in self._events if e.at >= at]

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


EVENTS = EventLog()
_PROBING: ContextVar[bool] = ContextVar("dropgenius_health_probe", default=False)


@contextmanager
def health_probe() -> Iterator[None]:
    """Calls made inside are health checks, not traffic: they are not counted as provider
    or model calls (the probe's own result is the signal)."""
    token = _PROBING.set(True)
    try:
        yield
    finally:
        _PROBING.reset(token)


def record_provider_call(provider: str, status: str, seconds: float) -> None:
    if _PROBING.get():
        return
    PROVIDER_REQUESTS.labels(provider, status).inc()
    PROVIDER_DURATION.labels(provider).observe(seconds)
    EVENTS.add(ProviderEvent(time.time(), "provider", provider, status, latency_s=seconds))


def record_llm_call(
    provider: str, model: str, status: str, seconds: float, tokens: tuple[int, int] = (0, 0)
) -> None:
    if _PROBING.get():
        return
    LLM_REQUESTS.labels(provider, model, status).inc()
    LLM_DURATION.labels(provider, model).observe(seconds)
    prompt, completion = tokens
    if prompt:
        LLM_TOKENS.labels(provider, model, "prompt").inc(prompt)
    if completion:
        LLM_TOKENS.labels(provider, model, "completion").inc(completion)
    EVENTS.add(
        ProviderEvent(
            time.time(), "llm", provider, status, tokens=prompt + completion, latency_s=seconds
        )
    )


@contextmanager
def count_agent_run(agent: str) -> Iterator[None]:
    """Count one agent run as success, or failure when the block raises."""
    try:
        yield
    except BaseException:
        AGENT_RUNS.labels(agent, "failure").inc()
        raise
    AGENT_RUNS.labels(agent, "success").inc()


# --- HTTP request metrics --------------------------------------------------------------


def route_template(scope: Scope) -> str:
    """The matched route as a template: /api/v1/workflows/3f2b... -> /api/v1/workflows/{run_id}.

    Rebuilt from the path and its parameters: FastAPI 0.162 keeps included routes relative
    to their router prefix, so the route object alone lacks /api/v1. Unrouted -> "unmatched".
    """
    if scope.get("route") is None:
        return "unmatched"
    params = {str(v): k for k, v in dict(scope.get("path_params") or {}).items()}
    segments = str(scope.get("path", "")).split("/")
    return "/".join(f"{{{params[s]}}}" if s in params else s for s in segments)


class MetricsMiddleware:
    """Counts requests and times them until the last body byte is sent. The route label
    is the matched template (e.g. /api/v1/workflows/{run_id}); unknown paths are
    "unmatched", so scanners cannot create new label values."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        method = str(scope.get("method", "GET"))
        if method not in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"):
            method = "other"
        status = {"code": 500}
        recorded = {"done": False}

        def record() -> None:
            if recorded["done"]:
                return
            recorded["done"] = True
            template = route_template(scope)
            HTTP_REQUESTS.labels(method, template, str(status["code"])).inc()
            HTTP_DURATION.labels(method, template).observe(time.perf_counter() - started)

        async def send_and_measure(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = int(message["status"])
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                record()

        try:
            await self.app(scope, receive, send_and_measure)
        finally:
            record()  # an unhandled error never sent a response: counted as 500
