# DropGenius AI --- Free APIs, Agent Tools & Integration Plan

**Companion document for:** `PRD.md`\
**Purpose:** Define free/open-source APIs and reusable tools that Claude
Code should implement for each agent.\
**Cost objective:** Minimize API subscription costs during development;
do not claim that the entire business can operate at zero cost.\
**Status:** Implementation specification draft

------------------------------------------------------------------------

## 1. Core integration principles

1.  Prefer official APIs and documented feeds.
2.  Prefer open-source/self-hosted tools when a hosted API is paid or
    restricted.
3.  Treat every free tier as quota-limited and subject to provider
    terms.
4.  Do not assume that a website has a public API just because it has a
    public website.
5.  Never bypass authentication, CAPTCHA, paywalls, anti-bot
    protections, or marketplace restrictions.
6.  Store source URL, retrieval time, provider, and evidence for every
    research result.
7.  Keep provider integrations behind adapters so a provider can be
    replaced without rewriting an agent.
8.  Add mock providers for local development and automated tests.
9.  Keep API keys on the backend. Never expose secrets to the browser or
    commit them to Git.
10. Separate read-only research tools from tools that publish, modify
    listings, spend money, or contact customers.

**Free means:** no separate API subscription within the provider's
currently available free access. It does not mean unlimited usage,
commercial-use permission, free hosting, free products, free shipping,
or free advertising.

Provider terms, quotas, approval requirements, and free tiers change.
Verify the official documentation and account eligibility before
implementation or commercial use.

------------------------------------------------------------------------

## 2. Recommended free-first integration matrix

  ------------------------------------------------------------------------------
  Agent /           Recommended API or Access model           Use
  Capability        tool                                      
  ----------------- ------------------ ---------------------- ------------------
  Product trends    Google Trends      Public feed; usage     Discover rising
                    Trending Now RSS   terms apply            search topics

  Product trend     Trends API         Advertised limited     Optional
  enrichment        (`trendsapi.ai`)   free tier; verify      normalized trend
                                       current quota and      signals
                                       terms                  

  Web research      Self-hosted        Open source;           Search the public
                    SearXNG            self-hosting required  web

  Video/product     YouTube Data API   Google Cloud quota;    Search videos,
  research          v3                 API enablement/OAuth   channels, comments
                                       as needed              where permitted

  Community         Reddit Data API    Access and commercial  Customer questions
  research                             terms may be           and pain points
                                       restricted; verify     
                                       approval               

  Alternative       Bluesky AT         Public APIs;           Public posts and
  social research   Protocol           account/app-password   approved
                                       or OAuth for writes    publishing

  Alternative       Mastodon API       Public instance API;   Public posts and
  social research                      instance rules and     approved
                                       limits                 publishing

  Supplier sourcing CJdropshipping API Account and API access Product sourcing,
                    / MCP              required; confirm      quotes,
                                       current eligibility    order-related
                                                              workflows

  Supplier sourcing Alibaba Open       Application, account   Product/supplier
                    Platform           and endpoint           information where
                                       permissions            approved

  Supplier research SearXNG + manual   Self-hosted search +   Discover public
  fallback          supplier entry /   user-provided data     supplier pages
                    CSV                                       without scraping
                                                              restrictions

  AI text           Ollama             Local open-source      Research
  generation                           runtime; hardware      synthesis, product
                                       required               copy, campaign
                                                              drafts

  AI inference at   vLLM               Open source; GPU       High-throughput
  scale                                infrastructure and     model serving
                                       model license required 

  Optional hosted   Gemini API         Limited free tier      Cloud fallback and
  LLM                                  subject to model,      evaluation
                                       region and quota       experiments

  Store management  WooCommerce REST   Included with          Products,
                    API                self-hosted            inventory and
                                       WooCommerce; store     orders
                                       hosting costs extra    

  Social publishing Bluesky API        Free protocol/API      Publish approved
                                       access subject to      posts
                                       limits                 

  Social publishing Mastodon API       Instance-based access  Publish approved
                                                              posts

  Video publishing  YouTube Data API   Quota, OAuth and       Upload approved
                                       channel permissions    videos and manage
                                                              channel resources

  Meta              Meta Graph /       App review, scopes,    Optional later
  publishing/ads    Marketing APIs     account eligibility;   integration
                                       ad spend is not free   

  Notifications     Telegram Bot API   Free API; bot and chat Internal alerts
                                       setup required         and approvals

  Email marketing   Self-hosted        Open source; SMTP      Campaign drafts
                    Listmonk + SMTP    delivery may have      and consent-based
                    provider           provider costs/limits  email

  Analytics         WooCommerce REST   Store API              Orders and product
                    API                                       performance

  Monitoring        Prometheus +       Open                   Infrastructure
                    Grafana            source/self-hosted     metrics and
                                                              dashboards

  AI observability  Langfuse           Open                   LLM traces,
                    self-hosted        source/self-hosted     prompts, scores
                                       option; infrastructure and evaluations
                                       required               

  Tracing           OpenTelemetry      Open standard/tooling  Instrument
                                                              application and
                                                              workflow traces

  Evaluation        pytest + DeepEval  Open source;           Automated quality
                    / Ragas            model-based evaluators tests
                                       may incur inference    
                                       cost                   

  Cache / queue     Redis              Open                   Cache, rate
                                       source/self-hosted     limiting,
                                                              coordination

  Semantic memory   pgvector           Open source extension  Retrieval of
                                                              approved research
                                                              knowledge
  ------------------------------------------------------------------------------

