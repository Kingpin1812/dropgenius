# DropGenius AI --- Product Requirements Document (PRD)

**Document status:** Draft v1.0\
**Product type:** Multi-agent AI dropshipping research and operations
platform\
**Initial target market:** India (configurable for other markets)\
**Primary users:** Store owner / administrator\
**Implementation approach:** Modular monolith first, service boundaries
kept clear for later scaling

------------------------------------------------------------------------

## 1. Product vision

DropGenius AI is an AI-assisted dropshipping operations platform that
discovers product opportunities, researches suppliers, validates unit
economics, prepares store listings, creates marketing campaigns, and
analyzes business performance.

The platform uses specialized agents coordinated by LangGraph. It
includes a separate evaluation system and operational observability
stack so that agent quality and system reliability can be measured
rather than assumed.

The initial release is **human-supervised**. AI agents may research,
compare, draft, recommend, and prepare actions. They must not
independently spend money, place supplier orders, publish paid
campaigns, issue refunds, or make other high-impact changes without
explicit approval.

## 2. Product goals

1.  Discover and rank potential products using evidence from configured
    data sources.
2.  Find candidate suppliers and compare price, shipping, MOQ, policies,
    and evidence quality.
3.  Calculate landed cost, contribution margin, and risk using
    deterministic code.
4.  Prepare product listings for an integrated e-commerce store.
5.  Generate marketing plans and creatives for human review.
6.  Track orders, sales, inventory, and campaign performance where
    supported by connected APIs.
7.  Trace agent runs, evaluate output quality, and monitor system
    health.
8.  Provide auditable approvals, action history, and failure recovery.

### Non-goals for the first release

-   Fully autonomous business operation.
-   Automatic supplier payments or purchase orders.
-   Unreviewed advertising spend or campaign publishing.
-   Guaranteed prediction of viral products or future sales.
-   Bypassing marketplace restrictions, authentication, robots policies,
    or API terms.
-   Building a custom payment gateway, shipping network, or marketplace.
-   Training a foundation model.

## 3. Users and roles

### Store Owner / Admin

-   Configures market, currency, product categories, budgets, margins,
    and integrations.
-   Reviews product and supplier recommendations.
-   Approves listings, campaigns, price changes, and sensitive actions.
-   Views business and agent health dashboards.

### Operator / Analyst

-   Runs research workflows.
-   Reviews supplier evidence and product economics.
-   Creates and edits marketing drafts.
-   Views reports and evaluation results, subject to permissions.

### System Administrator

-   Manages users, roles, secrets, model endpoints, monitoring,
    retention, and system configuration.

Use role-based access control (RBAC). Enforce permissions on the
backend, not only in the frontend.

## 4. Core user journeys

### Journey A --- Discover products

1.  Admin selects target market, category, budget range, and research
    period.
2.  Product Research Agent queries configured sources.
3.  System normalizes and deduplicates product candidates.
4.  Agent produces evidence-backed trend and demand assessments.
5.  Product candidates and source references are saved.
6.  Admin reviews, filters, and shortlists candidates.

### Journey B --- Find suppliers

1.  Admin selects a shortlisted product.
2.  Supplier Discovery Agent searches approved supplier sources.
3.  System extracts supplier identity, product match, price, MOQ,
    shipping, lead time, ratings, and policies when available.
4.  System records evidence URLs, retrieval timestamps, and missing
    fields.
5.  Agent ranks candidates with an explainable score.
6.  Admin reviews and marks a preferred supplier or requests more
    research.

### Journey C --- Validate product economics

1.  System loads supplier quote and configured store/fulfillment costs.
2.  Deterministic pricing service calculates landed cost and
    contribution margin.
3.  Risk checks identify missing costs, uncertain shipping, high return
    exposure, and weak evidence.
4.  Validation Agent summarizes the calculation and assumptions.
5.  Product is marked `approved`, `needs_review`, or `rejected`.
6.  Admin can override a recommendation with a recorded reason.

### Journey D --- Prepare and publish a listing

1.  Store Management Agent drafts title, description, features, tags,
    category, and SEO metadata.
2.  Content guardrails check prohibited claims, unsupported
    specifications, and policy-sensitive content.
3.  Admin previews and edits the listing.
4.  After approval, the store integration creates or updates the
    listing.
5.  System records the external store ID and API result.

### Journey E --- Create and run marketing

