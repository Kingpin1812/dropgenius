# CLAUDE.md — Agentic AI Dropshipping Platform

> Master engineering instructions for Claude Code.  
> Read this file together with `PRD.md` and `FREE_APIS_AND_AGENT_TOOLS.md` before making implementation changes.
>
> **First, read `memory.md`** (repo root). It is the project's memory: phases done, pending tasks, process, and solved environment issues. Update it whenever a task or phase finishes.

---

## 1. Project Mission

Build an agentic AI dropshipping platform that helps a store operator:

1. Discover potentially trending products.
2. Research and validate product demand.
3. Discover and compare suppliers.
4. Manage product listings and store operations.
5. Plan and manage marketing campaigns.
6. Analyze sales and business performance.
7. Evaluate agent quality and workflow correctness.
8. Observe application health, agent activity, errors, and costs.

The platform must be modular, auditable, secure, testable, and suitable for incremental development. Use AI for research, reasoning, summarization, and workflow assistance—not as the source of truth for prices, inventory, financial calculations, or other deterministic business data.

## 2. Mandatory Reading Order

Before coding:

1. Read `CLAUDE.md`.
2. Read `PRD.md` completely.
3. Read `FREE_APIS_AND_AGENT_TOOLS.md` completely.
4. Inspect the repository structure, existing implementation, dependency files, tests, and Git status.
5. Summarize the existing project and identify what can be reused.
6. Produce a phase-specific implementation plan and list risks or missing decisions.

Do not assume the repository is empty. Do not replace working code simply because a different structure is preferred.

If either referenced Markdown file is missing, report that clearly and ask for it or proceed only with the requirements that are available. Do not invent requirements and claim they came from those documents.

## 3. Core Engineering Rules

### 3.1 Work incrementally

- Follow the phases in `PRD.md` and the integration stages in `FREE_APIS_AND_AGENT_TOOLS.md`.
- Implement only the currently approved phase.
- Do not silently start later phases.
- Keep each change small enough to review and test.
- Before a phase begins, state its goal, scope, files likely to change, dependencies, and acceptance criteria.
- After implementation, run the relevant tests and report the results.
- Ask for approval before moving to the next major phase.

### 3.2 Preserve the repository

- Inspect files before editing them.
- Never delete, rename, or overwrite existing user work without explaining why and obtaining approval.
- Avoid broad refactors unrelated to the current phase.
- Do not regenerate lockfiles or upgrade unrelated dependencies without a clear need.
- Use the existing framework and conventions when they are reasonable.
- Keep changes focused and explain any unavoidable breaking change.

### 3.3 Explain for a beginner

The project owner is learning by building. For each phase:

- Explain the purpose of each major component in plain language.
- Give exact terminal commands for Windows PowerShell where relevant.
- Explain where commands should be run.
- Explain required environment variables and how to obtain them.
- Provide example requests and expected responses.
- Explain how to start, stop, and test the feature.
- Do not assume advanced knowledge of agents, APIs, Docker, databases, or deployment.

Do not overwhelm the owner with infrastructure that is not needed for the current phase.

## 4. Target Architecture

Use the following as the intended direction, adapting only when the existing repository or a documented technical constraint requires it.

| Layer | Preferred technology | Responsibility |
|---|---|---|
| Frontend | Next.js / React | Dashboard and operator workflows |
| Backend API | Python + FastAPI | Authentication, APIs, orchestration entry points |
| Agent orchestration | LangGraph | Stateful, multi-step workflows and human approval |
| Agent tools | LangChain tools or typed Python services | Controlled access to external systems |
| Local model runtime | Ollama | Beginner-friendly local development |
| Optional model serving | vLLM | GPU-backed inference when justified |
| Primary database | PostgreSQL | Durable business and application data |
| Cache / coordination | Redis | Cache, rate limits, locks, and job coordination |
| Semantic retrieval | pgvector | Embeddings and semantic search when needed |
| Tracing and LLM evaluation | Langfuse | LLM traces, prompt/version tracking, evaluations |
| General telemetry | OpenTelemetry | Application traces, metrics, and logs |
| Metrics and dashboards | Prometheus + Grafana | Infrastructure and service monitoring |
| Background jobs | Add only when needed | Long-running and scheduled work |
| Tests | pytest and focused integration tests | Correctness and regression protection |
| Agent evaluations | DeepEval / Ragas where applicable | Quality and retrieval evaluation |