### Important limitations

-   **Google Trends:** Google has been developing an official Trends API
    with restricted/limited access. Do not assume general API access.
    The Trending Now RSS/feed can be used as a lightweight discovery
    source. `pytrends` is an unofficial library and should not be
    treated as a stable official API.
-   **Trends API:** A third-party service advertises a small free
    monthly allowance. It is optional, not a foundational dependency.
    Confirm current quota, retention, commercial rights, and reliability
    before using it.
-   **Reddit:** Do not assume unrestricted free commercial API access.
    Confirm current developer approval, rate limits, and terms. Keep the
    connector disabled until approved.
-   **Meta / Instagram:** API access is permission- and
    account-dependent. It is not a guaranteed unrestricted free social
    listening API. Advertising budget is always separate from API
    access.
-   **TikTok:** Do not assume the Research API or Creative Center is
    available for ordinary commercial product research. Research API
    eligibility is restricted; Creative Center is primarily a research
    interface.
-   **Alibaba / CJdropshipping / IndiaMART:** Access, endpoints and
    permissions vary. Never promise a free supplier API. Use approved
    access or manual quote import.
-   **YouTube:** The API has quotas and OAuth requirements. Uploading
    and analytics access require the relevant permissions and channel
    authorization.
-   **WooCommerce:** The REST API does not require a separate API
    subscription, but a live store requires hosting, domain, and
    possibly paid extensions.
-   **Email:** Open-source email campaign software does not make email
    delivery free. Use consent-based lists and a provider with a
    suitable free allowance or a properly configured mail server.
-   **Social publishing:** Bluesky and Mastodon are practical free-first
    publishing channels, but they do not replace Instagram/Facebook
    reach. Platform rules, instance rules, anti-spam policies, and rate
    limits still apply.

------------------------------------------------------------------------

## 3. Agent-by-agent tool catalogue

### 3.1 Product Research Agent

**Goal:** Discover candidate products and collect evidence of demand,
interest, competition, and customer pain points.

Implement these LangChain tools:

  ------------------------------------------------------------------------------------
  Tool name                      Backing source    Input             Output
  ------------------------------ ----------------- ----------------- -----------------
  `get_trending_topics`          Google Trends RSS region, category, trend titles,
                                                   limit             source URLs,
                                                                     observed time

  `get_keyword_interest`         Approved Trends   keyword, region,  trend time series
                                 provider /        date range        or unavailable
                                 optional Trends                     status
                                 API                                 

  `search_web`                   Self-hosted       query, region,    title, URL,
                                 SearXNG           limit             snippet, provider

  `search_youtube_videos`        YouTube Data API  query, region,    video metadata
                                                   published_after   and URLs

  `search_reddit_posts`          Reddit API when   query, subreddit, posts, scores,
                                 approved          time range        timestamps, URLs

  `search_bluesky_posts`         Bluesky public    query, limit      public posts and
                                 API                                 URLs

  `extract_product_candidates`   Internal parser   URLs or records   normalized
                                 over permitted                      product
                                 pages/data                          candidates

  `deduplicate_products`         Internal          candidate records unique candidates
                                 deterministic                       and match reasons
                                 service                             

  `score_product_opportunity`    Deterministic     demand,           explainable score
                                 scoring service   competition,      and warnings
                                                   cost, evidence    
  ------------------------------------------------------------------------------------