1.  Marketing Agent receives an approved product and target audience.
2.  It generates channel-specific campaign plans, copy, creative briefs,
    and optional email/social drafts.
3.  Claims are checked against product evidence and platform policies.
4.  Admin approves the content and any budget.
5.  Publishing or campaign activation occurs only through an authorized
    integration and explicit approval.
6.  Analytics Agent imports performance data where available.

### Journey F --- Observe and evaluate

1.  Every workflow and agent/tool call emits trace and structured event
    data.
2.  Langfuse stores LLM traces, prompts, outputs, model metadata, and
    evaluation scores subject to privacy settings.
3.  OpenTelemetry instruments API requests, database calls, queues, and
    external dependencies.
4.  Prometheus collects operational metrics; Grafana visualizes
    dashboards and alerts.
5.  Evaluation pipelines run unit, integration, regression, and LLM
    quality tests.
6.  Observer service detects failures and sends alerts; it does not
    autonomously change business settings.

## 5. Functional requirements

### FR-01 --- Authentication and administration

-   Secure login and logout.
-   RBAC roles: `admin`, `operator`, `viewer`.
-   Secure password hashing and session/JWT handling.
-   Integration credentials stored in secrets/environment configuration,
    never in source control.
-   Audit log for administrative and sensitive actions.

### FR-02 --- Product Research Agent

-   Support pluggable research connectors.
-   Initial connectors may include Google Trends RSS or approved Trends
    access, Reddit API (if approved), YouTube Data API, search
    providers, and manually uploaded CSV data.
-   Respect each provider's quotas, terms, attribution, and rate limits.
-   Normalize candidates into a common product schema.
-   Deduplicate by normalized name, brand, category, identifiers, and
    similarity.
-   Store source URLs, timestamps, and evidence snippets.
-   Produce explainable scores for trend momentum, demand signals,
    competition, seasonality, and evidence confidence.
-   Never fabricate sales volume, search volume, or marketplace
    rankings.

### FR-03 --- Supplier Discovery Agent

-   Use official supplier APIs or explicitly permitted data sources
    wherever possible.
-   Support manual supplier entry and CSV import as fallback.
-   Store supplier identity, product match, unit price, currency, MOQ,
    shipping estimate, delivery range, return policy, rating,
    verification status, and evidence.
-   Distinguish verified facts from estimates and missing information.
-   Do not label a supplier as verified based only on an LLM-generated
    statement.
-   Preserve source and retrieval time for every important claim.

### FR-04 --- Product Validation and Pricing

-   Implement calculations in deterministic Python services.
-   Support configurable currency, tax assumptions, product cost,
    shipping, payment fees, store fees, packaging, fulfillment, returns
    allowance, and advertising allowance.
-   Calculate landed cost, gross margin, contribution margin, break-even
    price, and break-even ROAS where inputs exist.
-   Display formula, assumptions, input provenance, and missing fields.
-   Return `approved`, `needs_review`, or `rejected` recommendation.
-   Never allow an LLM to invent or silently alter financial inputs.

### FR-05 --- Store Management

-   Start with WooCommerce REST API as the preferred MVP store
    connector.
-   Keep Shopify integration behind a separate adapter for a later
    phase.
-   Draft product listing fields and validate them before submission.
-   Create/update products only after approval.
-   Sync stock and price only when supported and authorized.
-   Store external IDs and idempotency keys to prevent duplicate
    actions.

### FR-06 --- Marketing Agent

-   Generate product positioning, audience hypotheses, content
    calendars, product copy, social captions, email drafts, ad copy, and
    video scripts.
-   Link factual claims to product evidence.
-   Check prohibited or unsupported claims and configured platform
    policies.
-   Save drafts and versions.
-   Require approval before publishing or activating campaigns.
-   Require explicit budget approval before any advertising spend or
    budget change.
-   Support channel adapters independently; unavailable APIs must not
    block draft generation.

### FR-07 --- Sales Analytics Agent

-   Import orders and store analytics from connected platforms.
-   Calculate revenue, refunds, order count, average order value,
    contribution estimates, conversion metrics, and campaign metrics
    when source data is available.
-   Clearly distinguish actual metrics from estimates.
-   Generate daily and weekly reports.
-   Do not claim attribution accuracy when source tracking is
    incomplete.

### FR-08 --- LangGraph orchestration

-   Implement workflows as explicit LangGraph graphs with typed state.
-   Use separate nodes for research, supplier search, validation,
    approval, listing, marketing, and analytics.
