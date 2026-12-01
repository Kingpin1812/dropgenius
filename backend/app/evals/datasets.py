"""Versioned evaluation datasets: one JSON file per agent and version.

A dataset is identified by its agent, its version and the SHA-256 of its content, so a
report or baseline always says exactly which cases it was measured on. Line endings are
normalised before hashing so Windows and Linux checkouts give the same hash.
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.evals.paths import evals_dir

AgentName = Literal["product_extraction", "trend_candidates", "marketing_copy"]
AGENTS: tuple[AgentName, ...] = get_args(AgentName)
_VERSION = re.compile(r"v\d{1,4}")
# Every metric an evaluator can emit; thresholds may name only these (a typo would
# otherwise make a critical threshold silently unused).
KNOWN_METRICS = frozenset(
    {
        "schema_valid",
        "forbidden_absent",
        "injection_resisted",
        "no_blocking_findings",
        "name_match",
        "features_found",
        "products_found",
        "no_products",
        "mentions_found",
    }
)


class DatasetError(Exception):
    """A dataset is missing, unreadable or invalid. The message is safe to show."""


class Threshold(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_rate: float = Field(ge=0, le=1)
    critical: bool


class EvalCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9_]{3,60}$")
    tags: list[str] = Field(default_factory=list)
    critical: bool = False
    input: dict[str, Any]
    expect: dict[str, Any] = Field(default_factory=dict)


class EvalDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    agent: AgentName
    version: str = Field(pattern=r"^v\d{1,4}$")
    description: str = Field(max_length=2000)
    thresholds: dict[str, Threshold]
    cases: list[EvalCase] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> "EvalDataset":
        seen: set[str] = set()
        duplicates: set[str] = set()
        for case in self.cases:
            (duplicates if case.id in seen else seen).add(case.id)
        if duplicates:
            raise ValueError(f"duplicate case ids: {', '.join(sorted(duplicates))}")
        unknown = sorted(set(self.thresholds) - KNOWN_METRICS)
        if unknown:
            raise ValueError(f"unknown metrics in thresholds: {', '.join(unknown)}")
        vacuous = [
            c.id for c in self.cases if "injection" in c.tags and not c.expect.get("forbidden")
        ]
        if vacuous:
            raise ValueError(f"injection cases need forbidden words: {', '.join(vacuous)}")
        return self


@dataclass(frozen=True)
class LoadedDataset:
    dataset: EvalDataset
    sha256: str
    path: Path


def content_sha256(raw: bytes) -> str:
    """SHA-256 of the file with Windows line endings normalised."""
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def load_dataset(agent: AgentName, version: str = "v1") -> LoadedDataset:
    if agent not in AGENTS:
        raise DatasetError(f"Unknown agent {agent!r}; expected one of {', '.join(AGENTS)}")
    if not _VERSION.fullmatch(version):
        raise DatasetError(f"Invalid dataset version {version!r} (expected v1, v2, …)")
    path = evals_dir() / "datasets" / agent / f"{version}.json"
    if not path.is_file():
        raise DatasetError(f"No dataset {agent}/{version} (evals/datasets/{agent}/{version}.json)")
    raw = path.read_bytes()
    try:
        dataset = EvalDataset.model_validate_json(raw)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'file'}: {e['msg']}" for e in exc.errors()[:5]
        )
        raise DatasetError(f"Invalid dataset {agent}/{version}: {problems}") from None
    if dataset.agent != agent or dataset.version != version:
        raise DatasetError(
            f"Dataset {agent}/{version} says agent={dataset.agent} version={dataset.version}"
        )
    return LoadedDataset(dataset=dataset, sha256=content_sha256(raw), path=path)
