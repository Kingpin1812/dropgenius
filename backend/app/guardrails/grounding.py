"""Deterministic grounding: a claim survives only if its quote appears in the source text."""

import re
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")

_WHITESPACE = re.compile(r"\s+")
MIN_QUOTE_CHARS = 3


def _normalize(text: str) -> str:
    return _WHITESPACE.sub(" ", text.casefold()).strip()


def quote_in_source(quote: str, source: str) -> bool:
    """True when `quote` (ignoring case and spacing) occurs verbatim in `source`."""
    q = _normalize(quote)
    return len(q) >= MIN_QUOTE_CHARS and q in _normalize(source)


def filter_grounded(
    items: list[T], *, source: str, quote_of: Callable[[T], str]
) -> tuple[list[T], list[T]]:
    """Split items into (kept, dropped) by whether their quote is found in `source`."""
    kept: list[T] = []
    dropped: list[T] = []
    for item in items:
        (kept if quote_in_source(quote_of(item), source) else dropped).append(item)
    return kept, dropped
