import random
from datetime import UTC, datetime, timedelta

import pytest

from app.research.scoring import (
    SCORE_VERSION,
    RawCandidate,
    dedupe_candidates,
    normalize_name,
    parse_approx_traffic,
    score_candidate,
)
from app.research.types import EvidenceItem

NOW = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)


def ev(url: str, connector: str = "searxng", age_days: float | None = None) -> EvidenceItem:
    return EvidenceItem(
        connector=connector,
        title="t",
        url=url,
        published_at=None if age_days is None else NOW - timedelta(days=age_days),
        retrieved_at=NOW,
    )


def test_normalize_name() -> None:
    # Symbol marks (™ ® ©) are dropped, so "Neck-Fan™" dedupes with "neck fan".
    assert normalize_name("  Neck-Fan™ (Portable)! ") == "neck fan portable"
    assert normalize_name("Acme® Blender©") == "acme blender"
    assert normalize_name("ＮＥＣＫ　ＦＡＮ") == "neck fan"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2000+", 2000),
        ("20K+", 20000),
        ("1M+", 1_000_000),
        ("2,000+", 2000),
        ("500", 500),
        (None, None),
        ("", None),
        ("lots", None),
    ],
)
def test_parse_approx_traffic(raw: str | None, expected: int | None) -> None:
    assert parse_approx_traffic(raw) == expected


def test_dedupe_merges_case_punctuation_and_near_duplicates() -> None:
    cands = [
        RawCandidate("Neck Fan", "manual", None, [ev("https://a.com/1")]),
        RawCandidate("neck-fan", "trend", 2000, [ev("https://b.com/1"), ev("https://a.com/1")]),
        RawCandidate("Neck Fann", "manual", 50000, []),
        RawCandidate("Desk Fan", "manual", None, []),
    ]
    out = dedupe_candidates(cands)
    assert [c.name for c in out] == ["Neck Fan", "Desk Fan"]
    merged = out[0]
    assert merged.origin == "trend"
    assert merged.traffic == 50000
    assert [e.url for e in merged.evidence] == ["https://a.com/1", "https://b.com/1"]


def test_score_known_example() -> None:
    c = RawCandidate(
        "Neck fan",
        "trend",
        2000,
        [
            ev("https://www.a.com/x", "searxng", age_days=1),
            ev("https://b.com/y", "searxng", age_days=10),
            ev("https://www.youtube.com/watch?v=1", "youtube", age_days=3),
        ],
    )
    r = score_candidate(c, now=NOW)
    assert r.breakdown == {
        "trend_momentum": 22,
        "evidence_breadth": 30,
        "freshness": 20,
        "source_diversity": 10,
    }
    assert r.score == 82
    assert r.confidence == "high"
    assert r.version == SCORE_VERSION == "research-score-v1"
    assert r.warnings == ["Competition not measured yet (no data source)."]


def test_score_no_evidence_manual() -> None:
    r = score_candidate(RawCandidate("Thing", "manual", None, []), now=NOW)
    assert r.score == 0
    assert r.confidence == "low"
    assert r.warnings == [
        "Competition not measured yet (no data source).",
        "No independent web evidence found.",
        "Topic typed in by a user; demand not evidenced by Trends.",
    ]


def test_trend_traffic_unknown_warning() -> None:
    r = score_candidate(RawCandidate("Thing", "trend", None, [ev("https://a.com")]), now=NOW)
    assert "Trend traffic unknown." in r.warnings
    assert r.confidence == "medium"


def test_trends_domain_not_counted_as_evidence() -> None:
    c = RawCandidate(
        "x", "trend", None, [ev("https://trends.google.com/trending/rss?geo=IN", "google_trends")]
    )
    r = score_candidate(c, now=NOW)
    assert r.breakdown["evidence_breadth"] == 0
    assert r.breakdown["source_diversity"] == 0


def test_freshness_steps() -> None:
    def fresh(age: float | None) -> int:
        return score_candidate(
            RawCandidate("x", "manual", None, [ev("https://a.com", age_days=age)]), now=NOW
        ).breakdown["freshness"]

    assert [fresh(a) for a in (1, 2, 5, 7, 20, 30, 31, None)] == [20, 20, 10, 10, 5, 5, 0, 0]


def test_score_bounds_0_100() -> None:
    rng = random.Random(42)
    for _ in range(50):
        evidence = [
            ev(
                f"https://d{rng.randint(0, 9)}.com/{i}",
                rng.choice(["searxng", "youtube", "google_trends"]),
                age_days=rng.choice([None, rng.uniform(0, 400)]),
            )
            for i in range(rng.randint(0, 12))
        ]
        traffic = rng.choice([None, rng.randint(1, 10**9)])
        r = score_candidate(
            RawCandidate("x", rng.choice(["trend", "manual"]), traffic, evidence), now=NOW
        )
        assert 0 <= r.score <= 100
        assert r.score == sum(r.breakdown.values())
