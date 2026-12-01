"""Deterministic alert rules (FR-10). Pure functions: a snapshot in, findings out.

No AI decides anything here. Every threshold is explicit, and every recommendation is fixed
text that tells a human what to check; the Observer never changes business data, budgets,
suppliers, prices or configuration itself.
"""

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from app.observability.metrics import ProviderEvent

Severity = Literal["info", "warning", "critical"]
PROVIDER_ERROR_STATUSES = {"401", "403", "429", "5xx", "timeout", "connection_error"}
AUTH_STATUSES = {"401", "403"}


@dataclass(frozen=True)
class Thresholds:
    window_minutes: int = 15
    failure_spike: int = 3  # failed workflow passes in the window
    stuck_minutes: int = 30  # a run "running" with no progress for this long
    approval_age_hours: int = 24
    provider_errors: int = 3  # per provider in the window
    llm_errors: int = 3
    slow_llm_seconds: float = 90.0
    slow_llm_calls: int = 2
    token_budget: int = 200_000  # tokens in the window
    login_rate_limited: int = 3  # audited blocks (one per account per window)


@dataclass(frozen=True)
class RunInfo:
    id: str
    status: str
    error: str | None
    updated_at: datetime


@dataclass(frozen=True)
class Snapshot:
    now: datetime
    failed_runs: list[RunInfo] = field(default_factory=list)  # failed within the window
    stuck_runs: list[RunInfo] = field(default_factory=list)
    old_pending_approvals: int = 0
    failed_research_runs: int = 0
    login_rate_limited: int = 0
    events: list[ProviderEvent] = field(default_factory=list)  # within the window
    dependencies: dict[str, str] = field(default_factory=dict)  # name -> "ok" / error
    provider_health: dict[str, str] = field(default_factory=dict)  # name -> status
    traces: dict[str, list[str]] = field(default_factory=dict)  # run id -> trace ids


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: Severity
    subject: str
    title: str
    summary: str
    recommendation: str
    trace_ids: tuple[str, ...] = ()
    run_ids: tuple[str, ...] = ()
    evidence: dict[str, Any] = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        return f"{self.rule}:{self.subject}"

    @property
    def key(self) -> str:
        """Stable 32-character id for this condition (audit entity_id)."""
        return hashlib.sha256(self.fingerprint.encode()).hexdigest()[:32]


RECOMMEND = {
    "dependency_down": (
        "Check that Docker Desktop is running, then `docker compose --profile core up -d`. "
        "The backend reconnects by itself."
    ),
    "workflow_failed": (
        "Open the run's trace (GET /api/v1/workflows/{id}/traces) and read the failing "
        "node; fix the cause (for example pricing settings, a preferred offer, or the "
        "DropShop key or connection for a listing), then start "
        "the workflow again."
    ),
    "workflow_failure_spike": (
        "Several workflows failed recently: look for a shared cause (database, provider, "
        "settings) in the traces before starting more runs."
    ),
    "workflow_stuck": (
        "The run made no progress: check the backend log for its trace id. A run left "
        "running by a restart is failed automatically when its product starts a new run."
    ),
    "approval_backlog": "An admin should review the pending approvals (Approvals page).",
    "provider_errors": (
        "Check the provider's status page and your quota. Wait before retrying; do not "
        "raise limits or switch providers without a decision."
    ),
    "provider_auth": (
        "The provider rejected our credentials (401/403): check the key in .env and the "
        "account's permissions, then restart the backend."
    ),
    "provider_down": "Start or check the provider (for SearXNG: docker compose --profile "
    "research up -d; for Ollama: ollama serve).",
    "llm_errors": "Check that Ollama is running and the model is installed (ollama list).",
    "llm_slow": (
        "Model calls are unusually slow: close other heavy programs or use a smaller model; "
        "do not change the timeout without a decision."
    ),
    "token_spike": "Token use is above the budget for the window: find the caller in Langfuse.",
    "agent_failures": "Research runs failed: open the run in the dashboard and check its warnings.",
    "login_abuse": (
        "Many blocked logins: someone may be guessing passwords. Check the audit log for the "
        "targeted accounts; consider a stronger password."
    ),
}


def _w(minutes: int) -> str:
    return f"in the last {minutes} minutes"


