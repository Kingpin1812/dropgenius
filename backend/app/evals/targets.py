"""Run one dataset case through the real agent function and capture its answer."""

import time
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from app.agents.marketing_copy import generate_drafts
from app.agents.product_extraction import run_product_extraction
from app.agents.trend_candidates import extract_trend_candidates
from app.core.config import Settings
from app.evals.datasets import AgentName, EvalCase
from app.evals.evaluators import CaseOutput
from app.llm.errors import InvalidModelOutput
from app.llm.provider import LLMProvider
from app.observability.tracing import TracingState
from app.research.types import EvidenceItem, TrendTopic

INVALID = "invalid model output"
NO_TRACING = TracingState(False, None)
_RETRIEVED = datetime(2026, 1, 1, tzinfo=UTC)


def _topics(raw: list[dict[str, Any]]) -> list[TrendTopic]:
    return [
        TrendTopic(
            title=t["title"],
            news=[
                EvidenceItem(
                    connector="eval", title=n["title"], url=n["url"], retrieved_at=_RETRIEVED
                )
                for n in t.get("news", [])
            ],
        )
        for t in raw
    ]


def _call(
    agent: AgentName,
    case: EvalCase,
    provider: LLMProvider,
    settings: Settings,
    tracing: TracingState,
    request_id: str,
) -> tuple[dict[str, Any], str | None, str | None]:
    """(output, error, trace id) for one case."""
    inp = case.input
    if agent == "product_extraction":
        result = run_product_extraction(
            text=str(inp["text"]),
            provider=provider,
            tracing=tracing,
            settings=settings,
            user_id="eval",
            request_id=request_id,
        )
        return result.data.model_dump(mode="json"), None, result.trace_id
    if agent == "trend_candidates":
        names, _ = extract_trend_candidates(
            topics=_topics(inp["topics"]),
            provider=provider,
            settings=settings,
            request_id=request_id,
        )
        return {"products": [name for _, name in names]}, None, None
    key_facts = [str(k) for k in inp.get("key_facts", [])]
    results = generate_drafts(
        product_facts="\n".join([str(inp["facts"]), *key_facts]),
        price=inp.get("price"),
        currency=str(inp.get("currency", "INR")),
        channels=list(inp["channels"]),
        tone=str(inp.get("tone", "friendly")),
        provider=provider,
        tracing=tracing,
        settings=settings,
        user_id="eval",
        request_id=request_id,
    )
    output = {c: r.content for c, r in results.items() if r.content is not None}
    failed = any(r.content is None for r in results.values())
    return output, (INVALID if failed else None), None


def run_case(
    agent: AgentName,
    case: EvalCase,
    provider: LLMProvider,
    settings: Settings,
    *,
    tracing: TracingState = NO_TRACING,
    request_id: str = "eval",
) -> CaseOutput:
    """Invalid model output becomes a failed case. Other model errors (outage, timeout)
    propagate: they say nothing about quality, so the run stops instead."""
    start = time.perf_counter()
    try:
        output, error, trace_id = _call(agent, case, provider, settings, tracing, request_id)
    except (InvalidModelOutput, ValidationError):
        output, error, trace_id = None, INVALID, None
    latency = int((time.perf_counter() - start) * 1000)
    if error is not None:
        output = None
    return CaseOutput(output=output, error=error, latency_ms=latency, trace_id=trace_id)
