# Phase 8 — Langfuse and observability: implementation plan

> Branch `phase-8-observability` (worktree `dropgenius-phase8`). Inline TDD, one commit per task.
> Ledger: `.superpowers/sdd/2026-11-27-phase-8-observability/progress.md` (git-ignored).

## Goal

PRD §15 Phase 8: instrument model and agent calls with Langfuse, add trace IDs and
OpenTelemetry, Prometheus and Grafana with dashboards and alert rules, redaction, and a
deterministic Observer (FR-10) with incidents and an optional Telegram notifier.

**Exit criterion:** a failed workflow can be traced from the API request through the graph,
the agent, the tool and the external provider. Proven by
`tests/integration/test_observability_trace.py` and the live check.

## Architecture

```
FastAPI request ──(OTel server span, X-Trace-ID header, request_id/trace_id in logs)──┐
  └─ BackgroundTasks: run_pipeline(trace_context=W3C carrier)                          │
       └─ span "workflow product_pipeline"  (workflow.run_id, Langfuse app root)        │ one trace id
            └─ span "graph.node gather_leads"                                          │
                 └─ span "agent supplier_discovery" (langfuse type agent)              │
                      └─ span "tool searxng.search"   (langfuse type tool)             │
                           └─ httpx client span "GET" (http.response.status_code)  ────┘
SQLAlchemy + Redis spans as leaves. Model calls: span "llm.chat" + Langfuse generation.

One process-wide SDK TracerProvider (set as the global provider *before* Langfuse starts, so
Langfuse reuses it). Two processors:
  1. LangfuseSpanProcessor (existing masking hook) — exports only Langfuse spans + our
     "dropgenius" scope (workflow/node/agent/tool/llm spans). Never FastAPI/SQL/httpx spans.
  2. BatchSpanProcessor(RedactingSpanExporter(OTLP/HTTP)) → OTel Collector :4318 → Jaeger.
     Only when OTEL_EXPORT_ENABLED=true. The redacting exporter drops prompt/output payload
     attributes and masks secrets/emails in attributes, events and status messages.

Metrics: prometheus-client default registry, `GET /metrics` (open in development, needs
METRICS_TOKEN in production). Labels are bounded: route templates, status codes, provider
names from a fixed host map, never raw paths, ids, emails or keys.

Observer (`app/observer/`): deterministic rules over recent workflow runs, audit events,
approvals, an in-memory provider/LLM event log and provider/dependency health. Incidents are
audit_events rows (`incident.opened` / `incident.resolved`, entity_type `incident`) — no
migration. Background loop in the app lifespan (OBSERVER_INTERVAL_SECONDS, 0 = off) plus an
admin "evaluate now". Notifier: dry run (log) unless TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID
are both set. It never writes anything but its own audit rows.

Workflow ↔ trace without a migration: each pass's trace id/request id go into the LangGraph
checkpoint metadata (`config["metadata"]`, spike confirmed per-pass), read back by
`GET /api/v1/workflows/{id}/traces`; every span also carries `workflow.run_id` (Jaeger tag
search).

Infra: compose profile `observability`, run with `-p dropgenius-p8`-independent names:
`otel-collector` (contrib 0.165.0), `jaeger` (2.23.0, in-memory), `prometheus` (v3.16.0,
rules + promtool tests), `grafana` (13.3.1, provisioned datasources + dashboard). All ports on
127.0.0.1; images pinned by tag + digest.

## Global constraints

- No migrations, no table changes. No edits to memory files. Only this branch.
- Exact pins ≥ 2 weeks old: opentelemetry-sdk/api/exporter-otlp-proto-http 1.45.2,
  opentelemetry-instrumentation-{fastapi,sqlalchemy,redis,httpx} 0.66b2 (2026-10-29),
  prometheus-client 0.26.0 (2026-07-24); transitive asgiref 3.13.0, -asgi, -util-http 0.66b2.
- Tests never export (conftest blanks LANGFUSE keys and OTEL_EXPORT_ENABLED), never call
  Telegram, never need Docker images.
- Ports: backend 8011; Grafana 3001, Prometheus 9090, collector 4317/4318, Jaeger UI 16686.

## Review focus

Redaction (spans, logs, labels); approval/business tables untouched by the Observer; no
unbounded label cardinality; trace continuity into background tasks; Langfuse nesting
(app-root) still correct for AI features; GETs never write.

## Tasks

1. **Telemetry core** — `app/observability/telemetry.py` (provider, redacting exporter,
   instrumentation once per process, `current_trace_id()`), `app/observability/logging.py`
   (filter adding request_id/trace_id), RequestIDMiddleware → pure ASGI + `X-Trace-ID`,
   500 handler with request_id/trace_id. Settings: OTEL_EXPORT_ENABLED,
   OTEL_EXPORTER_OTLP_ENDPOINT, OTEL_SERVICE_NAME. Tests `tests/unit/test_telemetry.py`.
2. **Metrics** — `app/observability/metrics.py`, `MetricsMiddleware`, `GET /metrics` with
   dependency gauges, METRICS_TOKEN. Tests `tests/unit/test_metrics.py`.
3. **Providers and model calls** — `ObservedTransport` for the research HTTP client
   (provider metrics + event log), httpx client instrumentation, LLM metrics + `llm.chat`
   span, research `_guarded` as tool span, Langfuse export filter + app-root (drop the
   empty-context root). Tests `tests/unit/test_provider_telemetry.py`, tracing tests.
4. **Workflow tracing** — trace context into `run_pipeline`, workflow/node/agent/tool spans,
   workflow metrics, checkpoint metadata, `GET /workflows/{id}/traces`. Exit-criterion test
   `tests/integration/test_observability_trace.py`.
5. **Observer** — `app/observer/{rules,service,notify}.py`, `app/api/v1/observer.py`
   (`GET /observer/incidents`, `GET /observer/status`, `POST /observer/evaluate`), lifespan
   loop, observer metrics. Tests `tests/unit/test_observer_rules.py`,
   `tests/integration/test_observer.py`.
6. **Monitoring stack** — compose profile, collector/Jaeger/Prometheus/Grafana configs,
   `infra/monitoring/prometheus/alerts.yml` + `alerts.test.yml` (promtool), dashboard JSON.
   Tests `tests/unit/test_monitoring_config.py` (every alert metric exists, 127.0.0.1 binds,
   digests).
7. **Docs and live check** — README "Monitoring and alerts (Phase 8)", decisions 70+,
   threats T45+, `docs/phase-reports/phase-8.md`; live: backend :8011 on `dropgenius_p8`,
   failing workflow traced in Jaeger (+ Langfuse), Prometheus metric + alert, Observer
   incident; stop everything.
