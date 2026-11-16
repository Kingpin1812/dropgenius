"""Shared test doubles."""

from typing import Any, TypeVar

from pydantic import BaseModel

from app.llm.types import ChatMessage, LLMUsage, StructuredResult

T = TypeVar("T", bound=BaseModel)


class FakeProvider:
    """LLMProvider stand-in: returns a preset model output (or raises), records the call."""

    name = "fake"
    model = "llama3.2:latest"

    def __init__(self, result: Any = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls = 0
        self.messages: list[ChatMessage] = []
        self.metadata: dict[str, str] = {}
        self.generation_name = ""

    def generate_structured(
        self,
        *,
        messages: list[ChatMessage],
        output_model: type[T],
        generation_name: str,
        metadata: dict[str, str] | None = None,
    ) -> StructuredResult[T]:
        self.calls += 1
        self.messages = messages
        self.metadata = metadata or {}
        self.generation_name = generation_name
        if self.error is not None:
            raise self.error
        data = (
            self.result
            if isinstance(self.result, output_model)
            else output_model.model_validate(self.result)
        )
        return StructuredResult[output_model](  # type: ignore[valid-type]
            data=data,
            model=self.model,
            usage=LLMUsage(prompt_tokens=50, completion_tokens=20),
            attempts=1,
            latency_ms=5,
        )

    def is_model_available(self) -> bool:
        return True