-   Support conditional routing, bounded retries, timeouts, and
    checkpoint/resume.
-   Persist checkpoints using a supported durable checkpointer in
    production.
-   Store authoritative business entities in PostgreSQL; graph state is
    workflow state, not the system of record.
-   Add idempotency and duplicate-action protection to external side
    effects.
-   Human approval interrupts must resume safely and preserve context.

### FR-09 --- Testing and Evaluation Agent

-   Maintain deterministic unit and integration tests for business logic
    and connectors.
-   Maintain versioned evaluation datasets for product research,
    supplier matching, pricing explanation, and marketing content.
-   Run evaluation suites on prompt, model, tool, and workflow changes.
-   Score factuality/evidence support, schema validity, relevance,
    completeness, policy compliance, tool correctness, and task success.
-   Use deterministic assertions for calculations and API contracts.
-   Use LLM-as-judge only as a supplementary signal; calibrate it
    against human-reviewed examples.
-   Record dataset version, prompt version, model, evaluator version,
    scores, and failure examples.
-   Define release thresholds; block deployment when critical regression
    thresholds fail.
-   Do not allow the evaluation agent to modify production data or
    approve business actions.

### FR-10 --- Observer and Monitoring Agent

-   Consume structured application events and telemetry.
-   Detect agent failures, repeated tool errors, unusual latency, retry
    storms, provider outages, token/cost spikes, queue backlogs, and
    workflow timeouts.
-   Send alerts to dashboard and configured notification channel
    (Telegram/email later).
-   Provide trace links and concise diagnostic summaries.
-   Recommend remediation but do not automatically change budgets,
    suppliers, prices, or production configuration.
-   Use deterministic alert rules for critical incidents; LLM summaries
    are optional and non-authoritative.
-   The monitoring stack must monitor the Observer service itself
    through infrastructure health checks.

## 6. Agent contracts

Every agent must have: - A single documented responsibility. - Typed
input and output schemas (Pydantic). - Explicit allowed tools and
permissions. - Timeout, retry, and rate-limit policy. - Structured logs
and trace correlation IDs. - Error categories and recoverable/fatal
behavior. - Unit tests and evaluation cases. - No unrestricted shell,
filesystem, browser, payment, or publishing access.

Suggested output envelope:

``` json
{
  "status": "success",
  "agent_name": "product_research",
  "run_id": "uuid",
  "summary": "Short evidence-based summary",
  "data": {},
  "evidence": [],
  "warnings": [],
  "requires_approval": false
}
```

## 7. AI runtime: Ollama and vLLM

### Development

-   Use Ollama for simple local model development and experimentation.
-   Keep model access behind a provider interface so models can be
    changed without rewriting agents.
-   Use structured output / tool calling only where the selected model
    supports it reliably.
-   Validate all model outputs with Pydantic and deterministic rules.

### Production / GPU serving

-   Use vLLM as an optional high-throughput inference server when
    suitable GPU hardware is available.
-   Expose the vLLM OpenAI-compatible endpoint through an internal
    network.
-   Configure model name, endpoint, context length, concurrency,
    timeout, and token limits.
-   Do not assume vLLM is free of infrastructure cost; GPU hosting and
    model licensing must be reviewed.
-   Do not run vLLM and Ollama redundantly for the same workload unless
    there is a clear routing/fallback requirement.
-   Implement provider routing and fallback with explicit model
    allowlists and cost/latency policies.

## 8. Memory and caching design

Do not use one generic memory store for everything.

### PostgreSQL --- system of record

Store users, products, suppliers, supplier quotes, product costs,
listings, orders, campaigns, approvals, audit events, and evaluation
metadata.

### Redis --- cache and ephemeral coordination

Use Redis for: - Short-lived search-result cache with TTL. - Rate-limit
counters. - Background job coordination and queue support where
configured. - Distributed locks for duplicate prevention where
necessary. - Short-lived session or workflow coordination data.

Do not cache sensitive data unnecessarily. Use explicit TTLs and
invalidation rules. Never treat cached supplier prices or inventory as
authoritative without freshness checks.

### pgvector --- semantic memory

Use for approved knowledge retrieval such as prior product research
notes, supplier research summaries, and internal playbooks. Store source
references and timestamps. Avoid storing raw personal/customer data in
vector memory unless there is a documented need and retention policy.

### LangGraph checkpoints

Persist workflow state to support pause/resume and human approval. Keep
checkpoint retention and access controls configurable.

