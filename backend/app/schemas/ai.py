"""Request/response models for AI endpoints.

`AgentResult` is the standard agent output envelope from PRD §6.
"""

import uuid
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T", bound=BaseModel)

# The wrapped prompt (system prompt + data-block framing) must stay under
# LLM_MAX_INPUT_CHARS (default 20000), so pasted text is capped lower.
EXTRACT_MAX_TEXT_CHARS = 15000


class AgentResult(BaseModel, Generic[T]):
    status: Literal["success"] = "success"
    agent_name: str
    run_id: uuid.UUID
    summary: str
    data: T
    evidence: list[str]
    warnings: list[str]
    requires_approval: Literal[False] = False
    model: str
    trace_id: str | None
    trace_url: str | None


class ExtractProductRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=20, max_length=EXTRACT_MAX_TEXT_CHARS)


class AIStatus(BaseModel):
    provider: str
    model: str
    model_available: bool
    tracing: Literal["langfuse", "off"]
    agents_enabled: bool
