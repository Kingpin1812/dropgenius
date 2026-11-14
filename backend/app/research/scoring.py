"""Deterministic candidate normalisation, de-duplication, and scoring.

Pure functions only: same input, same output. The LLM never changes a score. The
formula is versioned (`SCORE_VERSION`) so stored scores stay interpretable.

Score (0-100) = trend_momentum (0-40) + evidence_breadth (0-30)
              + freshness (0-20) + source_diversity (0-10)
"""

import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher
from typing import Literal
from urllib.parse import urlsplit

from app.research.types import EvidenceItem

SCORE_VERSION = "research-score-v1"
NEAR_DUPLICATE_RATIO = 0.9
TRENDS_HOST = "trends.google.com"
COMPETITION_WARNING = "Competition not measured yet (no data source)."

_NON_WORD = re.compile(r"[^\w\s]|_", re.UNICODE)
_SPACES = re.compile(r"\s+")
_TRAFFIC = re.compile(r"^\s*([\d,]+(?:\.\d+)?)\s*([KkMm]?)\s*\+?\s*$")


def normalize_name(name: str) -> str:
    """Comparison key: symbol marks dropped (™ ® ©), NFKC, case-folded, punctuation ->
    spaces, whitespace collapsed. Marks go first: NFKC would turn "Fan™" into "FanTM"."""
    name = "".join(ch for ch in name if not unicodedata.category(ch).startswith("S"))
    text = unicodedata.normalize("NFKC", name).casefold()
    return _SPACES.sub(" ", _NON_WORD.sub(" ", text)).strip()


def parse_approx_traffic(value: str | None) -> int | None:
    """Google's approximate traffic ("2000+", "20K+", "1M+") as an int; None if unknown."""
    if not value:
        return None
    match = _TRAFFIC.match(value)
    if not match:
        return None
    number = float(match.group(1).replace(",", ""))
    multiplier = {"": 1, "k": 1_000, "m": 1_000_000}[match.group(2).lower()]
    return int(number * multiplier)


@dataclass
class RawCandidate:
    name: str
    origin: Literal["trend", "manual"]
    traffic: int | None
    evidence: list[EvidenceItem] = field(default_factory=list)


def _same(a: str, b: str) -> bool:
    ka, kb = normalize_name(a), normalize_name(b)
    return ka == kb or SequenceMatcher(None, ka, kb).ratio() >= NEAR_DUPLICATE_RATIO


def dedupe_candidates(cands: list[RawCandidate]) -> list[RawCandidate]:
    """Merge near-duplicates into the first one seen; evidence unioned by URL, order kept."""
    merged: list[RawCandidate] = []
    for cand in cands:
        target = next((m for m in merged if _same(m.name, cand.name)), None)
        if target is None:
            merged.append(RawCandidate(cand.name, cand.origin, cand.traffic, list(cand.evidence)))
            continue
        if cand.origin == "trend":
            target.origin = "trend"
        if cand.traffic is not None:
            target.traffic = max(target.traffic or 0, cand.traffic)
        known = {e.url for e in target.evidence}
        target.evidence.extend(e for e in cand.evidence if e.url not in known)
    return merged


@dataclass
class ScoreResult:
    score: int
    breakdown: dict[str, int]
    confidence: Literal["low", "medium", "high"]
    warnings: list[str]
    version: str = SCORE_VERSION


def _domain(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def score_candidate(c: RawCandidate, *, now: datetime) -> ScoreResult:
    domains = {d for d in (_domain(e.url) for e in c.evidence) if d and d != TRENDS_HOST}
    connectors = {e.connector for e in c.evidence if e.connector != "google_trends"}
    dates = [e.published_at for e in c.evidence if e.published_at is not None]

    momentum = 0
    if c.traffic is not None and c.traffic > 0:
        momentum = round(40 * min(1.0, math.log10(c.traffic) / 6))
    freshness = 0
    if dates:
        age_days = (now - max(dates)).total_seconds() / 86400
        freshness = 20 if age_days <= 2 else 10 if age_days <= 7 else 5 if age_days <= 30 else 0
    breakdown = {
        "trend_momentum": momentum,
        "evidence_breadth": 10 * min(3, len(domains)),
        "freshness": freshness,
        "source_diversity": 5 * min(2, len(connectors)),
    }

    if len(domains) >= 3 and len(connectors) >= 2:
        confidence: Literal["low", "medium", "high"] = "high"
    elif domains:
        confidence = "medium"
    else:
        confidence = "low"

    warnings = [COMPETITION_WARNING]
    if not domains:
        warnings.append("No independent web evidence found.")
    if c.origin == "trend" and c.traffic is None:
        warnings.append("Trend traffic unknown.")
    if c.origin == "manual":
        warnings.append("Topic typed in by a user; demand not evidenced by Trends.")
    return ScoreResult(sum(breakdown.values()), breakdown, confidence, warnings)
