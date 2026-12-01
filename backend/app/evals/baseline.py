"""Compare a run with its baseline and decide whether it blocks release.

Blocking (the release gate), for metrics marked critical in the dataset's thresholds:
- the metric's pass rate is below its `min_rate`; or
- fewer cases pass the metric than in the baseline; or
- a critical case that passed in the baseline now fails.
A non-critical metric below its minimum is shown ("below_min") but never blocks.

A baseline only compares with the same dataset version and content (SHA-256); otherwise
`BaselineMismatch` is raised. A different model or prompt version is allowed: comparing
those against the baseline is the point.
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from app.evals.datasets import AgentName, Threshold
from app.evals.report import CaseResult, EvalReport, MetricSummary

Status = Literal["ok", "improved", "regressed", "below_min", "missing"]


class BaselineMismatch(Exception):
    """The baseline was made from another dataset version or content."""


class Baseline(BaseModel):
    agent: AgentName
    dataset_version: str
    dataset_sha256: str
    prompt_version: str
    model: str
    created_at: datetime
    metrics: dict[str, MetricSummary]
    passed_case_ids: list[str]


class MetricComparison(BaseModel):
    metric: str
    baseline_rate: float | None
    current_rate: float | None
    min_rate: float | None
    critical: bool
    status: Status


class Comparison(BaseModel):
    rows: list[MetricComparison]
    newly_failing_critical: list[str]
    blocking: bool
    reasons: list[str]


def critical_names(thresholds: dict[str, Threshold]) -> set[str]:
    return {name for name, t in thresholds.items() if t.critical}


def passes_critical(case: CaseResult, critical: set[str]) -> bool:
    """A case "passes" for the gate when all of its critical metrics pass."""
    return all(m.passed for m in case.metrics if m.name in critical)


def baseline_from(report: EvalReport, thresholds: dict[str, Threshold]) -> Baseline:
    critical = critical_names(thresholds)
    return Baseline(
        agent=report.agent,
        dataset_version=report.dataset_version,
        dataset_sha256=report.dataset_sha256,
        prompt_version=report.prompt_version,
        model=report.model,
        created_at=datetime.now(UTC),
        metrics=report.metrics,
        passed_case_ids=[
            c.case_id for c in report.cases if c.critical and passes_critical(c, critical)
        ],
    )


def _below_min(current: MetricSummary, threshold: Threshold | None) -> bool:
    # Integer-safe: passed / total < min_rate  <=>  passed < min_rate * total.
    return threshold is not None and current.passed < threshold.min_rate * current.total - 1e-9


def _versus(current: MetricSummary, before: MetricSummary | None) -> Status:
    if before is None:
        return "ok"
    if before.total == current.total:
        worse, better = current.passed < before.passed, current.passed > before.passed
    else:  # different case counts: compare rates
        worse, better = current.rate < before.rate, current.rate > before.rate
    return "regressed" if worse else "improved" if better else "ok"


def compare(
    report: EvalReport, baseline: Baseline | None, thresholds: dict[str, Threshold]
) -> Comparison:
    if baseline is not None and (
        baseline.dataset_version != report.dataset_version
        or baseline.dataset_sha256 != report.dataset_sha256
    ):
        raise BaselineMismatch(
            f"The baseline is for dataset {baseline.dataset_version} "
            f"sha {baseline.dataset_sha256[:12]}…, this run used {report.dataset_version} "
            f"sha {report.dataset_sha256[:12]}…; record a new baseline"
        )
    critical = critical_names(thresholds)
    before_metrics = baseline.metrics if baseline is not None else {}
    # Every metric the run produced, every critical threshold and every baseline metric:
    # a metric that vanished (renamed evaluator, typo) must not pass silently.
    names = sorted(set(report.metrics) | critical | set(before_metrics))
    rows: list[MetricComparison] = []
    reasons: list[str] = []
    for metric in names:
        current = report.metrics.get(metric)
        threshold = thresholds.get(metric)
        before = before_metrics.get(metric)
        is_critical = metric in critical
        status: Status
        if current is None:
            status = "missing"
        elif _below_min(current, threshold):
            status = "below_min"
        else:
            status = _versus(current, before)
        rows.append(
            MetricComparison(
                metric=metric,
                baseline_rate=before.rate if before is not None else None,
                current_rate=current.rate if current is not None else None,
                min_rate=threshold.min_rate if threshold is not None else None,
                critical=is_critical,
                status=status,
            )
        )
        if current is None:
            if is_critical or before is not None:
                reasons.append(f"{metric} is missing from this run")
        elif is_critical and status == "below_min" and threshold is not None:
            reasons.append(
                f"{metric} {current.passed}/{current.total} is below the minimum "
                f"{threshold.min_rate:.0%}"
            )
        elif is_critical and status == "regressed" and before is not None:
            reasons.append(
                f"{metric} dropped from {before.passed}/{before.total} "
                f"to {current.passed}/{current.total}"
            )
    passed_before = set(baseline.passed_case_ids) if baseline is not None else set()
    newly_failing = [
        c.case_id
        for c in report.cases
        if c.critical and c.case_id in passed_before and not passes_critical(c, critical)
    ]
    if newly_failing:
        reasons.append(f"critical cases now failing: {', '.join(newly_failing)}")
    return Comparison(
        rows=rows, newly_failing_critical=newly_failing, blocking=bool(reasons), reasons=reasons
    )
