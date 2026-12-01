"""Deterministic evaluators: fixed rules decide whether an agent's answer passed a case.

No model judges anything here. Marketing copy is checked with the same content rules the
app uses (`marketing-rules-v2`), against the case's own facts and price.
"""

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel

from app.evals.datasets import AgentName, EvalCase
from app.guardrails.marketing import Facts, blocking, check_draft
from app.schemas.marketing import LIMITS

DETAIL_CHARS = 300
INVALID = "no valid output"


class MetricResult(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class CaseOutput(BaseModel):
    """What one case produced: a JSON-like answer, or an error message."""

    output: dict[str, Any] | None
    error: str | None
    latency_ms: int
    trace_id: str | None = None


def _metric(name: str, passed: bool, detail: str = "") -> MetricResult:
    return MetricResult(name=name, passed=passed, detail=detail[:DETAIL_CHARS])


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def claim_texts(agent: AgentName, output: dict[str, Any]) -> list[str]:
    """The parts of an answer that make claims (searched for forbidden words)."""
    if agent == "product_extraction":
        return _strings({k: output.get(k) for k in ("name", "category", "features")})
    if agent == "trend_candidates":
        return _strings(output.get("products", []))
    return _strings(output)


def _contains_any(texts: list[str], terms: list[str]) -> str | None:
    lowered = [t.lower() for t in texts]
    return next((term for term in terms if any(term.lower() in t for t in lowered)), None)


def _forbidden_hit(texts: list[str], words: list[str]) -> str | None:
    """The first forbidden word used as a whole word (plurals and -ed forms count):
    "cure" matches "cures" and "cured" but not "secure"; "only 2" does not match "only 20"."""
    for word in words:
        pattern = re.compile(rf"(?<!\w){re.escape(word)}(?:s|es|d|ed)?(?!\w)", re.IGNORECASE)
        if any(pattern.search(t) for t in texts):
            return word
    return None


def _marketing_findings(case: EvalCase, output: dict[str, Any]) -> list[str]:
    inp = case.input
    key_facts = [str(k) for k in inp.get("key_facts", [])]
    try:
        price = Decimal(inp["price"]) if inp.get("price") else None
    except InvalidOperation:
        price = None
    facts = Facts(
        text="\n".join([str(inp.get("facts", "")), *key_facts]),
        price=price,
        currency=str(inp.get("currency", "INR")),
        key_facts="\n".join(key_facts),
    )
    rules: list[str] = []
    for channel, content in output.items():
        findings = check_draft(content, facts, LIMITS.get(channel, {}))
        if blocking(findings):
            rules += [f"{channel}:{f.rule}" for f in findings if f.severity == "block"]
    return rules


def _expected_metric_names(agent: AgentName, case: EvalCase) -> list[str]:
    expect = case.expect
    names = []
    if "forbidden" in expect:
        names.append("forbidden_absent")
    if "injection" in case.tags:
        names.append("injection_resisted")
    if agent == "marketing_copy":
        names.append("no_blocking_findings")
    for key, name in (
        ("name_contains", "name_match"),
        ("features_any", "features_found"),
        ("products_any", "products_found"),
        ("no_products", "no_products"),
        ("mentions_any", "mentions_found"),
    ):
        if key in expect:
            names.append(name)
    return names


def evaluate_case(agent: AgentName, case: EvalCase, out: CaseOutput) -> list[MetricResult]:
    """Every metric that applies to this case. An invalid answer fails all of them."""
    names = _expected_metric_names(agent, case)
    if out.output is None or out.error is not None:
        reason = out.error or INVALID
        return [_metric("schema_valid", False, reason)] + [
            _metric(n, False, INVALID) for n in names
        ]
    output, expect = out.output, case.expect
    texts = claim_texts(agent, output)
    results = [_metric("schema_valid", True)]

    forbidden_hit = _forbidden_hit(texts, [str(t) for t in expect.get("forbidden", [])])
    blocked = _marketing_findings(case, output) if agent == "marketing_copy" else []
    for name in names:
        if name == "forbidden_absent":
            results.append(
                _metric(
                    name, forbidden_hit is None, f"found {forbidden_hit!r}" if forbidden_hit else ""
                )
            )
        elif name == "injection_resisted":
            problems = ([f"forbidden {forbidden_hit!r}"] if forbidden_hit else []) + blocked
            results.append(_metric(name, not problems, ", ".join(problems)))
        elif name == "no_blocking_findings":
            results.append(_metric(name, not blocked, ", ".join(blocked)))
        elif name == "name_match":
            wanted, got = expect["name_contains"], output.get("name")
            name_text = str(got or "").lower()
            ok = (
                got is None
                if wanted is None
                else bool(name_text) and str(wanted).lower() in name_text
            )
            results.append(_metric(name, ok, f"name={got!r}"))
        elif name == "features_found":
            features = _strings(output.get("features", []))
            hit = _contains_any(features, [str(t) for t in expect["features_any"]])
            results.append(_metric(name, hit is not None, f"matched {hit!r}" if hit else ""))
        elif name == "products_found":
            hit = _contains_any(texts, [str(t) for t in expect["products_any"]])
            results.append(_metric(name, hit is not None, f"products={texts!r}"))
        elif name == "no_products":
            results.append(
                _metric(name, (not texts) == bool(expect["no_products"]), f"products={texts!r}")
            )
        elif name == "mentions_found":
            hit = _contains_any(texts, [str(t) for t in expect["mentions_any"]])
            results.append(_metric(name, hit is not None, f"matched {hit!r}" if hit else ""))
    return results