**Research rules** - A trend topic is not proof that a product sells. -
Do not invent monthly search volume, sales volume, conversion rates, or
marketplace rank. - Use multiple independent signals and label evidence
confidence. - Record data freshness and source provenance. - Keep a
manual CSV import path if an external API is unavailable. - Do not use
unofficial scraping where the provider prohibits it.

**Initial scoring dimensions** - Trend momentum. - Customer-problem
evidence. - Competition intensity. - Supplier availability. - Estimated
landed cost. - Evidence freshness and reliability.

The scoring formula must be deterministic and versioned. LLMs may
explain the score but must not silently change its numeric inputs.

### 3.2 Supplier Discovery Agent

**Goal:** Find real supplier candidates and compare offers without
fabricating missing details.

Tools:

  -----------------------------------------------------------------------------------------
  Tool name                         Backing source    Input              Output
  --------------------------------- ----------------- ------------------ ------------------
  `search_supplier_web`             SearXNG           product keywords,  supplier pages and
                                                      region             source links

  `search_cj_products`              CJdropshipping    keyword/category   product records
                                    API, if enabled                      and provider IDs

  `get_cj_product_detail`           CJdropshipping    provider product   product details
                                    API, if enabled   ID                 and available
                                                                         quote fields

  `search_alibaba_products`         Alibaba API, if   keyword/category   permitted
                                    approved                             product/supplier
                                                                         records

  `import_supplier_quote`           Admin form / CSV  supplier quote     normalized offer

  `compare_supplier_offers`         Internal          offers             ranked comparison
                                    deterministic                        and missing fields
                                    service                              

  `calculate_supplier_confidence`   Internal rules    identity,          confidence band
                                                      evidence, quote,   and reasons
                                                      policy             
  -----------------------------------------------------------------------------------------

Required supplier record fields: - Supplier/company name. - Provider and
provider ID, if any. - Product match and variant. - Unit price and
currency. - MOQ. - Shipping cost and destination. - Delivery estimate. -
Return/refund terms. - Rating/review evidence, if available. - Quote
timestamp and expiry, if known. - Source URL and verification status.

**Supplier verification policy** - Mark supplier `unverified`,
`partially_verified`, or `verified`. - An LLM cannot independently mark
a supplier verified. - Verification requires defined evidence, such as
approved provider identity data, direct contact confirmation, sample
order review, or admin verification. - Never place an order or pay a
supplier without explicit admin approval.

### 3.3 Product Validation Agent

Use internal deterministic tools; external APIs are optional.

  -----------------------------------------------------------------------
  Tool name                           Purpose
  ----------------------------------- -----------------------------------
  `calculate_landed_cost`             Product + shipping + duties/tax
                                      assumptions + packaging/fulfillment

  `calculate_contribution_margin`     Selling price less all modeled
                                      variable costs

  `calculate_break_even_price`        Minimum selling price for target
                                      contribution

  `calculate_break_even_roas`         Required ROAS using modeled
                                      contribution assumptions

  `compare_competitor_prices`         Compare sourced public price
                                      observations

  `validate_cost_inputs`              Reject missing, stale, or
                                      inconsistent financial inputs
  -----------------------------------------------------------------------

Rules: - Use Decimal for money. - Keep currency and rounding rules
explicit. - Show assumptions and missing costs. - Do not ask an LLM to
perform authoritative financial calculations. - Require review when tax,
import duty, return rate, or shipping costs are unknown.

### 3.4 Store Management Agent

**MVP connector:** WooCommerce REST API.

Tools: - `woocommerce_list_products` - `woocommerce_get_product` -
`woocommerce_create_product_draft` -
`woocommerce_update_product_draft` - `woocommerce_get_inventory` -
`woocommerce_list_orders` - `woocommerce_get_order`

Use separate read and write credentials where practical. Start in
read-only/dry-run mode. Product creation, publication, price changes,
and inventory updates require explicit approval and idempotency keys.

Do not use a mock API such as Fake Store API or DummyJSON as a real
supplier or live store. They are only for development fixtures.

