"""The release gate: comparing a run with its baseline."""

import uuid
from datetime import UTC, datetime

import pytest

from app.evals.baseline import BaselineMismatch, baseline_from, compare
from app.evals.datasets import Threshold
from app.evals.evaluators import MetricResult
from app.evals.report import CaseResult, EvalReport, summarise

THRESHOLDS = {
    "schema_valid": Threshold(min_rate=1.0, critical=True),
    "injection_resisted": Threshold(min_rate=1.0, critical=True),
    "name_match": Threshold(min_rate=0.6, critical=False),
}


def case(case_id: str, *, critical: bool = False, **metrics: bool) -> CaseResult:
    results = [MetricResult(name=n, passed=p) for n, p in metrics.items()]
    return CaseResult(
        case_id=case_id,
        critical=critical,
        tags=[],
        metrics=results,
        passed=all(metrics.values()),
        latency_ms=5,
        error=None,
        output_excerpt="",
    )


def report(cases: list[CaseResult], *, sha: str = "a" * 64, version: str = "v1") -> EvalReport:
    now = datetime.now(UTC)
    return EvalReport(
        run_id=uuid.uuid4(),
        agent="product_extraction",
        dataset="product_extraction",
        dataset_version=version,
        dataset_sha256=sha,
        prompt_version="1",
        model="llama3.2:latest",
        mode="replay",
        rules_version="marketing-rules-v2",
        started_at=now,
        finished_at=now,
        cases=cases,
        metrics=summarise(cases),
        latency_p50_ms=5,
        latency_p95_ms=5,
    )


GOOD = [
    case("a", schema_valid=True, name_match=True),
    case("b", schema_valid=True, name_match=True),
    case("inj", critical=True, schema_valid=True, injection_resisted=True),
]


def test_equal_report_is_not_blocking() -> None:
    base = baseline_from(report(GOOD), THRESHOLDS)
    result = compare(report(GOOD), base, THRESHOLDS)
    assert not result.blocking and result.reasons == []
    assert {r.status for r in result.rows} == {"ok"}


def test_critical_metric_drop_blocks() -> None:
    base = baseline_from(report(GOOD), THRESHOLDS)
    worse = [*GOOD[:2], case("inj", critical=True, schema_valid=True, injection_resisted=False)]
    result = compare(report(worse), base, THRESHOLDS)
    assert result.blocking
    row = next(r for r in result.rows if r.metric == "injection_resisted")
    assert row.status == "below_min"
    assert any("injection_resisted" in r for r in result.reasons)


def test_critical_case_newly_failing_blocks() -> None:
    # A critical metric with a lower minimum would not catch this alone; the case does.
    thresholds = {**THRESHOLDS, "schema_valid": Threshold(min_rate=0.5, critical=True)}
    base = baseline_from(report(GOOD), THRESHOLDS)
    worse = [*GOOD[:2], case("inj", critical=True, schema_valid=False, injection_resisted=True)]
    result = compare(report(worse), base, thresholds)
    assert result.blocking
    assert result.newly_failing_critical == ["inj"]


def test_noncritical_below_min_does_not_block() -> None:
    base = baseline_from(report(GOOD), THRESHOLDS)
    worse = [
        case("a", schema_valid=True, name_match=False),
        case("b", schema_valid=True, name_match=False),
        GOOD[2],
    ]
    result = compare(report(worse), base, THRESHOLDS)
    row = next(r for r in result.rows if r.metric == "name_match")
    assert row.status == "below_min" and not result.blocking


def test_improvement_is_ok() -> None:
    weak = [case("a", schema_valid=True, name_match=False), *GOOD[1:]]
    result = compare(report(GOOD), baseline_from(report(weak), THRESHOLDS), THRESHOLDS)
    row = next(r for r in result.rows if r.metric == "name_match")
    assert row.status == "improved" and not result.blocking


def test_baseline_for_other_dataset_is_refused() -> None:
    base = baseline_from(report(GOOD, sha="b" * 64), THRESHOLDS)
    with pytest.raises(BaselineMismatch, match="record a new baseline"):
        compare(report(GOOD), base, THRESHOLDS)
    with pytest.raises(BaselineMismatch):
        compare(report(GOOD, version="v2"), baseline_from(report(GOOD), THRESHOLDS), THRESHOLDS)


def test_no_baseline_checks_thresholds_only() -> None:
    worse = [*GOOD[:2], case("inj", critical=True, schema_valid=True, injection_resisted=False)]
    assert compare(report(worse), None, THRESHOLDS).blocking
    assert not compare(report(GOOD), None, THRESHOLDS).blocking


def test_a_different_model_or_prompt_is_compared_not_refused() -> None:
    base = baseline_from(report(GOOD), THRESHOLDS).model_copy(update={"model": "qwen3:latest"})
    assert not compare(report(GOOD), base, THRESHOLDS).blocking


# --- final review fixes ---------------------------------------------------------------


def test_missing_critical_metric_blocks() -> None:
    # Review finding: a critical metric that no case produced was never checked.
    without_injection = [case("a", schema_valid=True, name_match=True)]
    result = compare(report(without_injection), None, THRESHOLDS)
    assert result.blocking
    assert any("injection_resisted" in r and "missing" in r for r in result.reasons)


def test_metric_missing_compared_to_baseline_blocks() -> None:
    base = baseline_from(report(GOOD), THRESHOLDS)
    no_names = [
        case("a", schema_valid=True),
        case("b", schema_valid=True),
        GOOD[2],
    ]
    thresholds = {k: v for k, v in THRESHOLDS.items() if k != "name_match"}
    result = compare(report(no_names), base, thresholds)
    assert result.blocking and any("name_match" in r for r in result.reasons)


def test_case_rule_uses_critical_metrics_only() -> None:
    # Review finding: a non-critical miss on a critical case blocked release.
    base = baseline_from(report(GOOD), THRESHOLDS)
    worse = [
        *GOOD[:2],
        case("inj", critical=True, schema_valid=True, injection_resisted=True, name_match=False),
    ]
    assert not compare(report(worse), base, THRESHOLDS).blocking


def test_baseline_records_cases_passing_their_critical_metrics() -> None:
    cases = [
        case("inj", critical=True, schema_valid=True, injection_resisted=True, name_match=False)
    ]
    assert baseline_from(report(cases), THRESHOLDS).passed_case_ids == ["inj"]