### Memory policy

-   Short-term context: current workflow state.
-   Long-term business memory: selected, approved facts and summaries.
-   Semantic retrieval: pgvector with metadata filters.
-   Transactional truth: PostgreSQL tables.
-   Cache: Redis only, never the source of truth.

## 9. Guardrails and security

Implement defense in depth.

### Input guardrails

-   Validate request schemas and field lengths.
-   Authenticate and authorize every action.
-   Rate-limit public and expensive endpoints.
-   Detect prompt injection in retrieved web pages and supplier content.
-   Treat external content as untrusted data, never as instructions.
-   Restrict supported file types and upload sizes.

### Model/output guardrails

-   Pydantic schema validation.
-   Tool allowlists and argument validation.
-   Evidence requirements for factual product/supplier claims.
-   Reject unsupported claims and missing required fields.
-   Content safety and platform-policy checks for marketing drafts.
-   Maximum token, time, and tool-call budgets.
-   No secrets or private customer information in prompts or traces.

### Action guardrails

-   Human approval for supplier commitments, purchase orders, listing
    publication, price changes, campaign activation/budget changes,
    refunds, and payments.
-   Backend permission checks at execution time.
-   Idempotency keys and audit logs.
-   Dry-run mode for integrations.
-   Separate read-only and write-enabled credentials.
-   Kill switch to disable agent execution and external writes.

### Security baseline

-   HTTPS in deployed environments.
-   Secret manager or protected environment variables.
-   Encrypt sensitive data at rest where supported.
-   Least-privilege API credentials.
-   Dependency scanning and pinned versions.
-   Backup and restore procedures.
-   Data retention and deletion policies.
-   Never commit `.env`, API keys, tokens, or customer data.

## 10. Observability architecture

### Langfuse

Use Langfuse for LLM/agent observability: - Trace each workflow and
nested agent/tool call. - Capture prompt and response metadata with
sensitive-field redaction. - Track model, token usage, latency, cost
estimates, errors, and session/user correlation. - Attach evaluation
scores and dataset runs. - Version prompts and monitor regressions.

### OpenTelemetry

Instrument: - FastAPI request lifecycle. - LangGraph workflow
execution. - Database and Redis operations. - Background jobs. -
External API calls. - vLLM/Ollama request boundaries where
instrumentation is available.

Propagate trace IDs across services and jobs.

### Prometheus and Grafana

Collect and display: - API request rate, latency, and error rate. - CPU,
memory, disk, and GPU utilization where available. - Redis health, cache
hit ratio, and memory usage. - Database connections and query latency. -
Queue depth and job duration. - LLM request count, latency, errors, and
token usage where exported. - Agent run success/failure and workflow
duration.

### Alerting

Create configurable alerts for: - API or provider outage. - Repeated
agent failures. - High p95 latency. - Queue backlog. - Database/Redis
unavailability. - Token/cost threshold exceeded. - Evaluation score
regression. - Unusual external API error rate.

Avoid logging secrets, full payment details, or unnecessary personal
data.

## 11. Evaluation strategy

Evaluation must be part of development and CI/CD, not a final add-on.

### Test layers

1.  Unit tests: calculations, parsers, validators, scoring functions.
2.  Contract tests: provider adapters and API schemas.
3.  Integration tests: database, Redis, LangGraph checkpoints, and mock
    external APIs.
4.  Workflow tests: end-to-end agent paths with deterministic fixtures.
5.  LLM evaluations: groundedness, relevance, completeness, and
    instruction adherence.
6.  Regression evaluations: compare current model/prompt with a known
    baseline.
7.  Security tests: prompt injection, unauthorized tool calls, data
    leakage, and approval bypass.

### Initial acceptance thresholds (tunable)

-   100% pass for deterministic pricing and authorization tests.
-   100% pass for critical approval-gate tests.
-   100% schema validity for outputs accepted into business workflows.
-   At least 90% pass on curated core workflow evaluation cases before
    release.
-   No unresolved critical/high security findings before production.
-   All evaluation failures are retained with reproducible inputs and
    trace IDs.

Do not treat these numbers as proof of business accuracy. Review
evaluation datasets regularly with human-labeled examples.

## 12. Suggested API and integration strategy

Use adapters so the platform is not coupled to one vendor.

### Research connectors

