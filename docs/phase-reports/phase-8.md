# Phase 8 report — Langfuse and observability

Branch `phase-8-observability`. Plan: `docs/superpowers/plans/2026-11-27-phase-8-observability.md`.
Usage: README §12b. Decisions 70–79 (`docs/architecture.md`), threats T45–T48 (`docs/threat-model.md`).

## PRD exit criterion

> A failed workflow can be traced from API request through graph, agent, tool, and external provider.

- **Test:** `backend/tests/integration/test_observability_trace.py::test_failed_workflow_is_traced_from_request_to_provider`.
  A real `SearxngConnector` on an instrumented, observed httpx client answering 503; the run fails ("Save pricing
  settings first"). The test walks parent ids from the provider's HTTP client span up to the API request span —
  `GET` → `tool searxng.search` → `agent supplier_discovery` → `graph.node gather_leads` →
  `workflow product_pipeline` → `POST /api/v1/workflows/product-pipeline` — all with the trace id from the
  response's `X-Trace-ID`; checks error statuses, the workflow/provider metric increments and
  `GET /workflows/{id}/traces`.
- **Live check (2026-11-30):** backend on 127.0.0.1:8011 (DB `dropgenius_p8`, SearXNG pointed at a closed port),
  profile `observability` up under project `dropgenius-p8`.
  - `POST /workflows/product-pipeline` → 202, `X-Trace-ID 61f9927b2b6e196cc675f30dafc13c5c`; run failed.
  - Jaeger (29 spans, one trace): request → 8 SQL → `workflow product_pipeline` (ERROR) → `graph.node gather_leads`
    → `agent supplier_discovery` (ERROR) → `tool searxng.search` (ERROR "Tool returned unavailable") → `GET`
    (ERROR ConnectError) …, `graph.node validate` (ERROR). Tag search `workflow.run_id=<run>` finds it.
  - Langfuse Cloud, same trace id: 7 observations, CHAIN workflow (app root) → SPAN nodes → AGENT → TOOL, levels ERROR.
  - Prometheus: target up; `dropgenius_workflow_runs_total{status="failed"}` 1, searxng `connection_error` counted;
    alerts **WorkflowFailed** and **ProviderServerErrors** firing.
  - Observer: `workflow_failed` incident carrying the trace id; `provider_errors` and `provider_down` for SearXNG;
    dry-run messages in the log with `request_id`/`trace_id`.
  - Grafana: healthy, dashboard "DropGenius operations" (18 panels), Prometheus + Jaeger datasources, query OK.
  - Secret scan of all 202 stored traces: 0 emails, 0 `Bearer`, 0 Langfuse keys, 0 `password=`.
  - Everything started was stopped (`docker compose -p dropgenius-p8 --profile observability down -v`, backend stopped).

## What was built

| PRD bullet | Result |
|---|---|
| Langfuse for model and agent calls | Langfuse shares the app's tracer provider; it exports its own spans plus our `dropgenius` scope (workflow, node, agent, tool, `llm.chat`), never FastAPI/SQL/HTTP spans. AI workflows stay in the request trace (Langfuse app root). Research source calls are tool observations. |
| Trace ids + OpenTelemetry | FastAPI, SQLAlchemy (engine tracer), Redis, httpx (research client), model calls (`llm.chat` with tokens), LangGraph passes and nodes. `X-Trace-ID`/`X-Request-ID` on every response, both in every app log line and in 500 bodies. Background workflows continue the request trace via W3C context; trace ids per pass stored in checkpoint metadata. |
| Prometheus and Grafana | `GET /metrics`; compose profile with collector, Jaeger, Prometheus, Grafana; provisioned datasources and dashboard. |
| Dashboards and alert rules | 14 rules: backend down (Observer host), Observer stalled, Postgres/Redis down, 5xx rate, p95, workflow failed / spike, agent failures, provider 401/403, 429, 5xx/timeouts, model errors, token budget; promtool tests pass. |
| Redaction | Span/event/status redaction, collector deletion, masked logs, bounded labels (T45). |
| Observer + notification | `app/observer/`: 13 deterministic rules, audit-row incidents, loop + API, dry-run/Telegram. |

## Tests

See the final report of the run for exact counts. New test files: `tests/unit/test_telemetry.py`,
`test_metrics.py`, `test_provider_telemetry.py`, `test_observer_rules.py`, `test_monitoring_config.py`,
`tests/integration/test_observability_trace.py`, `test_observer.py`; changed: `tests/unit/test_tracing.py`
(the Phase 2 "workflow is a root" test now asserts the app-root behaviour), `tests/conftest.py` (blanks OTel export
and Telegram).

## Known limitations / deferred

- Jaeger is in memory (traces vanish on restart). No Alertmanager: alerts are visible in Prometheus/Grafana; the
  Observer is the notifying path.
- The checkpoint pool (raw psycopg) and the Langfuse/OTLP exporters are not traced; the dashboard proxy does not
  forward `traceparent` yet (frontend unchanged in this phase; an incidents page in the dashboard is a follow-up).
- The server span of a request that starts a background workflow lasts until the workflow pass ends (Starlette runs
  background tasks inside the request); the latency metric stops at the last response byte, so it is unaffected.
- A run that fails before its first checkpoint has no stored trace id (log line and `workflow.run_id` tag still find it).
- New 5xx/route series start at their first request, so `increase()` can miss the very first 5xx of a new route.
- Observer incidents live in `audit_events`; retention/purge comes with Phase 11.
- Grafana 13.3.1 was the newest tag older than two weeks; 13.3.2 (security release, 2026-11-24) can be adopted
  after 2026-12-08.
- Pre-existing order dependency (noted in Phase 2): running `test_tracing.py` before `test_llm_provider.py` breaks
  two malformed-response tests; the normal alphabetical order is unaffected.

## Owner actions (optional)

- Add `GRAFANA_ADMIN_PASSWORD`, set `OTEL_EXPORT_ENABLED=true` and change `OTEL_EXPORTER_OTLP_ENDPOINT` to port 4318
  in `.env` to use the monitoring stack.
- Telegram: create a bot, then set both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
