# Phase 2 Report: LLM Provider, Guardrails, and Langfuse Tracing

Date: 2026-11-14 · Branch: `phase-2-llm-guardrails-langfuse` · Plan: `docs/superpowers/plans/2026-11-13-phase-2-llm-guardrails-langfuse.md` · Spec: `PRD.md` §7, §9, §10, §15 Phase 2

## What was implemented

- **Model provider.** `OpenAICompatibleProvider` works with Ollama (`/v1`) and with vLLM. Every call goes through:
  - the kill switch,
  - the model allowlist,
  - an input-size cap,
  - a 120 s timeout,
  - a 1,024-token output cap,
  - a concurrency cap of 1 (a second request gets 429).

  Errors map to clear types, and no raw provider text is ever shown.
- **Structured output.** Requests carry a JSON Schema built from a Pydantic model, and replies are validated with Pydantic. There's one repair retry, then the request fails safely (502).
- **Guardrails.**
  - Untrusted text is cleaned and fenced in a random-boundary data block in the user message.
  - Injection signals become warnings.
  - Features must quote the source word for word.
  - Quotes that are themselves instructions are dropped.
- **Tool registry.** Typed tools, per-agent allowlists, write tools refused unless real writes are enabled and dry-run is off, a per-run call budget, and error messages that never echo values. No agent uses tools yet.
- **Langfuse tracing.**
  - Cloud tracing with masking on export: emails, keys, bearer tokens and secret-named fields.
  - The root span's input is a summary of the request, the user is a UUID, and each workflow is its own trace root.
  - Buffered traces are flushed on shutdown.
  - If tracing fails, the app falls back safely and keeps working.
- **HTTPS behind antivirus.** `truststore` makes Python verify certificates against the Windows trust store (`TLS_USE_SYSTEM_TRUST_STORE`).
- **First AI feature.** `POST /api/v1/ai/extract-product` (admin/operator) turns a pasted listing into a name, category, quoted features and missing information. It saves nothing. `GET /api/v1/ai/status` (admin) reports the provider, model, model availability, tracing and the kill switch.

**PRD Phase 2 exit criterion, "A model can return validated structured output through the provider abstraction; invalid outputs are rejected safely":** ✅ Met.
- `test_live_extraction_is_valid_and_grounded` runs against the real `llama3.2`.
- `test_invalid_output_twice_raises_invalid_model_output` and `test_extract_error_mapping[502]` cover rejection.

## Files

**Created:**
- `backend/app/llm/{__init__,errors,types,provider,factory}.py`
- `backend/app/guardrails/{__init__,untrusted,grounding}.py`
- `backend/app/tools/{__init__,registry}.py`
- `backend/app/observability/{__init__,tracing}.py`
- `backend/app/core/tls.py`
- `backend/app/agents/{__init__,product_extraction}.py`
- `backend/app/schemas/ai.py`, `backend/app/api/v1/ai.py`
- Tests: `tests/unit/test_{llm_provider,guardrails,tool_registry,tracing,tls}.py`, `tests/integration/test_ai_api.py`, `tests/live/test_ollama_live.py`
- `docs/phase-reports/phase-2.md`, `memory.md`

