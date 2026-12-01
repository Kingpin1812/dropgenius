"""Where the evaluation files live: `evals/` at the repository root, or `EVALS_DIR`."""

import os
from pathlib import Path

_REPO_EVALS = Path(__file__).resolve().parents[3] / "evals"


def evals_dir() -> Path:
    """The evals folder. Tests point `EVALS_DIR` at a temporary copy."""
    override = os.environ.get("EVALS_DIR")
    return Path(override) if override else _REPO_EVALS