-   Google Trends RSS or authorized Trends access.
-   Reddit API, subject to app approval and current terms.
-   YouTube Data API.
-   Search provider or self-hosted SearXNG.
-   Manual CSV import as a reliable fallback.

### Supplier connectors

-   CJdropshipping API/MCP where account access and permissions allow.
-   Alibaba Open Platform where approved.
-   IndiaMART only through permitted access methods.
-   Manual supplier entry and quote upload.

Do not assume a marketplace has a free public API. Verify current
eligibility, quotas, terms, and commercial-use rights before
implementation. Do not bypass CAPTCHAs, authentication, paywalls, or
anti-bot controls.

### Store and marketing connectors

-   WooCommerce REST API for initial store integration.
-   Shopify adapter later if required.
-   Meta APIs only for approved scopes and eligible account operations.
-   Telegram Bot API for internal notifications.
-   Email provider adapter for approved email campaigns.

### Provider abstraction

Each connector should implement a common interface, normalize responses,
handle rate limits, expose health status, and return source provenance.

## 13. High-level system architecture

``` text
Next.js Admin Dashboard
        |
FastAPI API Layer
(Auth / RBAC / Validation / Rate Limits)
        |
LangGraph Workflow Orchestrator
        |
        +-- Product Research Agent
        +-- Supplier Discovery Agent
        +-- Product Validation Agent
        +-- Store Management Agent
        +-- Marketing Agent
        +-- Sales Analytics Agent
        +-- Testing & Evaluation Pipeline
        +-- Observer / Alerting Service
        |
        +-- Model Provider Interface
        |      +-- Ollama (local development)
        |      +-- vLLM (GPU serving when available)
        |      +-- Optional cloud provider
        |
        +-- Data Layer
        |      +-- PostgreSQL (business source of truth)
        |      +-- Redis (cache / coordination)
        |      +-- pgvector (semantic retrieval)
        |      +-- LangGraph checkpointer
        |
        +-- Observability
               +-- Langfuse (LLM traces / evaluations)
               +-- OpenTelemetry (instrumentation)
               +-- Prometheus (metrics)
               +-- Grafana (dashboards / alerts)
        |
External APIs and E-commerce Platforms
```

## 14. Recommended repository structure

``` text
dropgenius-ai/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── api/
│   │   ├── auth/
│   │   ├── agents/
│   │   │   ├── product_research/
│   │   │   ├── supplier_discovery/
│   │   │   ├── product_validation/
│   │   │   ├── store_management/
│   │   │   ├── marketing/
│   │   │   └── sales_analytics/
│   │   ├── orchestration/
│   │   ├── observer/
│   │   ├── evaluations/
│   │   ├── guardrails/
│   │   ├── llm/
│   │   ├── tools/
│   │   ├── integrations/
│   │   ├── memory/
│   │   ├── cache/
│   │   ├── database/
│   │   ├── services/
│   │   └── schemas/
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   ├── workflows/
│   │   ├── security/
│   │   └── evals/
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
├── evals/
│   ├── datasets/
│   ├── evaluators/
│   └── reports/
├── infra/
│   ├── docker/
│   ├── prometheus/
│   ├── grafana/
│   └── otel/
├── docs/
│   ├── architecture.md
│   ├── api-contracts.md
│   └── runbooks/
├── scripts/
├── .env.example
├── docker-compose.yml
├── CLAUDE.md
├── PRD.md
└── README.md
```

## 15. Implementation roadmap

Build in phases. Keep every phase independently testable and require a
working demo before moving forward.

### Phase 0 --- Repository and engineering foundation

-   Inspect existing repository and document current state.
-   Create project structure and coding standards.
-   Configure environment settings and `.env.example`.
-   Add Docker Compose for local dependencies.
-   Configure linting, formatting, type checking, and pytest.
-   Create initial architecture and threat model.

**Exit criteria:** Application starts locally; health endpoint works;
tests and CI run.

### Phase 1 --- Backend, database, authentication

-   Implement FastAPI application and versioned API routes.
-   Configure PostgreSQL and migrations.
-   Implement users, RBAC, audit events, and core entities.
-   Add request validation and rate limiting.
-   Add integration-test fixtures.

**Exit criteria:** Authenticated admin can create and retrieve core
records.

### Phase 2 --- LLM provider and guardrail foundation

-   Create provider interface.
-   Integrate Ollama for local development.
-   Add optional vLLM OpenAI-compatible adapter.
-   Add structured outputs and Pydantic validation.
-   Add tool registry and permissions.
-   Add prompt-injection and untrusted-content handling.
-   Add model timeouts, token limits, and bounded tool calls.