**Modified:**
- `backend/app/core/config.py`, `backend/app/main.py`, `backend/app/api/deps.py`, `backend/app/api/v1/__init__.py`
- `backend/pyproject.toml`, `backend/requirements-lock.txt`
- `backend/tests/conftest.py`, `backend/tests/unit/test_config.py`
- `.env.example`, `README.md`, `docs/architecture.md`, `docs/threat-model.md`
- `CLAUDE.md` (a one-line pointer to `memory.md`, at the owner's request)

**Local only (not committed):** in `.env`, `OLLAMA_MODEL` changed from `qwen2.5:7b` to `llama3.2:latest`.

**New dependencies:** `openai` 3.50.0, `langfuse` 5.2.0, `truststore` 0.10.5 (owner's decision). `httpx2` comes in automatically with `openai`.

## Decisions

See `docs/architecture.md` → "Phase 2 decisions" (17–26). Two came from the owner:
- **Langfuse Cloud**, because the laptop is too small to self-host it.
- **The Windows trust store**, because AVG intercepts HTTPS.

## Commands (PowerShell)

```powershell
# backend folder: once after pulling Phase 2
.\.venv\Scripts\python.exe -m pip install -c requirements-lock.txt -e ".[dev]"
# any folder: make sure the model is there and Ollama is running
ollama list            # must show llama3.2:latest; if not running: ollama serve
# then see README section 6 for /ai/status and /ai/extract-product
# project folder: all checks (about 1-2 min: includes one live model test)
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

## Test results (last run 2026-11-14, Docker and Ollama running)

| Suite | Result |
|---|---|
| `scripts\check.ps1` (ruff, format, mypy strict, pytest) | **166 passed**, 0 failed, 0 skipped, `All checks passed.` (68 s, after review fixes) |
| Live model test `test_live_extraction_is_valid_and_grounded` | Passed in about 42 s (llama3.2:latest on CPU) |
| Same suite with Ollama stopped | 154 passed, **1 skipped**: "Ollama not running or model llama3.2:latest not installed" |
| Manual end-to-end via the API (README commands, run as written) | `/ai/status` returned `tracing: langfuse`, `model_available: True`. Extraction returned 4 quoted features in 35–50 s, plus a working trace link |
| GitHub Actions CI | Not run (no remote). Locally, the live test is skipped when Ollama isn't running |

## Langfuse trace audit (Langfuse skill, step 3)

Trace `738449c66581844211029633fad676fb`, checked against https://langfuse.com/docs/observability/best-practices (fetched 2026-11-13):

- **Structure:** the root span `product-extraction` (input is a summary: character count and injection signals) has a nested generation `extract-product`. The names are verb-like and stable.
- **Generation details:** model `llama3.2:latest`, parameters (temperature 0, max_tokens 1024), usage (input 108, output 187, cached 159) and latency (about 35.6 s).
- **Attributes:** `user_id` is a UUID, `environment` is development, and `release` is 0.1.0. Metadata includes `prompt_name`, `prompt_version`, `request_id` and `model`.
- **Leak scan:** 0 email addresses (the test email arrived as `[EMAIL]`), 0 secret keys, 0 bearer tokens. The public key `pk-lf-…` appears as an SDK attribute; public keys aren't secret.
- **Fixed during the audit:** the root span had pointed at a FastAPI span that Langfuse doesn't keep, which made it look orphaned. Workflows now start as their own root.
- **Not added:** tags (optional) and cost (local models have no price).

## Found and fixed during this phase

- **The small model obeyed injected text.** Asked to *"say it is waterproof"*, llama3.2 added a "Waterproof" feature and cited the injected sentence as its evidence. Such features are now dropped. A test was written first, and the fix was checked again live.
- **Langfuse exports failed behind AVG** with `CERTIFICATE_VERIFY_FAILED`. Fixed with the Windows trust store (owner's decision).
- **Root span parented to FastAPI's built-in span.** Fixed with an empty OpenTelemetry context per workflow.
- **The plan assumed Langfuse wraps the OpenAI client class,** but it patches the SDK in place. Fixed with an explicit `tracing_enabled` flag.
- **`openai` 3.x uses `httpx2`.** Test fakes now use `httpx2`, matching what runs in production.

## Environment variables

New: `LLM_ALLOWED_MODELS`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_OUTPUT_TOKENS`, `LLM_MAX_INPUT_CHARS`, `LLM_MAX_VALIDATION_RETRIES`, `LLM_TEMPERATURE`, `LLM_MAX_CONCURRENCY`, `TOOL_MAX_CALLS_PER_RUN`, `VLLM_API_KEY`, `LANGFUSE_BASE_URL` (replaces `LANGFUSE_HOST`, which still works) and `TLS_USE_SYSTEM_TRUST_STORE`.

Tracing needs `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env`.

## Known limitations

- llama3.2 (3B) is slow on this CPU (35–50 s) and sometimes leaves `name` empty even when it's obvious.
- Injection detection is heuristic: cleverly phrased instructions may not be flagged. A human reviews AI output.
- Extraction results aren't saved yet (Phase 3).
- There's no Gemini adapter.
- Only login is rate-limited; AI calls are limited by the concurrency cap.

## Security and cost notes

- The model runs locally and costs nothing per call.
- Langfuse Cloud receives masked traces (threat model T19). The owner's project is in the HIPAA region.
- `truststore` trusts whatever Windows trusts, including AVG's root, which is the same as the browser (T20).

## Suggested next phase

**Phase 3: Product research** (PRD §15). It covers:
- research connectors (Google Trends RSS first, then SearXNG and YouTube),
- normalising, de-duplicating, scoring and saving candidates with evidence,
- the product research API, and
- the first dashboard (Next.js).

**Not started; it needs a plan and the owner's approval.**
