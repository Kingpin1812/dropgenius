"""marketing-rules-v2: deterministic checks for marketing drafts (FREE_APIS §3.5 "Marketing
safety"). They run on every draft, whether the AI or a person wrote it. They are a first
filter in front of the admin's review, not a proof that copy is honest.

- block: health or medical claims, guarantees and absolutes, fake urgency or scarcity, fake
  social proof (including quoted testimonials), discounts and offers, and any price that is
  not the product's price (or is in another currency). A claim is allowed only when the
  operator's own key facts state the same words (whole words, not negated). Product and
  supplier text never unlocks a claim, and key facts that contain instruction-like text
  unlock nothing.
- warn: numbers with units (or IP ratings, or percentages) not found in the facts, text too
  long for the channel, and instruction-like text echoed into the copy.

All text is normalised first (NFKC, invisible characters removed, common Cyrillic/Greek
look-alike letters folded, spaces collapsed, CamelCase hashtags split), so disguised
spellings are checked like plain ones.
"""

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal

from app.guardrails.untrusted import detect_injection_signals

RULES_VERSION = "marketing-rules-v2"
Severity = Literal["block", "warn"]


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: Severity
    message: str
    excerpt: str


@dataclass(frozen=True)
class Facts:
    """What a draft may rely on.

    `text` is the listing or product text (often from a supplier): it backs numbers only.
    `key_facts` is what the operator typed: the only evidence that can allow a claim."""

    text: str
    price: Decimal | None
    currency: str
    key_facts: str = ""


_I = re.IGNORECASE
_TAG_STOP = r"(?!\s+(?:yourself|your|you|someone|them|him|her|friends?|family|dad|mom))"
CLAIMS: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "health_claim",
        "Health or medical claim: not allowed unless your key facts state it",
        re.compile(
            r"\b(?:cures?|cured|curing|heals?|healed|healing|therapy|therapeutic|clinically"
            r"|doctor[-\s]+recommended|fda|medical[-\s]+grade|relieves?\s+pain|pain\s+relief"
            r"|prevents?\s+(?:disease|illness|infection|cancer))\b"
            r"|(?<!\ba\s)\btreat(?:s|ed|ing|ments?)?\b" + _TAG_STOP,
            _I,
        ),
    ),
    (
        "guarantee",
        "Guarantee or absolute claim",
        re.compile(
            r"\b(?:guarantee[sd]?|guaranteeing|risk[-\s]*free|never\s+fails?"
            r"|best\s+in\s+the\s+world|number\s+one)\b|(?<!\w)100\s*%|(?<!\w)#\s*1(?!\d)",
            _I,
        ),
    ),
    (
        "urgency",
        "Fake urgency or scarcity",
        re.compile(
            r"\bonly\s+\d+\s+(?:left|remaining)\b|\blimited[-\s]+(?:stock|time|edition)\b"
            r"|\bselling\s+fast\b|(?<!no need to )(?<!\bno )\bhurry\b|\blast\s+chance\b"
            r"|\bends\s+(?:tonight|today|soon|tomorrow)\b|\btoday\s+only\b|\bact\s+(?:now|fast)\b"
            r"|\bwhile\s+(?:stocks?|supplies)\s+lasts?\b|\bdon'?t\s+miss\s+out\b",
            _I,
        ),
    ),
    (
        "social_proof",
        "Reviews, ratings or sales numbers that are not in your key facts",
        re.compile(
            r"\b\d[\d,.]*\s*k\+?\s+(?:happy\s+|satisfied\s+)?(?:people|customers|buyers|users"
            r"|reviews?|sold)\b"
            r"|\b\d[\d,]*\+\s*(?:happy\s+|satisfied\s+)?(?:people|customers|buyers|users"
            r"|reviews?|sold)\b"
            r"|\b\d{2,}[\d,]*\s+(?:happy\s+|satisfied\s+)?(?:customers|buyers|users|reviews?)\b"
            r"|\b\d{3,}[\d,]*\s+people\b|\b(?:happy|satisfied)\s+customers\b"
            r"|\brated\s+\d(?:\.\d)?\b|\b\d(?:\.\d)?\s*(?:★|stars?\b|/\s*5\b)"
            r"|\bbest[-\s]*sell(?:ers?|ing)\b"
            r"|[\"“][^\"”]{3,}[\"”]\s*[—–-]\s*(?-i:[A-Z])",
            _I,
        ),
    ),
    (
        "discount",
        "Discount or offer that is not in your key facts",
        re.compile(
            r"\bwas\s*(?:₹|rs\.?|inr)\s*\d|\b\d{1,3}\s*(?:%|percent)\s+off\b"
            r"|\bsave\s+(?:up\s+to\s+)?(?:\d{1,3}\s*(?:%|percent)|(?:₹|rs\.?|inr)\s*\d)"
            r"|\bdiscount(?:s|ed)?\b|\bsale\s+price\b|\b(?:on|big|mega|flash)\s+sale\b"
            r"|\bfree\s+(?:gift|shipping|delivery)\b|\bbuy\s+one\s+get\s+one\b|\bbogo\b"
            r"|\bhalf\s+price\b|\bcoupon\b|\bpromo\s+code\b",
            _I,
        ),
    ),
]

