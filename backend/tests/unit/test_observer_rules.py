"""Observer rules are deterministic: the same snapshot always gives the same findings."""

from datetime import UTC, datetime, timedelta

from app.observability.metrics import ProviderEvent
from app.observer.notify import DryRunNotifier, TelegramNotifier, format_message, make_notifier
from app.observer.rules import Finding, RunInfo, Snapshot, Thresholds, evaluate

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
T = Thresholds()


def rules(s: Snapshot) -> dict[str, list[Finding]]:
    out: dict[str, list[Finding]] = {}
    for f in evaluate(s, T):
        out.setdefault(f.rule, []).append(f)
    return out


def run(i: int, status: str = "failed") -> RunInfo:
    return RunInfo(f"run-{i}", status, "Save pricing settings first", NOW - timedelta(minutes=i))


def ev(provider: str, status: str, kind: str = "provider", **kw: float) -> ProviderEvent:
    return ProviderEvent(at=NOW.timestamp(), kind=kind, provider=provider, status=status, **kw)  # type: ignore[arg-type]


def test_quiet_system_has_no_findings() -> None:
    s = Snapshot(now=NOW, dependencies={"postgres": "ok", "redis": "ok"}, events=[ev("x", "2xx")])
    assert evaluate(s, T) == []


def test_each_failed_run_is_an_incident_with_its_trace() -> None:
    s = Snapshot(now=NOW, failed_runs=[run(1)], traces={"run-1": ["a" * 32]})
    [f] = rules(s)["workflow_failed"]
    assert f.severity == "warning" and f.trace_ids == ("a" * 32,) and f.run_ids == ("run-1",)
    assert "workflow_failure_spike" not in rules(s)


def test_failure_spike_at_threshold() -> None:
    s = Snapshot(now=NOW, failed_runs=[run(i) for i in range(T.failure_spike)])
    [spike] = rules(s)["workflow_failure_spike"]
    assert spike.severity == "critical" and len(spike.run_ids) == T.failure_spike


def test_dependency_down_is_critical() -> None:
    s = Snapshot(now=NOW, dependencies={"postgres": "ok", "redis": "error: ConnectionError"})
    [f] = rules(s)["dependency_down"]
    assert (f.subject, f.severity) == ("redis", "critical")


def test_provider_auth_errors_and_error_bursts() -> None:
    events = [ev("youtube", "403")] + [ev("searxng", s) for s in ("5xx", "timeout", "429")]
    found = rules(Snapshot(now=NOW, events=events))
    assert [f.subject for f in found["provider_auth"]] == ["youtube"]
    assert [f.subject for f in found["provider_errors"]] == ["searxng"]
    assert found["provider_errors"][0].evidence["by_status"] == {"5xx": 1, "timeout": 1, "429": 1}


def test_two_provider_errors_stay_below_threshold() -> None:
    found = rules(Snapshot(now=NOW, events=[ev("searxng", "5xx"), ev("searxng", "5xx")]))
    assert "provider_errors" not in found


def test_llm_errors_slowness_and_tokens() -> None:
    events = [ev("ollama", "timeout", kind="llm") for _ in range(3)]
    events += [ev("ollama", "success", kind="llm", latency_s=120.0, tokens=0) for _ in range(2)]
    events += [ev("ollama", "success", kind="llm", tokens=T.token_budget)]
    events += [ev("ollama", "success", kind="llm", tokens=1)]
    found = rules(Snapshot(now=NOW, events=events))
    assert {"llm_errors", "llm_slow", "token_spike"} <= set(found)


def test_stuck_runs_backlog_research_and_logins() -> None:
    s = Snapshot(
        now=NOW,
        stuck_runs=[run(99, "running")],
        old_pending_approvals=2,
        failed_research_runs=1,
        login_rate_limited=T.login_rate_limited,
        provider_health={"searxng": "unavailable", "youtube": "not_configured"},
    )
    found = rules(s)
    assert {"workflow_stuck", "approval_backlog", "agent_failures", "login_abuse"} <= set(found)
    assert [f.subject for f in found["provider_down"]] == ["searxng"]  # not_configured is fine


def test_fingerprint_key_is_stable_and_short() -> None:
    a = Finding("r", "info", "s", "t", "x", "y")
    b = Finding("r", "info", "s", "other title", "x", "y")
    assert a.key == b.key and len(a.key) == 32


def test_message_is_masked_fixed_text() -> None:
    f = Finding(
        "r", "critical", "s", "Title", "mail owner@example.com token=abc123", "Do X", ("t1",)
    )
    text = format_message(f)
    assert text.startswith("[DropGenius] CRITICAL: Title")
    assert "owner@example.com" not in text and "abc123" not in text and "Trace: t1" in text
    assert "RESOLVED" in format_message(f, resolved=True)


def test_notifier_is_dry_run_unless_both_telegram_values_are_set() -> None:
    from app.core.config import Settings

    assert isinstance(make_notifier(Settings(_env_file=None)), DryRunNotifier)
    only_token = Settings(_env_file=None, telegram_bot_token="123:abc")
    assert isinstance(make_notifier(only_token), DryRunNotifier)
    both = Settings(_env_file=None, telegram_bot_token="123:abc", telegram_chat_id="42")
    assert isinstance(make_notifier(both), TelegramNotifier)


def test_telegram_sends_one_message_without_a_real_network() -> None:
    import httpx

    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    notifier = TelegramNotifier(client, token="123456:SECRET", chat_id="42")
    assert notifier.send("hello") is True
    assert sent[0].url.path == "/bot123456:SECRET/sendMessage"
    assert b'"chat_id":"42"' in sent[0].content.replace(b" ", b"")
    failing = TelegramNotifier(
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401))),
        token="t",
        chat_id="c",
    )
    assert failing.send("x") is False
