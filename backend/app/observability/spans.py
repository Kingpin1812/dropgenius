"""Named spans for workflows, graph nodes, agents, tools and model calls.

All come from the "dropgenius" tracer, so they go to the OTel backend (Jaeger) *and* to
Langfuse (its export filter includes this scope; see `tracing.py`), with the Langfuse
observation type set (agent, tool, ...). Attributes carry ids and statuses only, never
user content.
"""

import functools
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import Any, TypeVar

from langgraph.errors import GraphBubbleUp
from opentelemetry import trace
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

from app.observability.metrics import AGENT_RUNS, WORKFLOW_NODES
from app.observability.telemetry import tracer

LANGFUSE_TYPE = "langfuse.observation.type"
LANGFUSE_LEVEL = "langfuse.observation.level"
LANGFUSE_STATUS = "langfuse.observation.status_message"

S = TypeVar("S")


def mark_error(span: Span, message: str) -> None:
    """Error status in both backends. `message` must be fixed text, never an exception
    string (it could carry a secret)."""
    span.set_status(Status(StatusCode.ERROR, message))
    span.set_attribute(LANGFUSE_LEVEL, "ERROR")
    span.set_attribute(LANGFUSE_STATUS, message)


def _is_graph_pause(exc: BaseException) -> bool:
    """LangGraph pauses (interrupt) by raising; that is a wait, not a failure."""
    return isinstance(exc, GraphBubbleUp)


@contextmanager
def observed(
    name: str,
    *,
    kind: str,
    attributes: dict[str, Any] | None = None,
    span_kind: SpanKind = SpanKind.INTERNAL,
) -> Iterator[Span]:
    """A span of Langfuse observation type `kind` (span, agent, tool, chain...). An
    exception marks it as an error with the exception's class name only."""
    attrs: dict[str, Any] = {LANGFUSE_TYPE: kind, **(attributes or {})}
    with tracer().start_as_current_span(
        name,
        kind=span_kind,
        attributes=attrs,
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield span
        except Exception as exc:
            if _is_graph_pause(exc):
                span.set_attribute("workflow.paused", True)
            else:
                mark_error(span, type(exc).__name__)
            raise


def current_span() -> Span:
    return trace.get_current_span()


# --- tools and agents ------------------------------------------------------------------


def tool_span(name: str, provider: str) -> AbstractContextManager[Span]:
    """Span for one tool call to an external provider (`tool <name>`)."""
    return observed(
        f"tool {name}", kind="tool", attributes={"tool.name": name, "tool.provider": provider}
    )


def finish_tool(span: Span, status: str) -> None:
    """Record a connector's status; unavailable/error marks the tool span failed."""
    span.set_attribute("tool.status", status)
    if status in ("unavailable", "error"):
        mark_error(span, f"Tool returned {status}")


def agent_span(agent: str) -> AbstractContextManager[Span]:
    """Span for one agent run (`agent <name>`)."""
    return observed(f"agent {agent}", kind="agent", attributes={"agent.name": agent})


def finish_agent(span: Span, agent: str, *, ok: bool) -> None:
    """Count the agent run; a run without a usable result marks the span failed."""
    AGENT_RUNS.labels(agent, "success" if ok else "failure").inc()
    span.set_attribute("agent.status", "success" if ok else "failure")
    if not ok:
        mark_error(span, "Agent got no usable result from its tool")


# --- graph nodes -----------------------------------------------------------------------


def traced_node(name: str, fn: Callable[[S], S]) -> Any:
    """Wrap a LangGraph node: a `graph.node <name>` span plus a node metric (typed Any:
    LangGraph's node protocols want a named `state` parameter). A node that
    returns an `error` is a failed node; a pause (interrupt) is not a failure."""

    @functools.wraps(fn)
    def run(state: S) -> S:
        run_id = str(state.get("run_id", "")) if isinstance(state, dict) else ""
        attrs = {"workflow.node": name, "workflow.run_id": run_id}
        with observed(f"graph.node {name}", kind="span", attributes=attrs) as span:
            try:
                out = fn(state)
            except GraphBubbleUp:
                WORKFLOW_NODES.labels(name, "paused").inc()
                raise
            except Exception:
                WORKFLOW_NODES.labels(name, "error").inc()
                raise
            failed = isinstance(out, dict) and bool(out.get("error"))
            if failed:
                mark_error(span, "Node reported an error")
            WORKFLOW_NODES.labels(name, "failed" if failed else "ok").inc()
            return out

    return run
