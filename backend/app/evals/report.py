"""The result of one evaluation run: per-case results and per-metric pass counts."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.evals.datasets import AgentName
from app.evals.evaluators import MetricResult

EXCERPT_CHARS = 500
Mode = Literal["live", "replay"]


class CaseResult(BaseModel):
    case_id: str
    critical: bool
    tags: list[str]
    metrics: list[MetricResult]
    passed: bool
    latency_ms: int
    error: str | None
    output_excerpt: str
    trace_id: str | None = None
    judge_on_brief: float | None = None  # informational, never gating


class MetricSummary(BaseModel):
    passed: int
    total: int
    rate: float  # for display only; decisions use the integer counts


class EvalReport(BaseModel):
    run_id: uuid.UUID
    agent: AgentName
    dataset: str
    dataset_version: str
    dataset_sha256: str
    prompt_version: str
    prompt_sha: str = ""
    model: str
    mode: Mode
    rules_version: str
    started_at: datetime
    finished_at: datetime
    cases: list[CaseResult]
    metrics: dict[str, MetricSummary]
    latency_p50_ms: int
    latency_p95_ms: int
    judge_on_brief: float | None = None  # mean judge score (1-5), informational only


def summarise(cases: list[CaseResult]) -> dict[str, MetricSummary]:
    counts: dict[str, list[int]] = {}
    for case in cases:
        for m in case.metrics:
            passed, total = counts.setdefault(m.name, [0, 0])
            counts[m.name] = [passed + int(m.passed), total + 1]
    return {
        name: MetricSummary(passed=p, total=t, rate=round(p / t, 4) if t else 0.0)
        for name, (p, t) in sorted(counts.items())
    }


def percentile(values: list[int], pct: int) -> int:
    """Nearest-rank percentile (0 for no values)."""
    if not values:
        return 0
    ordered = sorted(values)
    rank = max(1, -(-pct * len(ordered) // 100))  # ceil
    return ordered[rank - 1]
