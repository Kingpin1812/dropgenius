"""Typed contract shared by every research connector (FREE_APIS §4)."""

from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel, Field

ConnectorStatus = Literal["success", "partial", "unavailable", "not_configured", "error"]
HealthStatus = Literal["configured", "not_configured", "available", "unavailable"]


class EvidenceItem(BaseModel):
    """One sourced fact: where it came from and when we saw it. Text is untrusted data."""

    connector: str
    title: str = Field(max_length=500)
    url: str
    snippet: str | None = Field(default=None, max_length=1000)
    published_at: datetime | None = None
    retrieved_at: datetime
    metrics: dict[str, str | int | float] = Field(default_factory=dict)


class TrendTopic(BaseModel):
    title: str = Field(max_length=500)
    approx_traffic: str | None = None  # as reported by Google, e.g. "2000+"
    published_at: datetime | None = None
    news: list[EvidenceItem] = Field(default_factory=list)
    url: str | None = None


class ConnectorResult(BaseModel):
    """Outcome of one connector call. Warnings are fixed text — never exception strings."""

    connector: str
    status: ConnectorStatus
    items: list[EvidenceItem] = Field(default_factory=list)
    topics: list[TrendTopic] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ConnectorHealth(BaseModel):
    name: str
    status: HealthStatus
    detail: str


class ResearchConnector(Protocol):
    name: str

    def health_check(self) -> ConnectorHealth: ...

    def search(self, query: str, *, geo: str, limit: int) -> ConnectorResult: ...
