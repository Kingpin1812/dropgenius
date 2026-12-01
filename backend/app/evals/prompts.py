"""Which prompt each agent uses now: its declared version and a fingerprint of its text.

A recording made under another prompt is refused on replay, so a prompt change can never
pass the release gate on old answers (a forgotten version bump is caught by the
fingerprint).
"""

import hashlib
import json

from app.agents import marketing_copy, product_extraction, trend_candidates
from app.evals.datasets import AgentName

_VERSIONS: dict[str, str] = {
    "product_extraction": product_extraction.PROMPT_VERSION,
    "trend_candidates": trend_candidates.PROMPT_VERSION,
    "marketing_copy": marketing_copy.PROMPT_VERSION,
}


def prompt_version_of(agent: AgentName) -> str:
    return _VERSIONS[agent]


def prompt_fingerprint(agent: AgentName) -> str:
    """First 12 hex characters of a SHA-256 over the agent's fixed prompt text."""
    if agent == "product_extraction":
        parts: object = product_extraction.SYSTEM_PROMPT
    elif agent == "trend_candidates":
        parts = trend_candidates.SYSTEM_PROMPT
    else:
        parts = [marketing_copy.SYSTEM_PROMPT, marketing_copy.CHANNEL_BRIEFS, marketing_copy.TONES]
    text = json.dumps(parts, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
