"""Request/response models for product research."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]


class ResearchRunCreate(BaseModel):
    """Start a run from Google Trends and/or topics typed in by the operator."""

    model_config = ConfigDict(extra="forbid")

    geo: str | None = Field(None, pattern=r"^[A-Z]{2}$")  # default: RESEARCH_DEFAULT_GEO
    use_trends: bool = True
    manual_topics: list[Topic] = Field(default_factory=list, max_length=20)
    max_topics: int = Field(10, ge=1, le=20)
    max_candidates: int = Field(5, ge=1, le=10)

    @model_validator(mode="after")
    def _needs_a_source(self) -> Self:
        if not self.use_trends and not self.manual_topics:
            raise ValueError("Enable use_trends or give at least one manual topic")
        return self


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    params: dict[str, Any]
    connector_status: dict[str, str]
    warnings: list[str]
    error: str | None
    trace_id: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    candidate_count: int = 0


class CandidateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID
    name: str
    origin: str
    score: int
    score_breakdown: dict[str, int]
    score_version: str
    confidence: str
    warnings: list[str]
    status: str
    product_id: uuid.UUID | None
    evidence_count: int = 0


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    connector: str
    title: str
    url: str
    snippet: str | None
    published_at: datetime | None
    retrieved_at: datetime
    metrics: dict[str, Any]


class CandidateDetailOut(CandidateOut):
    evidence: list[EvidenceOut]