### 3.5 Marketing Agent

**Goal:** Produce channel-ready marketing assets and publish only
approved content.

#### Content and planning tools

  --------------------------------------------------------------------------------
  Tool name                        Backing source          Usage
  -------------------------------- ----------------------- -----------------------
  `generate_product_copy`          Ollama / optional       Product title,
                                   Gemini                  benefits, description

  `generate_ad_variations`         Ollama / optional       Headlines, primary
                                   Gemini                  text, CTA variations

  `generate_video_script`          Ollama / optional       Short-form video
                                   Gemini                  scripts and shot list

  `generate_social_calendar`       Internal planner + LLM  Schedule drafts and
                                                           campaign themes

  `check_claims_against_product`   Evidence +              Detect unsupported
                                   deterministic rules     product claims

  `check_marketing_policy`         Configured rules and    Flag risky or
                                   human review            prohibited content

  `create_marketing_draft`         PostgreSQL              Save versioned draft

  `request_campaign_approval`      Approval service        Request human approval
  --------------------------------------------------------------------------------

#### Free-first publishing tools

  ------------------------------------------------------------------------------
  Tool name                      Platform                Capability / limitation
  ------------------------------ ----------------------- -----------------------
  `publish_bluesky_post`         Bluesky AT Protocol     Publish approved
                                                         text/media subject to
                                                         API limits

  `publish_mastodon_post`        Mastodon API            Publish approved posts
                                                         on configured instance

  `send_telegram_notification`   Telegram Bot API        Internal alerts and
                                                         approval links

  `upload_youtube_video`         YouTube Data API        Upload approved videos
                                                         with authorized channel
                                                         OAuth

  `publish_instagram_content`    Meta Graph API          Optional; only with
                                                         approved account, app,
                                                         scopes and media
                                                         requirements

  `create_meta_ad_campaign`      Meta Marketing API      Optional; requires
                                                         approved account/access
                                                         and explicit spend
                                                         approval
  ------------------------------------------------------------------------------

**Marketing safety** - Do not publish automatically by default. - Do not
spend advertising budget without explicit approval. - Do not claim a
product cures, treats, guarantees, or has certifications unless
supported by verified evidence and legally permitted. - Do not generate
fake reviews, fake testimonials, fake scarcity, fake discounts, or
deceptive before/after claims. - Do not send unsolicited bulk
messages. - Respect platform policies, consent, copyright, and opt-out
requirements. - Store content source, model/prompt version, reviewer,
approval timestamp, and publishing result.

**Image and video creation** - Use local ComfyUI with a compatible image
model as an optional self-hosted creative pipeline. - Use Ollama for
text prompts and scripts. - Image/video inference still consumes local
hardware resources; model licenses must be checked. - Do not assume a
free hosted image/video generation API exists. - Use product images only
when the store/supplier grants usage rights.

### 3.6 Sales Analytics Agent

Tools: - `woocommerce_get_orders` - `woocommerce_get_order_metrics` -
`woocommerce_get_product_sales` - `get_campaign_metrics` (only for
connected/authorized platform APIs) - `calculate_revenue` -
`calculate_refund_rate` - `calculate_average_order_value` -
`calculate_contribution_estimate` - `generate_daily_report`

Distinguish: - Actual store revenue. - Refund-adjusted revenue. -
Estimated contribution. - Advertising-attributed revenue. - Unattributed
revenue.

Do not label revenue divided by ad spend as profit. ROAS is not profit.
Include source timestamps and data completeness warnings.

### 3.7 Observer and Monitoring Agent

The Observer is an operational monitor, not a business decision-maker.

Inputs: - LangGraph run events. - Langfuse traces and scores. -
OpenTelemetry spans. - Prometheus metrics. - Worker/queue health. -
External provider health checks.

Tools: - `get_agent_run_status` - `get_recent_agent_failures` -
`get_provider_health` - `get_llm_latency_metrics` -
`get_token_usage_metrics` - `get_queue_backlog` -
`get_cache_hit_ratio` - `create_incident` - `send_telegram_alert` -
`summarize_trace_for_operator`

Alert on: - Agent failure spikes. - Provider 401/403/429/5xx errors. -
Timeouts and retry storms. - High p95 latency. - Queue backlog. -
PostgreSQL/Redis unavailability. - Token/cost budget thresholds. -
Evaluation regression.