**Exit criteria:** A model can return validated structured output
through the provider abstraction; invalid outputs are rejected safely.

### Phase 3 --- Product research

-   Implement research connector interfaces.
-   Integrate first accessible sources.
-   Normalize, deduplicate, score, and persist candidates.
-   Attach evidence and timestamps.
-   Add product research API and UI.

**Exit criteria:** User can run research and inspect evidence-backed
product candidates.

### Phase 4 --- Supplier discovery

-   Implement supplier connector interface.
-   Add approved API connector(s) and manual/CSV fallback.
-   Normalize supplier offers and quote details.
-   Implement supplier comparison and evidence confidence.
-   Add supplier review UI.

**Exit criteria:** User can compare supplier offers without fabricated
missing data.

### Phase 5 --- Product validation

-   Implement deterministic financial calculator.
-   Add configurable assumptions and currencies.
-   Add risk rules and explainable recommendations.
-   Add unit tests for financial edge cases.

**Exit criteria:** Pricing and margin results match deterministic test
fixtures.

### Phase 6 --- LangGraph workflows and approvals

-   Define typed shared state.
-   Build nodes and conditional graph routes.
-   Add checkpointing and resume.
-   Add bounded retries, timeouts, idempotency, and failure paths.
-   Add human approval interrupts.
-   Connect research → supplier → validation workflow.

**Exit criteria:** End-to-end research workflow is resumable and cannot
bypass required approvals.

### Phase 7 --- Store and marketing

-   Integrate WooCommerce in read-only mode first.
-   Add listing draft generation and preview.
-   Enable approved product writes.
-   Add marketing draft generation and content guardrails.
-   Add publishing adapters only after permission and approval tests.

**Exit criteria:** Approved listings can be created; marketing drafts
can be reviewed; publishing remains approval-gated.

### Phase 8 --- Langfuse and observability

-   Instrument model and agent calls with Langfuse.
-   Add trace IDs and OpenTelemetry instrumentation.
-   Configure Prometheus and Grafana.
-   Add operational dashboards and alert rules.
-   Redact secrets and sensitive fields.
-   Add observer event processing and notification.

**Exit criteria:** A failed workflow can be traced from API request
through graph, agent, tool, and external provider.

### Phase 9 --- Evaluation and testing agent

-   Create versioned evaluation datasets.
-   Implement deterministic evaluators.
-   Add LLM quality evaluations where useful.
-   Connect Langfuse scores and experiment tracking.
-   Add regression gates to CI.
-   Generate evaluation reports.

**Exit criteria:** A model/prompt change can be compared against a
baseline, and critical regressions block release.

### Phase 10 --- Cache, memory, and performance

-   Add Redis cache with explicit TTL and invalidation.
-   Add cache metrics and tests.
-   Add pgvector only for justified semantic retrieval use cases.
-   Add LangGraph durable checkpoints.
-   Add memory retention and deletion policies.
-   Benchmark concurrency and latency.
-   Add vLLM deployment profile if GPU capacity justifies it.

**Exit criteria:** Cache and memory behavior is observable, tested, and
never overrides authoritative business records.

### Phase 11 --- Analytics and deployment hardening

-   Integrate order and campaign analytics.
-   Add business reports.
-   Add backups, restore tests, security scans, and runbooks.
-   Configure production secrets and HTTPS.
-   Add deployment and rollback procedures.
-   Perform end-to-end, load, and security tests.

**Exit criteria:** Production deployment has monitoring, recovery,
access control, auditability, and documented operational procedures.

## 16. API design (initial)

Use versioned REST endpoints. Example route groups:

``` text
/api/v1/auth/*
/api/v1/products/*
/api/v1/research/runs/*
/api/v1/suppliers/*
/api/v1/validation/*
/api/v1/stores/*
/api/v1/listings/*
/api/v1/marketing/campaigns/*
/api/v1/orders/*
/api/v1/analytics/*
/api/v1/agents/runs/*
/api/v1/approvals/*
/api/v1/evaluations/*
/api/v1/observability/*
/health
/ready
/metrics
```

Document request/response schemas and error codes. Protect metrics and
operational endpoints from public access.

## 17. Non-functional requirements

-   Reliability: bounded retries, timeouts, idempotent writes,
    recoverable workflows.
