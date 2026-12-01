"""API shapes for evaluation runs (Phase 9)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.evals.datasets import AgentName


class DatasetOut(BaseModel):
    agent: AgentName
    version: str
    name: str
    description: str
    case_count: int
    sha256: str


class EvalRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent: AgentName
    mode: Literal["live", "replay"] = "replay"


class EvalRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent: str
    dataset_version: str
    dataset_sha256: str
    prompt_version: str
    model: str
    mode: str
    status: str
    error: str | None
    blocking: bool | None
    metrics: dict[str, Any]
    case_count: int
    failed_cases: list[dict[str, Any]]
    started_at: datetime
    finished_at: datetime | None


class EvalRunDetail(EvalRunOut):
    comparison: dict[str, Any] | None
    cases: list[dict[str, Any]]