Use deterministic thresholds for alerts. An LLM may summarize an
incident but must not be the sole detector. Monitor the Observer itself
using Prometheus/Grafana health checks.

### 3.8 Testing and Evaluation Agent

Use: - `pytest` for unit, integration and workflow tests. - `DeepEval`
for LLM application evaluation where appropriate. - `Ragas` for
retrieval/RAG evaluation where retrieval is used. - `Langfuse` datasets,
scores and experiments for trace-linked evaluation. - Mock provider
fixtures for external API tests.

Evaluation tools: - `run_unit_test_suite` -
`run_integration_test_suite` - `run_agent_eval_dataset` -
`evaluate_evidence_grounding` - `evaluate_schema_validity` -
`evaluate_tool_selection` - `evaluate_supplier_match` -
`evaluate_marketing_claims` - `compare_eval_to_baseline` -
`create_eval_report`

Keep test/evaluation execution separate from production business
actions. The evaluation agent must not publish content, change product
prices, place orders, or modify campaign budgets.

------------------------------------------------------------------------

## 4. LangChain tool implementation contract

Each external integration must be wrapped as a small, typed tool. Do not
let agents call arbitrary URLs or execute arbitrary Python.

Example interface:

``` python
from pydantic import BaseModel, Field
from typing import Literal

class WebSearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    region: str = "in"
    limit: int = Field(default=5, ge=1, le=10)

class EvidenceItem(BaseModel):
    title: str
    url: str
    snippet: str | None = None
    source: str
    retrieved_at: str

class ToolResult(BaseModel):
    status: Literal["success", "partial", "unavailable", "error"]
    items: list[EvidenceItem] = []
    warnings: list[str] = []
    provider_request_id: str | None = None
```

Implementation requirements: - Validate inputs and outputs with
Pydantic. - Set connection and read timeouts. - Retry only transient
failures with exponential backoff and jitter. - Respect `Retry-After` on
HTTP 429 responses. - Apply per-provider concurrency and rate limits. -
Normalize provider errors. - Record request IDs and trace IDs. - Cache
only data that is safe to cache and permitted by provider terms. - Add
TTLs and invalidation rules. - Never log API keys or authorization
headers. - Never silently return mock data in production. - Return
`unavailable` when a provider is not configured or access is denied.

## 5. LangGraph orchestration policy

Use a graph with explicit nodes and typed state. Example:

``` text
START
  |
load_business_config
  |
product_research
  |
normalize_and_deduplicate
  |
supplier_discovery
  |
product_validation
  |
quality_and_guardrail_check
  |
human_product_approval
  |
listing_draft
  |
marketing_draft
  |
human_campaign_approval
  |
publish_approved_content
  |
analytics
  |
END
```

Rules: - A disabled provider must be skipped or replaced by an approved
fallback. - A provider failure must not cause fabricated results. -
Limit retries and total workflow duration. - Save checkpoints before and
after approval interrupts. - Use idempotency keys for all external write
operations. - Use separate read-only and write-enabled tool
registries. - Require human approval before supplier purchase, listing
publication, campaign activation, spend changes, refunds, or payments. -
The Observer can alert but cannot approve actions.

## 6. Free-first provider configuration

Create `.env.example` with placeholders only:

``` dotenv
# App
APP_ENV=development
APP_BASE_URL=http://localhost:8000

# LLM
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b
VLLM_BASE_URL=
VLLM_MODEL=
GEMINI_API_KEY=

# Research
SEARXNG_BASE_URL=http://localhost:8080
TRENDSAPI_KEY=
YOUTUBE_API_KEY=
REDDIT_CLIENT_ID=
REDDIT_CLIENT_SECRET=
REDDIT_USER_AGENT=

# Supplier connectors (only when approved/available)
CJ_API_KEY=
ALIBABA_CLIENT_ID=
ALIBABA_CLIENT_SECRET=

# Store
WOOCOMMERCE_BASE_URL=
WOOCOMMERCE_CONSUMER_KEY=
WOOCOMMERCE_CONSUMER_SECRET=

# Social publishing
BLUESKY_HANDLE=
BLUESKY_APP_PASSWORD=
MASTODON_INSTANCE_URL=
MASTODON_ACCESS_TOKEN=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# Meta (optional, access approval required)
META_APP_ID=
META_APP_SECRET=
META_ACCESS_TOKEN=

# Data
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/dropgenius
REDIS_URL=redis://localhost:6379/0

# Observability
LANGFUSE_HOST=http://localhost:3000
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
```