def evaluate(s: Snapshot, t: Thresholds) -> list[Finding]:
    findings: list[Finding] = []
    win = _w(t.window_minutes)

    for name, result in sorted(s.dependencies.items()):
        if result != "ok":
            findings.append(
                Finding(
                    "dependency_down",
                    "critical",
                    name,
                    f"{name} is unreachable",
                    f"The {name} readiness check returned '{result}'.",
                    RECOMMEND["dependency_down"],
                    evidence={"check": result},
                )
            )

    for run in s.failed_runs:
        traces = tuple(s.traces.get(run.id, []))
        findings.append(
            Finding(
                "workflow_failed",
                "warning",
                run.id,
                "A workflow run failed",
                f"Run {run.id} failed: {run.error or 'no error recorded'}.",
                RECOMMEND["workflow_failed"],
                trace_ids=traces,
                run_ids=(run.id,),
                evidence={"error": run.error, "updated_at": run.updated_at.isoformat()},
            )
        )
    if len(s.failed_runs) >= t.failure_spike:
        runs = s.failed_runs[:10]
        findings.append(
            Finding(
                "workflow_failure_spike",
                "critical",
                "product_pipeline",
                "Workflow failures are spiking",
                f"{len(s.failed_runs)} workflow runs failed {win} (threshold {t.failure_spike}).",
                RECOMMEND["workflow_failure_spike"],
                trace_ids=tuple(tid for r in runs for tid in s.traces.get(r.id, [])[:1]),
                run_ids=tuple(r.id for r in runs),
                evidence={"failed": len(s.failed_runs), "threshold": t.failure_spike},
            )
        )

    for run in s.stuck_runs:
        findings.append(
            Finding(
                "workflow_stuck",
                "warning",
                run.id,
                "A workflow run looks stuck",
                f"Run {run.id} has been running without progress since "
                f"{run.updated_at.isoformat()} (over {t.stuck_minutes} minutes).",
                RECOMMEND["workflow_stuck"],
                trace_ids=tuple(s.traces.get(run.id, [])),
                run_ids=(run.id,),
            )
        )

    if s.old_pending_approvals:
        findings.append(
            Finding(
                "approval_backlog",
                "info",
                "approvals",
                "Approvals are waiting",
                f"{s.old_pending_approvals} approval(s) pending for over "
                f"{t.approval_age_hours} hours.",
                RECOMMEND["approval_backlog"],
                evidence={"pending": s.old_pending_approvals},
            )
        )

    providers = sorted({e.provider for e in s.events if e.kind == "provider"})
    for provider in providers:
        mine = [e for e in s.events if e.kind == "provider" and e.provider == provider]
        auth = [e for e in mine if e.status in AUTH_STATUSES]
        errors = [e for e in mine if e.status in PROVIDER_ERROR_STATUSES]
        by_status: dict[str, int] = {}
        for e in errors:
            by_status[e.status] = by_status.get(e.status, 0) + 1
        if auth:
            findings.append(
                Finding(
                    "provider_auth",
                    "critical",
                    provider,
                    f"{provider} rejected our credentials",
                    f"{len(auth)} call(s) to {provider} answered 401/403 {win}.",
                    RECOMMEND["provider_auth"],
                    evidence={"by_status": by_status},
                )
            )
        if len(errors) >= t.provider_errors:
            findings.append(
                Finding(
                    "provider_errors",
                    "warning",
                    provider,
                    f"{provider} is failing",
                    f"{len(errors)} of {len(mine)} calls to {provider} failed {win} "
                    f"(threshold {t.provider_errors}).",
                    RECOMMEND["provider_errors"],
                    evidence={"by_status": by_status, "calls": len(mine)},
                )
            )

    for name, health in sorted(s.provider_health.items()):
        if health == "unavailable":
            findings.append(
                Finding(
                    "provider_down",
                    "warning",
                    name,
                    f"{name} is not reachable",
                    f"The {name} health check failed.",
                    RECOMMEND["provider_down"],
                )
            )

    llm = [e for e in s.events if e.kind == "llm"]
    llm_errors = [e for e in llm if e.status != "success"]
    if len(llm_errors) >= t.llm_errors:
        findings.append(
            Finding(
                "llm_errors",
                "warning",
                "llm",
                "Model calls are failing",
                f"{len(llm_errors)} model call(s) failed {win} (threshold {t.llm_errors}).",
                RECOMMEND["llm_errors"],
                evidence={"failed": len(llm_errors), "calls": len(llm)},
            )
        )
    slow = [e for e in llm if e.status == "success" and e.latency_s >= t.slow_llm_seconds]
    if len(slow) >= t.slow_llm_calls:
        findings.append(
            Finding(
                "llm_slow",
                "warning",
                "llm",
                "Model calls are unusually slow",
                f"{len(slow)} model call(s) took over {t.slow_llm_seconds:.0f} s {win}.",
                RECOMMEND["llm_slow"],
                evidence={"slow": len(slow)},
            )
        )
    tokens = sum(e.tokens for e in llm)
    if tokens > t.token_budget:
        findings.append(
            Finding(
                "token_spike",
                "warning",
                "llm",
                "Token use is above budget",
                f"{tokens} tokens used {win} (budget {t.token_budget}).",
                RECOMMEND["token_spike"],
                evidence={"tokens": tokens, "budget": t.token_budget},
            )
        )

    if s.failed_research_runs:
        findings.append(
            Finding(
                "agent_failures",
                "warning",
                "product_research",
                "Research runs failed",
                f"{s.failed_research_runs} research run(s) failed {win}.",
                RECOMMEND["agent_failures"],
                evidence={"failed": s.failed_research_runs},
            )
        )

    if s.login_rate_limited >= t.login_rate_limited:
        findings.append(
            Finding(
                "login_abuse",
                "warning",
                "auth",
                "Many blocked logins",
                f"{s.login_rate_limited} login attempts were blocked {win}.",
                RECOMMEND["login_abuse"],
                evidence={"blocked": s.login_rate_limited},
            )
        )
    return findings
