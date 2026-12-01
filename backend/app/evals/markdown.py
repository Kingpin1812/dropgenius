"""A short Markdown report a person can read (written next to the JSON report)."""

from app.evals.baseline import Comparison
from app.evals.report import EvalReport

_STATUS = {
    "ok": "ok",
    "improved": "improved",
    "regressed": "REGRESSED",
    "below_min": "BELOW MIN",
    "missing": "MISSING",
}


def verdict(comparison: Comparison) -> str:
    if comparison.blocking:
        return "Release gate: BLOCKED — " + "; ".join(comparison.reasons)
    return "Release gate: passed"


def _rate(value: float | None) -> str:
    return "—" if value is None else f"{value:.0%}"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def to_markdown(report: EvalReport, comparison: Comparison) -> str:
    lines = [
        f"# Evaluation: {report.agent} ({report.mode})",
        "",
        f"- Dataset: `{report.dataset}` {report.dataset_version} "
        f"(sha256 `{report.dataset_sha256[:12]}…`), {len(report.cases)} cases",
        f"- Model: `{report.model}`, prompt version {report.prompt_version}"
        + (f", rules {report.rules_version}" if report.agent == "marketing_copy" else ""),
        f"- Run {report.run_id}, {report.started_at:%Y-%m-%d %H:%M} UTC; "
        f"latency p50 {report.latency_p50_ms} ms, p95 {report.latency_p95_ms} ms",
        "",
        f"**{verdict(comparison)}**",
        "",
        "| Metric | Critical | Minimum | Baseline | Now | Status |",
        "|---|---|---|---|---|---|",
    ]
    for row in comparison.rows:
        now = report.metrics.get(row.metric)
        shown = f"{now.passed}/{now.total} ({_rate(row.current_rate)})" if now else "missing"
        lines.append(
            f"| {row.metric} | {'yes' if row.critical else 'no'} | {_rate(row.min_rate)} | "
            f"{_rate(row.baseline_rate)} | {shown} | {_STATUS[row.status]} |"
        )
    failed = [c for c in report.cases if not c.passed]
    lines += ["", f"## Failed cases ({len(failed)})", ""]
    if not failed:
        lines.append("None.")
    for case in failed:
        broken = ", ".join(
            f"{m.name} ({m.detail})" if m.detail else m.name for m in case.metrics if not m.passed
        )
        mark = " **critical**" if case.critical else ""
        lines += [
            f"- `{case.case_id}`{mark}: {_cell(broken)}",
            f"  - output: {_cell(case.output_excerpt[:300])}",
        ]
    return "\n".join(lines) + "\n"