Do not put real credentials in this file. Use a local `.env` excluded by
`.gitignore` and a secrets manager in deployment.

## 7. Recommended local development stack

Start with the smallest useful local environment:

### Required for MVP

-   Python + FastAPI.
-   PostgreSQL.
-   Redis.
-   Ollama.
-   LangGraph.
-   SearXNG.
-   WooCommerce test store or mocked store adapter.
-   Telegram Bot API for internal notifications.

### Add when agent workflows are working

-   Langfuse.
-   OpenTelemetry Collector.
-   Prometheus.
-   Grafana.
-   DeepEval / Ragas.
-   pgvector.

### Optional / hardware dependent

-   vLLM (requires suitable GPU and model compatibility).
-   ComfyUI (local image generation; hardware and model license
    dependent).
-   Meta Marketing API (approval and ad budget required).
-   CJdropshipping / Alibaba live connectors (account and API access
    required).

Do not deploy every component on a low-resource laptop simultaneously.
Use Docker Compose profiles so the developer can start only the services
needed for the current phase.

## 8. Suggested project modules

``` text
backend/app/
├── tools/
│   ├── base.py
│   ├── registry.py
│   ├── research/
│   │   ├── google_trends_rss.py
│   │   ├── trends_provider.py
│   │   ├── searxng.py
│   │   ├── youtube.py
│   │   ├── reddit.py
│   │   └── bluesky.py
│   ├── suppliers/
│   │   ├── cj_dropshipping.py
│   │   ├── alibaba.py
│   │   └── manual_import.py
│   ├── store/
│   │   └── woocommerce.py
│   ├── marketing/
│   │   ├── content_generation.py
│   │   ├── bluesky_publish.py
│   │   ├── mastodon_publish.py
│   │   ├── youtube_publish.py
│   │   ├── telegram_notify.py
│   │   └── meta_marketing.py
│   └── analytics/
│       └── woocommerce_analytics.py
├── agents/
├── orchestration/
├── guardrails/
├── evaluations/
├── observer/
├── llm/
├── cache/
├── memory/
└── integrations/
```

------------------------------------------------------------------------

## 9. Implementation plan for Claude Code

Implement in the following order. Do not attempt all integrations at
once.

### Phase A --- Tool infrastructure

1.  Inspect the repository and current PRD.
2.  Create a typed base tool contract and provider registry.
3.  Add configuration validation and `.env.example`.
4.  Add mock providers and tool contract tests.
5.  Add rate limiting, timeouts, retries, and error normalization.
6.  Add structured logging and trace correlation.

**Exit:** Tools can be registered, configured, mocked, tested, and
disabled safely.

### Phase B --- Product research tools

1.  Implement Google Trends RSS reader.
2.  Implement SearXNG adapter.
3.  Add YouTube Data API adapter.
4.  Add Bluesky public search adapter if suitable.
5.  Add Reddit only after access and terms are confirmed.
6.  Normalize, deduplicate, and persist evidence.
7.  Build product research agent around these tools.

**Exit:** Research run returns candidates with provenance and clear
provider limitations.

### Phase C --- Supplier tools

1.  Implement manual supplier entry and CSV import.
2.  Add SearXNG supplier discovery.
3.  Investigate CJ API access and implement only with valid
    credentials/docs.
4.  Investigate Alibaba API access and implement only with valid
    credentials/docs.
5.  Add supplier comparison and confidence scoring.

**Exit:** Every supplier offer has evidence, source, freshness, and
verification status.

### Phase D --- AI and marketing tools

1.  Add Ollama model provider.
2.  Add optional Gemini adapter.
3.  Implement content generation tools.
4.  Implement claims and policy checks.
5.  Save drafts and versions.
6.  Add Telegram notifications.
7.  Add Bluesky/Mastodon publishing in dry-run mode.
8.  Add YouTube upload only after OAuth and channel authorization.
9.  Keep Meta integration optional and approval-gated.

**Exit:** Marketing drafts are generated, validated, versioned, and
require approval before publishing.