### Architecture principles

- PostgreSQL is the authoritative source for business records.
- Redis is disposable infrastructure; never use it as the only storage for orders, products, approvals, or audit history.
- LangGraph manages workflow state and transitions; it does not replace the database.
- Langfuse and OpenTelemetry solve related but different observability needs and may be used together.
- vLLM is an optional inference server, not an LLM model. Do not introduce it unless the available hardware and deployment needs justify it.
- Use Ollama for the local-first MVP unless there is a clear reason not to.
- Use deterministic code for arithmetic, prices, profit margins, stock checks, order totals, and analytics.
- Keep provider-specific API code behind adapters so providers can be replaced.
- Prefer a modular monolith for the first version. Do not introduce microservices without a demonstrated need.

## 5. Agent Responsibilities

Implement agents as focused capabilities with explicit inputs, outputs, tools, and permissions. Avoid one giant agent that can do everything.

### 5.1 Product Research Agent

Responsibilities:
- Collect product signals from approved sources.
- Identify emerging product ideas.
- Summarize demand indicators and source evidence.
- Return structured product candidates with source links and timestamps.

Must not:
- Claim a product is trending without evidence.
- Treat search snippets or social posts as verified facts.
- Invent sales volume, demand, or market-size numbers.

### 5.2 Supplier Discovery Agent

Responsibilities:
- Search approved supplier directories and sources.
- Extract supplier details and available product information.
- Compare quotes, shipping, minimum order quantities, and delivery estimates when evidence is available.
- Mark missing fields as unknown.

Must not:
- Invent supplier contacts, prices, stock, or delivery promises.
- Place orders or make payments without explicit human approval.

### 5.3 Product Validation Agent

Responsibilities:
- Combine research and supplier evidence.
- Calculate margins using deterministic code and verified inputs.
- Identify risks, missing evidence, and reasons to reject a candidate.
- Produce an explainable recommendation.

### 5.4 Store Management Agent

Responsibilities:
- Assist with product listings, descriptions, categories, and inventory workflows.
- Use store-provider adapters.
- Support preview and dry-run modes.

Must not publish listings, change live prices, or alter inventory without the required approval policy.

### 5.5 Marketing Agent

Responsibilities:
- Draft product descriptions, campaign concepts, email copy, and social content.
- Suggest audiences and channel-specific variations.
- Track campaign metadata and performance where authorized integrations exist.

Must not publish content, launch paid ads, or spend advertising budget without explicit approval.

### 5.6 Sales Analytics Agent

Responsibilities:
- Read authorized business data.
- Calculate sales, conversion, revenue, costs, and profit through deterministic services.
- Explain trends with references to the underlying data.
- Distinguish observed facts from hypotheses.

Must not fabricate missing data or present estimates as actual results.

### 5.7 Testing and Evaluation Agent

Responsibilities:
- Run approved test suites and evaluation datasets.
- Evaluate tool selection, structured outputs, grounding, policy compliance, and workflow outcomes.
- Compare results against explicit thresholds.
- Report failures with reproducible examples.

This agent evaluates quality. It is not the production monitoring system.

### 5.8 Observer and Monitoring Agent

Responsibilities:
- Summarize application health, workflow failures, latency, tool errors, and cost signals from telemetry.
- Detect unusual patterns and create alerts or incident summaries.
- Link observations to trace IDs and relevant logs where possible.

Must not:
- Modify production infrastructure or business data autonomously.
- Claim to monitor itself as the sole source of truth.
- Replace infrastructure-level alerts, health checks, or dashboards.

Use external monitoring for the Observer itself.

## 6. LangGraph Workflow Rules

- Represent each workflow with explicit state schemas.
- Use typed state and structured outputs wherever possible.
- Keep nodes small and single-purpose.
- Separate planning/reasoning from tool execution.
- Add timeouts, retry limits, and error branches.
- Persist checkpoints for workflows that need to resume.
- Use idempotency keys for operations that may be retried.
- Record workflow IDs, run IDs, and trace IDs.
- Make human approval a real workflow state, not a sentence in an agent prompt.
- Do not allow an LLM to bypass approval nodes.
- Add maximum step counts and loop protection.
- Validate all model-generated structured data before it reaches business logic.