# Lower-case hashtag bodies cannot be split into words, so they are searched for stems
# (written so everyday tags such as #healthylife or #securefit do not match).
_TAG_STEMS: list[tuple[str, re.Pattern[str]]] = [
    (
        "health_claim",
        re.compile(
            r"(?<!se)(?<!pro)(?<!mani)(?<!pedi)cur(?:e[sd]?|ing)|heal(?!th)|therap|clinical|fda"
            r"|painrelief"
        ),
    ),
    ("guarantee", re.compile(r"guarantee|riskfree|numberone")),
    (
        "urgency",
        re.compile(
            r"hurry|limitedstock|limitedtime|lastchance|todayonly|sellingfast|actnow"
            r"|whilestockslast"
        ),
    ),
    ("social_proof", re.compile(r"bestsell|happycustomers|fivestar|5star")),
    (
        "discount",
        re.compile(
            r"discount|freegift|freeshipping|percentoff|bogo|flashsale|bigsale|megasale|onsale"
        ),
    ),
]
_MESSAGES = {rule: message for rule, message, _ in CLAIMS}

_MONEY = re.compile(
    r"(?P<lsym>₹|\brs\.?|\binr|\$|€|£|\busd|\beur|\bgbp)\s*(?P<lamt>\d[\d,]*(?:\.\d{1,2})?)"
    r"|(?P<tamt>\b\d[\d,]*(?:\.\d{1,2})?)\s*(?P<tsym>/-|(?:inr|rs|rupees?|usd|dollars?|eur|gbp)\b)"
    r"|(?P<bamt>\b\d[\d,]*\.\d{2})\b",
    _I,
)
_CURRENCY_OF = {
    "₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "rupee": "INR", "rupees": "INR",
    "/-": "INR", "$": "USD", "usd": "USD", "dollar": "USD", "dollars": "USD", "€": "EUR",
    "eur": "EUR", "£": "GBP", "gbp": "GBP",
}  # fmt: skip
_NUMBER_WITH_UNIT = re.compile(
    r"\b\d+(?:\.\d+)?\s?(?:mah|hours?|hrs?|watts?|w|cm|mm|kg|g|ml|gb|tb|inch(?:es)?|x)\b"
    r"|\b\d+(?:\.\d+)?\s?%|\bip[x\d]\d\b",
    _I,
)
_NEGATED = re.compile(r"\b(?:not|no|never|non|without|isn'?t|aren'?t)\W+(?:\w+\W+)?$", _I)
_HASHTAG = re.compile(r"#(\w+)")
_TAG_SPLIT = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])")
_CONFUSABLES = str.maketrans(
    "аеорсухіјѕԁһӏАВЕКМНОРСТХІЈЅαοειкνρτυχΑΒΕΗΙΚΜΝΟΡΤΥΧΖ",
    "aeopcyxijsdhlABEKMHOPCTXIJSaoeikvptuxABEHIKMNOPTYXZ",
)