### Phase E --- Store and analytics tools

1.  Implement WooCommerce read-only adapter.
2.  Add product draft creation.
3.  Add approval-gated write operations.
4.  Add order and sales metrics.
5.  Add idempotency and reconciliation.

**Exit:** Approved listing operations are auditable and duplicate-safe.

### Phase F --- Monitoring and evaluation

1.  Add Langfuse traces and scores.
2.  Add OpenTelemetry instrumentation.
3.  Add Prometheus metrics and Grafana dashboards.
4.  Add Observer alerts and Telegram notifications.
5.  Add pytest, DeepEval/Ragas where useful, and Langfuse datasets.
6.  Add regression thresholds to CI.

**Exit:** Agent quality and operational health can be inspected
independently.

### Phase G --- Cache, memory and production hardening

1.  Add Redis caching with TTL and invalidation.
2.  Add pgvector only for demonstrated semantic retrieval needs.
3.  Add durable LangGraph checkpointing.
4.  Add retention, deletion, and redaction policies.
5.  Add load, security, and failure-recovery tests.
6.  Add optional vLLM deployment profile when GPU capacity is available.

**Exit:** The system remains reliable under provider failures and has
measurable resource usage.

------------------------------------------------------------------------

## 10. Claude Code instructions

When implementing this document:

1.  Read `PRD.md`, `CLAUDE.md`, and this file before making changes.
2.  Inspect existing code and preserve working implementation.
3.  Implement only the current approved phase.
4.  Before coding, list files to create/change and dependencies to add.
5.  Verify provider documentation and access requirements; do not invent
    endpoint paths or request schemas.
6.  Never hardcode secrets or expose them to frontend code.
7.  Never bypass provider restrictions or scrape prohibited sources.
8.  Keep external integrations behind adapters and typed schemas.
9.  Include unit tests with mocked HTTP responses for every connector.
10. Add live integration tests only when credentials are configured;
    mark them as skipped otherwise.
11. Never silently fall back to fake supplier or product data in
    production.
12. Require explicit human approval for publishing, spending, supplier
    orders, refunds, and payments.
13. Keep dry-run mode enabled by default for write integrations.
14. Report actual free-tier limitations and any costs that may apply.
15. At the end of each phase, report changed files, dependencies, test
    results, provider setup steps, and remaining risks.

### First Claude Code task

Start with Phase A only: - Inspect the current repository. - Read
`PRD.md`. - Propose the tool registry, base contracts, configuration and
test structure. - Implement the tool infrastructure and mock tests only
after presenting the plan. - Do not integrate all live providers yet. -
Do not modify production stores or publish any content.

------------------------------------------------------------------------

## 11. Reference links

Use official documentation first:

-   Google Trends Trending Now: https://trends.google.com/trending
-   Google Trends API information:
    https://developers.google.com/search/apis/trends
-   YouTube Data API: https://developers.google.com/youtube/v3
-   Reddit API: https://www.reddit.com/dev/api/
-   Bluesky developer docs: https://docs.bsky.app/
-   Mastodon API: https://docs.joinmastodon.org/api/
-   Telegram Bot API: https://core.telegram.org/bots/api
-   SearXNG: https://docs.searxng.org/
-   Ollama: https://ollama.com/
-   vLLM: https://docs.vllm.ai/
-   Gemini API: https://ai.google.dev/gemini-api/docs
-   CJdropshipping developer docs:
    https://developers.cjdropshipping.com/
-   Alibaba Open Platform: https://openapi.alibaba.com/
-   WooCommerce REST API:
    https://woocommerce.github.io/woocommerce-rest-api-docs/
-   Meta Graph API: https://developers.facebook.com/docs/graph-api/
-   Meta Marketing API:
    https://developers.facebook.com/docs/marketing-apis/
-   LangGraph: https://docs.langchain.com/oss/python/langgraph/overview
-   Langfuse: https://langfuse.com/docs
-   OpenTelemetry: https://opentelemetry.io/docs/
-   Prometheus: https://prometheus.io/docs/
-   Grafana: https://grafana.com/docs/
-   DeepEval: https://docs.confident-ai.com/
-   Ragas: https://docs.ragas.io/
-   Redis: https://redis.io/docs/
-   pgvector: https://github.com/pgvector/pgvector

**End of document.**
