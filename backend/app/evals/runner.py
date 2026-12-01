"""Run a whole dataset: every case through the real agent, scored by the evaluators."""

import json
import uuid
from datetime import UTC, datetime

from app.agents import marketing_copy, product_extraction, trend_candidates
from app.core.config import Settings
from app.evals.datasets import AgentName, LoadedDataset
from app.evals.evaluators import evaluate_case
from app.evals.providers import EvalProvider
from app.evals.report import (
    EXCERPT_CHARS,
    CaseResult,
    EvalReport,
    Mode,
    percentile,
    summarise,
)
from app.evals.targets import NO_TRACING, run_case
from app.guardrails.marketing import RULES_VERSION
from app.observability.tracing import TracingState

_PROMPT_VERSIONS = {
    "product_extraction": product_extraction.PROMPT_VERSION,
    "trend_candidates": trend_candidates.PROMPT_VERSION,
    "marketing_copy": marketing_copy.PROMPT_VERSION,
}


def prompt_version_of(agent: AgentName) -> str:
    return _PROMPT_VERSIONS[agent]


def run_dataset(
    loaded: LoadedDataset,
    provider: EvalProvider,
    settings: Settings,
    mode: Mode,
    *,
    tracing: TracingState = NO_TRACING,
) -> EvalReport:
    """Score every case. A missing recording or a model outage stops the run (raises)."""
    dataset = loaded.dataset
    run_id = uuid.uuid4()
    started = datetime.now(UTC)
    results: list[CaseResult] = []
    for case in dataset.cases:
        provider.start_case(case.id)
        out = run_case(
            dataset.agent,
            case,
            provider,
            settings,
            tracing=tracing,
            request_id=f"eval-{run_id}-{case.id}",
        )
        metrics = evaluate_case(dataset.agent, case, out)
        shown = out.error if out.output is None else json.dumps(out.output, ensure_ascii=False)
        results.append(
            CaseResult(
                case_id=case.id,
                critical=case.critical,
                tags=case.tags,
                metrics=metrics,
                passed=all(m.passed for m in metrics),
                latency_ms=out.latency_ms,
                error=out.error,
                output_excerpt=(shown or "")[:EXCERPT_CHARS],
                trace_id=out.trace_id,
            )
        )
    latencies = [r.latency_ms for r in results]
    return EvalReport(
        run_id=run_id,
        agent=dataset.agent,
        dataset=dataset.name,
        dataset_version=dataset.version,
        dataset_sha256=loaded.sha256,
        prompt_version=prompt_version_of(dataset.agent),
        model=provider.model,
        mode=mode,
        rules_version=RULES_VERSION,
        started_at=started,
        finished_at=datetime.now(UTC),
        cases=results,
        metrics=summarise(results),
        latency_p50_ms=percentile(latencies, 50),
        latency_p95_ms=percentile(latencies, 95),
    )
