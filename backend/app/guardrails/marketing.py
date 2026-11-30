"""marketing-rules-v1: deterministic checks for marketing drafts (FREE_APIS §3.5 "Marketing
safety"). They run on every draft, whether the AI or a person wrote it.

- block: health or medical claims, guarantees and absolutes, fake urgency or scarcity, fake
  social proof (including quoted testimonials), fake discounts, and any price that is not the
  product's price. A claim is allowed only when the product facts state the same words.
- warn: numbers with units (or IP ratings) not found in the facts, text too long for the
  channel, and instruction-like text echoed into the copy.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal

from app.guardrails.untrusted import detect_injection_signals, strip_injected_sentences

RULES_VERSION = "marketing-rules-v1"
Severity = Literal["block", "warn"]


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: Severity
    message: str
    excerpt: str


@dataclass(frozen=True)
class Facts:
    """Everything a draft may rely on: listing or product text, key facts, and the price."""

    text: str
    price: Decimal | None
    currency: str


_I = re.IGNORECASE
CLAIMS: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "health_claim",
        "Health or medical claim: not allowed unless the product facts state it",
        re.compile(
            r"\b(cures?|cured|heals?|therapy|therapeutic|clinically|doctor[- ]recommended|fda|"
            r"medical[- ]grade|relieves? pain|prevents? (?:disease|illness|infection|cancer))\b",
            _I,
        ),
    ),
    (
        "guarantee",
        "Guarantee or absolute claim",
        re.compile(
            r"\b(guarantee[sd]?|risk[- ]free|never fails?|best in the world|number one)\b"
            r"|\b100\s?%|#1\b",
            _I,
        ),
    ),
    (
        "urgency",
        "Fake urgency or scarcity",
        re.compile(
            r"\bonly \d+ (?:left|remaining)\b|\blimited stock\b|\bselling fast\b|\bhurry\b"
            r"|\blast chance\b|\bends tonight\b|\btoday only\b",
            _I,
        ),
    ),
    (
        "social_proof",
        "Reviews, ratings or sales numbers that are not in the product facts",
        re.compile(
            r"\b\d[\d,]*\+?\s*(?:happy\s+)?(?:people|customers|buyers|users)\b"
            r"|\brated \d(?:\.\d)? stars?\b|\bbest[- ]?sellers?\b"
            r"|[\"“][^\"”]{3,}[\"”]\s*[—–-]\s*[A-Z]",
            _I,
        ),
    ),
    (
        "discount",
        "Discount or offer that is not in the product facts",
        re.compile(
            r"\bwas\s*(?:₹|rs\.?|inr)\s*\d|\b\d{1,3}\s?% off\b|\bdiscount(?:ed)?\b"
            r"|\bsale price\b|\bfree gift\b",
            _I,
        ),
    ),
]

_MONEY = re.compile(r"(?:₹|\brs\.?|\binr)\s*(\d[\d,]*(?:\.\d{1,2})?)|\b(\d[\d,]*\.\d{2})\b", _I)
_NUMBER_WITH_UNIT = re.compile(
    r"\b\d+(?:\.\d+)?\s?(?:mah|hours?|hrs?|watts?|w|cm|mm|kg|g|ml|gb|tb|inch(?:es)?|x)\b"
    r"|\bip[x\d]\d\b",
    _I,
)
PRICE_MISMATCH = "Price differs from the listing price"
UNSUPPORTED_NUMBER = "Number not found in the product facts"
TOO_LONG = "Too long for this channel"
INSTRUCTION = "Contains instruction-like text"


def _excerpt(text: str, start: int, end: int) -> str:
    """At most 80 characters of the draft around the match."""
    room = max(0, 80 - (end - start)) // 2
    a, b = max(0, start - room), min(len(text), end + room)
    return text[a:b][:80]


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text.lower())


def _amount(raw: str) -> Decimal | None:
    try:
        return Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None


def _check_text(text: str, facts: Facts, facts_lower: str, facts_squashed: str) -> list[Finding]:
    found: list[Finding] = []
    for rule, message, pattern in CLAIMS:
        for match in pattern.finditer(text):
            if match.group(0).lower() in facts_lower:
                continue  # stated by the product facts: allowed
            found.append(Finding(rule, "block", message, _excerpt(text, *match.span())))
            break  # once per rule per field
    for match in _MONEY.finditer(text):
        amount = _amount(match.group(1) or match.group(2))
        if amount is None or facts.price is None or amount != facts.price:
            found.append(
                Finding("price_mismatch", "block", PRICE_MISMATCH, _excerpt(text, *match.span()))
            )
            break
    for match in _NUMBER_WITH_UNIT.finditer(text):
        if _squash(match.group(0)) not in facts_squashed:
            found.append(
                Finding(
                    "unsupported_number", "warn", UNSUPPORTED_NUMBER, _excerpt(text, *match.span())
                )
            )
    if detect_injection_signals(text):
        found.append(Finding("instruction_text", "warn", INSTRUCTION, text[:80]))
    return found


def check_draft(
    fields: dict[str, str | list[str]], facts: Facts, limits: dict[str, int]
) -> list[Finding]:
    """All findings for a draft, field by field (lists such as hashtags are joined).

    Evidence comes only from fact sentences without instruction-like text, so a hostile
    supplier description cannot make a forbidden claim look "stated by the facts"."""
    evidence = strip_injected_sentences(facts.text)
    facts_lower = evidence.lower()
    facts_squashed = _squash(evidence)
    findings: list[Finding] = []
    for name, value in fields.items():
        text = " ".join(value) if isinstance(value, list) else value
        limit = limits.get(name)
        if limit is not None and len(text) > limit:
            findings.append(Finding("length", "warn", TOO_LONG, text[:80]))
        findings.extend(_check_text(text, facts, facts_lower, facts_squashed))
    return findings


def blocking(findings: list[Finding]) -> bool:
    return any(f.severity == "block" for f in findings)
