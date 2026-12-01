"""Model providers for evaluations.

- `RecordingProvider` wraps the real model and saves each answer per case (live runs).
- `ReplayProvider` answers from those recordings, so a run is free and repeatable.

An answer the model got wrong (invalid output) is recorded as `{"__error__":
"invalid_output"}` and replays as the same error, so replay reproduces live failures.
"""

from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from app.llm.errors import InvalidModelOutput
from app.llm.provider import LLMProvider
from app.llm.types import ChatMessage, LLMUsage, StructuredResult

T = TypeVar("T", bound=BaseModel)
INVALID_MARK = {"__error__": "invalid_output"}


class MissingRecording(Exception):
    """The recording has no (or too few) answers for a case: re-record the dataset."""

    def __init__(self, case_id: str) -> None:
        self.case_id = case_id
        super().__init__(f"No recorded model answer for case {case_id!r}; record it again")


class EvalProvider(LLMProvider, Protocol):
    def start_case(self, case_id: str) -> None: ...


class ReplayProvider:
    name = "replay"

    def __init__(self, recordings: dict[str, list[dict[str, Any]]], *, model: str) -> None:
        self.model = model
        self._recordings = recordings
        self._queue: list[dict[str, Any]] = []
        self._case = ""

    def start_case(self, case_id: str) -> None:
        if case_id not in self._recordings:
            raise MissingRecording(case_id)
        self._case = case_id
        self._queue = list(self._recordings[case_id])

    def generate_structured(
        self,
        *,
        messages: list[ChatMessage],
        output_model: type[T],
        generation_name: str,
        metadata: dict[str, str] | None = None,
    ) -> StructuredResult[T]:
        if not self._queue:
            raise MissingRecording(self._case)
        answer = self._queue.pop(0)
        if answer == INVALID_MARK:
            raise InvalidModelOutput(1)
        return StructuredResult[output_model](  # type: ignore[valid-type]
            data=output_model.model_validate(answer),
            model=self.model,
            usage=LLMUsage(),
            attempts=1,
            latency_ms=0,
        )

    def is_model_available(self) -> bool:
        return True


class RecordingProvider:
    def __init__(self, inner: LLMProvider) -> None:
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.recorded: dict[str, list[dict[str, Any]]] = {}
        self._case = ""

    def start_case(self, case_id: str) -> None:
        self._case = case_id
        self.recorded[case_id] = []

    def generate_structured(
        self,
        *,
        messages: list[ChatMessage],
        output_model: type[T],
        generation_name: str,
        metadata: dict[str, str] | None = None,
    ) -> StructuredResult[T]:
        try:
            result = self.inner.generate_structured(
                messages=messages,
                output_model=output_model,
                generation_name=generation_name,
                metadata=metadata,
            )
        except InvalidModelOutput:
            self.recorded[self._case].append(dict(INVALID_MARK))
            raise
        self.recorded[self._case].append(result.data.model_dump(mode="json"))
        return result

    def is_model_available(self) -> bool:
        return self.inner.is_model_available()