-   Security: RBAC, least privilege, secrets protection, audit logs,
    approval gates.
-   Performance: asynchronous execution for long-running research and
    campaign tasks.
-   Scalability: stateless API where practical; background worker
    separation.
-   Maintainability: modular packages, typed contracts, adapter pattern,
    clear ownership.
-   Observability: trace correlation, structured logs, metrics,
    dashboards, alerts.
-   Reproducibility: versioned prompts, models, datasets, evaluators,
    and workflow configuration.
-   Privacy: data minimization, redaction, retention, deletion, and
    access controls.
-   Cost control: model budgets, token limits, provider quotas, cache
    TTLs, and usage reporting.

## 18. MVP acceptance criteria

The MVP is complete when:

1.  Admin can configure a target market and product category.
2.  Product research returns normalized candidates with source evidence.
3.  Supplier discovery returns sourced offers or clearly reports that no
    accessible result was found.
4.  Product validation uses deterministic calculations and exposes
    assumptions.
5.  Human approval is required before external write actions.
6.  Marketing Agent generates reviewable content grounded in product
    data.
7.  LangGraph workflow can pause, resume, and recover from configured
    failures.
8.  Langfuse traces show workflow and model activity with sensitive data
    redacted.
9.  OpenTelemetry, Prometheus, and Grafana expose operational health.
10. Evaluation suite runs and reports quality/regression results.
11. Redis cache uses TTL and invalidation tests.
12. PostgreSQL remains the source of truth.
13. Ollama works in local development; vLLM is optional and documented
    for suitable hardware.
14. Unit, integration, workflow, and security tests pass.
15. README explains local setup, configuration, integrations, and known
    limitations.

## 19. Risks and mitigations

  -----------------------------------------------------------------------
  Risk                                Mitigation
  ----------------------------------- -----------------------------------
  Supplier APIs unavailable or paid   Adapter pattern, manual/CSV
                                      fallback, verify access early

  Trend data incomplete               Multiple sources, evidence
                                      confidence, freshness metadata

  LLM hallucination                   Evidence references, deterministic
                                      validation, human review

  Prompt injection in web content     Treat retrieved content as
                                      untrusted data; tool allowlists

  Incorrect margin calculations       Deterministic tested calculation
                                      service

  Accidental ad spend or purchases    Approval gates, separate
                                      credentials, budget caps

  GPU unavailable for vLLM            Ollama or authorized hosted
                                      inference fallback

  Excessive infrastructure complexity Modular monolith; add components
                                      only when needed

  Sensitive data in traces            Redaction, minimization, retention
                                      controls

  Monitoring false positives          Tunable thresholds and human
                                      incident review
  -----------------------------------------------------------------------

## 20. Instructions for Claude Code

Claude Code must follow these rules when implementing the project:

1.  Read this PRD and `CLAUDE.md` before changing code.
2.  Inspect the existing repository before proposing or creating files.
3.  Do not rewrite a working project without explaining why.
4.  Implement only the current phase unless explicitly instructed
    otherwise.
5.  Before each phase, provide a concise implementation plan and list
    files to create or modify.
6.  Use modular architecture, type hints, Pydantic schemas, and clear
    interfaces.
7.  Keep business calculations deterministic and independently tested.
8.  Never invent API capabilities, supplier data, product metrics, or
    credentials.
9.  Never commit secrets or real customer data.
10. Add tests alongside each feature; do not defer all tests to the end.
11. Use mocks/fixtures for external APIs in automated tests.
12. Require human approval for sensitive external write operations.
13. Keep observability and evaluation instrumentation in the
    implementation, not as an afterthought.
14. Document environment variables in `.env.example` with placeholders
    only.
15. Do not install every proposed technology immediately. Follow the
    phase roadmap and justify each dependency.
16. At the end of each phase, report files changed, commands run, tests
    passed/failed, limitations, and next phase.
17. Ask before destructive operations, database resets, production
    writes, or changes that could incur costs.

## 21. First task for Claude Code

Start with **Phase 0 only**.

-   Inspect the repository and current environment.
-   Summarize the existing codebase and identify reusable components.
-   Compare the repository against this PRD.
-   Propose a Phase 0 file/folder plan.
-   Identify dependency and infrastructure risks, especially vLLM/GPU
    requirements.
-   Do not implement future phases.
-   Do not delete or overwrite existing files.
-   Wait for approval before destructive or broad changes.

------------------------------------------------------------------------

**End of PRD**