## 7. Human Approval and Safe Actions

The following actions require an explicit approval step before execution:

- Creating or submitting supplier orders.
- Making payments, refunds, or transfers.
- Publishing or materially editing live product listings.
- Changing live product prices or inventory.
- Publishing marketing or social media content.
- Launching, pausing, or changing paid advertising campaigns.
- Increasing advertising budgets or spending limits.
- Sending customer-facing messages at scale.
- Deleting important business records or changing access permissions.

Approval requirements:

1. Show the proposed action and its material details.
2. Show the source data used to prepare it.
3. Show expected costs or business impact when known.
4. Record who approved, what was approved, and when.
5. Bind approval to the exact action payload or payload version.
6. Revalidate important data before execution.
7. Record the final outcome, including failures.

A previous approval must not authorize a materially changed action.

## 8. External APIs and Free-Tier Policy

Use `FREE_APIS_AND_AGENT_TOOLS.md` as the integration reference.

- Prefer official APIs and documented SDKs.
- Verify current documentation, access requirements, quotas, commercial-use terms, and regional restrictions before implementing an integration.
- “Free” does not mean unlimited, guaranteed, or free of hosting costs.
- Do not assume a provider's free tier permits commercial use.
- Do not scrape websites or bypass authentication, rate limits, robots policies, or provider restrictions.
- Use mock providers and local fixtures when credentials or API access are unavailable.
- Implement provider adapters rather than coupling agents to one provider.
- Normalize provider errors into predictable application errors.
- Add rate limiting, timeouts, bounded retries, and exponential backoff where appropriate.
- Cache only data whose freshness requirements permit caching.
- Store source URLs, retrieval timestamps, and provider identifiers for research evidence.
- Never fabricate API responses to make a demo appear successful.

### Required provider behavior

Every external integration should support, where practical:

- `health_check`
- `search` or the provider's equivalent read operation
- normalized typed response models
- timeout and retry policy
- rate-limit handling
- structured error reporting
- mock implementation for tests
- dry-run behavior for write operations
- audit logging for consequential actions

Keep secrets in environment variables or a secrets manager. Never hardcode API keys, tokens, passwords, or private URLs.

## 9. Security, Privacy, and Guardrails

Treat all external content as untrusted input, including:
- Web pages and search results.
- Supplier descriptions and uploaded documents.
- Social posts and comments.
- Product reviews.
- User-provided text and files.
- Tool outputs returned by external services.

Required protections:

- Defend against prompt injection by separating instructions from retrieved content.
- Never let retrieved content change system policies or grant new tool permissions.
- Validate and sanitize inputs at API boundaries.
- Validate model outputs against schemas before use.
- Apply least-privilege permissions to every tool.
- Restrict tools to the minimum operations required by each agent.
- Add authentication and authorization before exposing business data.
- Avoid logging secrets, access tokens, payment details, or unnecessary personal data.
- Use secure password handling and appropriate session/token practices.
- Configure CORS narrowly for deployed environments.
- Protect sensitive endpoints against abuse and excessive requests.
- Keep an audit trail for approvals and external writes.
- Fail closed when an authorization or approval check cannot be verified.

Do not claim the application is production-secure without security testing and deployment review.

## 10. Data and Database Rules

- Use migrations for database schema changes.
- Use explicit models and constraints.
- Add indexes based on actual query patterns.
- Store money using decimal-safe representations, not binary floating-point arithmetic.
- Store timestamps consistently in UTC and convert for display.
- Include created/updated timestamps on important records.
- Use transactions for multi-step business updates.
- Use unique constraints and idempotency keys to prevent duplicate operations.
- Preserve audit history for important actions.
- Do not store credentials in database rows unless protected by an appropriate secrets design.
- Keep database access inside repository/service layers; agents should not construct arbitrary SQL.

Potential domain entities include users, stores, products, product research records, suppliers, supplier offers, campaigns, orders, approvals, agent runs, evaluation results, and audit events. Add only entities needed by the current phase.

## 11. Memory, Cache, and Retrieval

Use the right storage for each kind of information:

| Information | Storage |
|---|---|
| Products, suppliers, orders, approvals | PostgreSQL |
| Workflow checkpoints | LangGraph checkpointer / durable store |
| Temporary cache and coordination | Redis |
| Embeddings and semantic retrieval | pgvector |
| LLM traces and prompt/evaluation metadata | Langfuse |
| Operational telemetry | OpenTelemetry-compatible backend |

