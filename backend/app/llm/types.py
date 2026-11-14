"""Typed messages and results passed to and from model providers."""

from typing import Generic, Literal, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMUsage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class StructuredResult(BaseModel, Generic[T]):
    """A validated model answer plus what it cost."""

    data: T
    model: str
    usage: LLMUsage
    attempts: int
    latency_ms: int