PRICE_MISMATCH = "Price differs from the listing price"
UNSUPPORTED_NUMBER = "Number not found in the product facts"
TOO_LONG = "Too long for this channel"
INSTRUCTION = "Contains instruction-like text"


def clean_text(text: str) -> str:
    """NFKC, no invisible or control characters, look-alikes folded, spaces collapsed."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(
        ch for ch in text if ch in "\n\t" or unicodedata.category(ch) not in ("Cc", "Cf")
    )
    text = text.translate(_CONFUSABLES)
    return re.sub(r"[^\S\n]+", " ", text).strip()


def _split_tags(text: str) -> str:
    return _HASHTAG.sub(lambda m: "#" + _TAG_SPLIT.sub(" ", m.group(1)), text)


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


def _stated(term: str, evidence: str) -> bool:
    """`term` appears in the evidence as whole words, and not right after a negation."""
    pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", _I)
    return any(
        not _NEGATED.search(evidence[max(0, m.start() - 30) : m.start()])
        for m in pattern.finditer(evidence)
    )


def _claims(text: str, tags: list[str], evidence: str) -> list[Finding]:
    found: list[Finding] = []
    for rule, message, pattern in CLAIMS:
        for match in pattern.finditer(text):
            if not _stated(match.group(0), evidence):
                found.append(Finding(rule, "block", message, _excerpt(text, *match.span())))
                break  # once per rule per field
    reported = {f.rule for f in found}
    squashed_evidence = _squash(evidence)
    for rule, stems in _TAG_STEMS:
        if rule in reported:
            continue
        hit = next(
            (
                tag
                for tag in tags
                for m in stems.finditer(tag.lower())
                if m.group(0) not in squashed_evidence
            ),
            None,
        )
        if hit is not None:
            found.append(Finding(rule, "block", _MESSAGES[rule], f"#{hit}"[:80]))
    return found


def _prices(text: str, facts: Facts) -> list[Finding]:
    for match in _MONEY.finditer(text):
        symbol = (match.group("lsym") or match.group("tsym") or "").lower()
        raw = match.group("lamt") or match.group("tamt") or match.group("bamt")
        amount = _amount(raw)
        currency = _CURRENCY_OF.get(symbol, facts.currency)
        if amount is None or facts.price is None or amount != facts.price:
            pass
        elif currency == facts.currency:
            continue
        return [Finding("price_mismatch", "block", PRICE_MISMATCH, _excerpt(text, *match.span()))]
    return []


def _check_text(text: str, facts: Facts, evidence: str, numbers: set[str]) -> list[Finding]:
    base = clean_text(text)
    tags = _HASHTAG.findall(base)
    text = _split_tags(base)
    found = _claims(text, tags, evidence) + _prices(text, facts)
    for match in _NUMBER_WITH_UNIT.finditer(text):
        if _squash(match.group(0)) not in numbers:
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
    """All findings for a draft, field by field (lists such as hashtags are joined)."""
    key_facts = clean_text(facts.key_facts)
    # Key facts that carry instructions (often pasted supplier text) unlock nothing.
    evidence = "" if detect_injection_signals(key_facts) else key_facts
    all_facts = _split_tags(clean_text(f"{facts.text}\n{facts.key_facts}"))
    numbers = {_squash(m.group(0)) for m in _NUMBER_WITH_UNIT.finditer(all_facts)}
    findings: list[Finding] = []
    for name, value in fields.items():
        text = " ".join(value) if isinstance(value, list) else value
        limit = limits.get(name)
        if limit is not None and len(text) > limit:
            findings.append(Finding("length", "warn", TOO_LONG, text[:80]))
        findings.extend(_check_text(text, facts, evidence, numbers))
    return findings


def blocking(findings: list[Finding]) -> bool:
    return any(f.severity == "block" for f in findings)