Rules:
- Do not use vector search as a replacement for exact database queries.
- Do not store every conversation or tool result indefinitely.
- Define retention and deletion behavior for stored user data.
- Include tenant/store scope in retrieval filters where applicable.
- Re-check authoritative database values before consequential actions.
- Make cache invalidation explicit for product, supplier, and inventory data.

## 12. Testing and Evaluation Standards

Every phase must include tests appropriate to its scope.

### Minimum test layers

1. Unit tests for deterministic business logic.
2. Schema tests for API and agent inputs/outputs.
3. Integration tests for database and provider adapters.
4. Workflow tests for LangGraph state transitions.
5. Approval tests proving protected actions cannot run without approval.
6. Regression tests for previously fixed bugs.
7. Evaluation datasets for LLM-dependent behavior.

### Agent evaluation dimensions

Evaluate where applicable:
- Task completion.
- Tool selection and tool-call correctness.
- Structured output validity.
- Evidence quality and source attribution.
- Groundedness and unsupported claims.
- Prompt-injection resistance.
- Policy and approval compliance.
- Latency and token/cost usage.
- Recovery from tool failures.

Do not rely on a single LLM judge. Combine deterministic assertions, curated examples, and model-based evaluation. Record evaluation dataset versions and thresholds.

### Test rules

- Tests must not make real purchases, publish real content, or spend money.
- Use mocks, fixtures, sandbox accounts, and dry-run mode.
- Never require a real API key for ordinary unit tests.
- Document any integration test that needs external credentials.
- Report skipped tests and the reason; do not describe them as passed.

## 13. Observability and Operations

Instrument important operations with:
- Request ID.
- User/store scope where appropriate.
- Workflow ID and agent/node name.
- Trace ID and span context.
- Provider/tool name.
- Duration and status.
- Retry count.
- Error category.
- Token usage and estimated cost when available.

Do not put secrets or unnecessary personal data in logs.

Use:
- Langfuse for LLM and agent traces/evaluation workflows.
- OpenTelemetry for general application instrumentation.
- Prometheus/Grafana when metrics dashboards and alerting are introduced.
- Structured logs for debugging and audit support.

Define useful health checks and alerts. Monitoring must remain useful if an LLM provider or the Observer Agent is unavailable.

## 14. API and Code Quality Standards

- Use clear REST resource names and consistent response shapes.
- Validate requests with Pydantic models.
- Return appropriate HTTP status codes.
- Keep route handlers thin; business logic belongs in services.
- Use dependency injection for database sessions and provider clients.
- Use async I/O where it provides a real benefit; do not mix sync and async carelessly.
- Add type hints to public functions.
- Use descriptive names and small functions.
- Handle errors explicitly; do not swallow exceptions.
- Avoid circular imports and unnecessary global mutable state.
- Add docstrings for non-obvious public interfaces.
- Keep configuration centralized and validated at startup.
- Pin or constrain dependencies deliberately and update lockfiles consistently.

## 15. Frontend Standards

- Build operator workflows that clearly show status, evidence, and next actions.
- Distinguish draft, pending approval, approved, running, completed, and failed states.
- Show sources and timestamps for research results.
- Show a preview before any publish or write operation.
- Provide confirmation for consequential actions.
- Handle loading, empty, error, and retry states.
- Do not expose API secrets in browser code.
- Keep API calls in a consistent client/service layer.
- Make errors understandable to non-technical users.
- Do not represent mocked data as live provider data; label demo/mock content clearly.

## 16. Configuration and Environment

- Provide `.env.example` with placeholder values only.
- Validate required configuration on startup.
- Keep local development defaults safe.
- Never commit `.env`, credentials, tokens, private certificates, or production dumps.
- Document optional services separately from mandatory services.
- Provide a mock/local mode so development can proceed without paid APIs.
- Do not silently fall back from a live provider to fake data. Make the mode visible in logs and UI.

Suggested configuration groups:
- Application environment and API settings.
- Database connection.
- Redis connection.
- LLM provider and model.
- Langfuse settings.
- External provider credentials.
- Logging and telemetry.
- Feature flags and dry-run settings.

## 17. Deployment and Infrastructure

Do not deploy or introduce production infrastructure during early phases unless explicitly requested.

When deployment is approved:
- Containerize services with reproducible Docker builds.
- Use environment-specific configuration.
- Add health checks and graceful shutdown.
- Use a reverse proxy such as Nginx only when needed for routing/TLS.
- Use managed database/cache services or secure self-hosting with backups.
- Configure TLS, firewall rules, least-privilege service accounts, and secret management.
- Add database backups and test restoration.
- Add resource limits and capacity checks.
- Document rollback and recovery procedures.
- Never expose Ollama, PostgreSQL, Redis, or internal admin endpoints publicly without appropriate security controls.

## 18. Suggested Repository Organization

Adapt this structure to the existing repository; do not force a restructure if a good structure already exists.

```text
project/
├── CLAUDE.md
├── PRD.md
├── FREE_APIS_AND_AGENT_TOOLS.md
├── README.md
├── .env.example
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/
│   │   ├── schemas/
│   │   ├── models/
│   │   ├── repositories/
│   │   ├── services/
│   │   ├── agents/
│   │   ├── graphs/
│   │   ├── tools/
│   │   ├── providers/
│   │   ├── guardrails/
│   │   └── observability/
│   ├── migrations/
│   ├── tests/
│   └── pyproject.toml
├── frontend/
│   ├── app/
│   ├── components/
│   ├── features/
│   ├── lib/
│   └── package.json
├── evals/
│   ├── datasets/
│   ├── scenarios/
│   └── reports/
├── infra/
│   ├── docker/
│   └── monitoring/
└── docs/
```

## 19. Phase Execution Protocol

Use the exact phase names and acceptance criteria in `PRD.md` as the source of truth. The following protocol applies to every phase.

### Before implementation

1. State the phase objective.
2. List in-scope and out-of-scope features.
3. Inspect relevant existing files.
4. Identify dependencies and external credentials.
5. Explain the planned file changes.
6. Define test cases and acceptance criteria.
7. Identify security, data, and cost risks.
8. Wait for approval if the phase requires it.

### During implementation

1. Implement the smallest complete vertical slice.
2. Keep interfaces typed and documented.
3. Use mocks for unavailable external providers.
4. Add tests alongside implementation.
5. Run formatting, linting, type checks, and tests available in the repository.
6. Fix regressions caused by the change.
7. Update documentation and `.env.example` when configuration changes.

### After implementation

Provide a phase report with:

- What was implemented.
- Files created, edited, or deleted (deletions require prior approval).
- Architecture decisions and reasons.
- Exact PowerShell commands to install, run, and test.
- Tests executed and pass/fail/skip results.
- Screenshots or sample API requests/responses when useful.
- Environment variables or external accounts required.
- Known limitations and unresolved issues.
- Security and cost considerations.
- Suggested next phase—do not start it automatically.

## 20. Initial Task: Phase 0 Repository Assessment

When first invoked in this repository, do not immediately generate the entire application.

Perform only this assessment:

1. Inspect the repository tree and Git status.
2. Read the existing README, dependency manifests, configuration, source code, and tests.
3. Confirm whether `PRD.md` and `FREE_APIS_AND_AGENT_TOOLS.md` exist and read them.
4. Summarize the current implementation and reusable components.
5. Compare the repository with the target architecture.
6. Identify missing components, risks, dependencies, and decisions.
7. Propose a prioritized phase plan with estimated complexity (Small / Medium / Large).
8. Recommend the smallest useful MVP.
9. Do not modify or delete project files during this assessment.
10. Present findings and wait for the project owner's approval before implementation.

## 21. Definition of Done

A phase is complete only when:

- Its agreed acceptance criteria are met.
- The implementation is integrated with the existing project.
- Relevant tests pass, or skipped tests are clearly explained.
- No known critical security or approval bypass remains in the changed scope.
- Configuration and setup instructions are documented.
- Mock/live behavior is clearly identified.
- Errors and edge cases are handled.
- The phase report is delivered.
- The project owner understands how to run and verify the result.

---

## Final Instruction to Claude Code

Act as a senior software engineer and a patient technical mentor. Prioritize correctness, safety, maintainability, and learning over generating large amounts of code quickly. Inspect before changing, plan before implementing, test before declaring success, and obtain approval before consequential actions or moving to the next major phase.
