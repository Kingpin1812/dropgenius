"""Model providers.

One adapter covers every OpenAI-compatible server (Ollama's /v1 endpoint, vLLM).
Output is constrained with a JSON schema *and* validated with Pydantic: the schema
is a request, validation is the guarantee. Nothing unvalidated leaves this module.
"""

import threading
import time
from typing import Any, Protocol, TypeVar

import openai
from openai.types import CompletionUsage
from openai.types.chat import ChatCompletion
from opentelemetry.trace import SpanKind
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.llm.errors import (
    AgentsDisabled,
    InputTooLarge,
    InvalidModelOutput,
    LLMBusy,
    ModelNotAllowed,
    ModelNotFound,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.llm.types import ChatMessage, LLMUsage, StructuredResult
from app.observability.metrics import record_llm_call, record_provider_call, status_class
from app.observability.spans import current_span, observed

T = TypeVar("T", bound=BaseModel)

REPAIR_INSTRUCTION = (
    "Your previous reply did not match the required JSON schema. "
    "Reply again with only valid JSON for the schema."
)
_REPAIR_ECHO_LIMIT = 2000

_semaphores: dict[int, threading.BoundedSemaphore] = {}
_semaphores_lock = threading.Lock()


def get_semaphore(capacity: int) -> threading.BoundedSemaphore:
    """Process-wide model-call slots, shared by every provider with this capacity."""
    with _semaphores_lock:
        if capacity not in _semaphores:
            _semaphores[capacity] = threading.BoundedSemaphore(capacity)
        return _semaphores[capacity]


class LLMProvider(Protocol):
    name: str
    model: str

    def generate_structured(
        self,
        *,
        messages: list[ChatMessage],
        output_model: type[T],
        generation_name: str,
        metadata: dict[str, str] | None = None,
    ) -> StructuredResult[T]: ...

    def is_model_available(self) -> bool: ...


class OpenAICompatibleProvider:
    def __init__(
        self,
        *,
        name: str,
        client: openai.OpenAI,
        model: str,
        settings: Settings,
        langfuse_kwargs: bool,
    ) -> None:
        self.name = name
        self.client = client
        self.model = model
        self._settings = settings
        # The Langfuse OpenAI wrapper accepts `name`/`metadata`; the plain client rejects them.
        self._langfuse_kwargs = langfuse_kwargs

    def is_model_available(self) -> bool:
        """True when the server lists this model (`GET /v1/models`, 3 s timeout)."""
        try:
            models = self.client.with_options(timeout=3.0, max_retries=0).models.list()
            return any(m.id == self.model for m in models)
        except Exception:  # noqa: BLE001 - any failure means "not available"
            return False

    def generate_structured(
        self,
        *,
        messages: list[ChatMessage],
        output_model: type[T],
        generation_name: str,
        metadata: dict[str, str] | None = None,
    ) -> StructuredResult[T]:
        s = self._settings
        if not s.agents_enabled:
            raise AgentsDisabled("AI features are disabled (AGENTS_ENABLED=false)")
        if self.model not in s.llm_allowed_models:
            raise ModelNotAllowed(f"Model '{self.model}' is not in LLM_ALLOWED_MODELS")
        if sum(len(m.content) for m in messages) > s.llm_max_input_chars:
            raise InputTooLarge(f"Prompt exceeds {s.llm_max_input_chars} characters")

        slot = get_semaphore(s.llm_max_concurrency)
        if not slot.acquire(blocking=False):
            raise LLMBusy("The AI model is busy with another request")
        try:
            return self._generate(messages, output_model, generation_name, metadata or {})
        finally:
            slot.release()

    def _generate(
        self,
        messages: list[ChatMessage],
        output_model: type[T],
        generation_name: str,
        metadata: dict[str, str],
    ) -> StructuredResult[T]:
        s = self._settings
        conversation: list[dict[str, str]] = [m.model_dump() for m in messages]
        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": output_model.__name__,
                "schema": output_model.model_json_schema(),
                "strict": True,
            },
        }
        extra: dict[str, Any] = (
            {"name": generation_name, "metadata": metadata} if self._langfuse_kwargs else {}
        )
        max_attempts = 1 + s.llm_max_validation_retries
        started = time.monotonic()
        for attempt in range(1, max_attempts + 1):
            content, usage = self._call(conversation, response_format, extra)
            if content:
                try:
                    data = output_model.model_validate_json(content)
                except ValidationError:
                    pass
                else:
                    return StructuredResult[T](
                        data=data,
                        model=self.model,
                        usage=LLMUsage(
                            prompt_tokens=usage.prompt_tokens if usage else None,
                            completion_tokens=usage.completion_tokens if usage else None,
                        ),
                        attempts=attempt,
                        latency_ms=int((time.monotonic() - started) * 1000),
                    )
            conversation = [
                *conversation,
                {"role": "assistant", "content": (content or "")[:_REPAIR_ECHO_LIMIT]},
                {"role": "user", "content": REPAIR_INSTRUCTION},
            ]
        raise InvalidModelOutput(attempts=max_attempts)

    def _call(
        self,
        conversation: list[dict[str, str]],
        response_format: dict[str, Any],
        extra: dict[str, Any],
    ) -> tuple[str | None, CompletionUsage | None]:
        """One model call. Returns (content, usage); every failure becomes an LLMError."""
        s = self._settings
        # Typed as Any: the Langfuse wrapper adds kwargs the OpenAI overloads don't declare.
        create: Any = self.client.chat.completions.create
        # The model-server boundary: one span + metrics per call (status is a fixed label).
        started = time.monotonic()
        status = "invalid_response"
        tokens = (0, 0)
        span_attrs = {"llm.provider": self.name, "llm.model": self.model}
        with observed("llm.chat", kind="span", span_kind=SpanKind.CLIENT, attributes=span_attrs):
            try:
                try:
                    completion = create(
                        model=self.model,
                        messages=conversation,
                        temperature=s.llm_temperature,
                        max_tokens=s.llm_max_output_tokens,
                        response_format=response_format,
                        **extra,
                    )
                # Order matters: APITimeoutError is a subclass of APIConnectionError.
                except openai.APITimeoutError:
                    status = "timeout"
                    raise ProviderTimeout("The model did not answer in time") from None
                except openai.APIConnectionError:
                    status = "connection_error"
                    raise ProviderUnavailable("The model server is not reachable") from None
                except openai.NotFoundError:
                    status = "404"
                    raise ModelNotFound(
                        f"Model '{self.model}' is not available on the server"
                    ) from None
                except openai.APIStatusError as exc:
                    status = status_class(exc.status_code)
                    raise ProviderUnavailable(
                        f"Model server error (HTTP {exc.status_code})"
                    ) from None
                except (openai.APIError, ValueError):
                    # e.g. a 200 with a body that isn't JSON (wrong server behind the base URL)
                    raise ProviderUnavailable(
                        "The model server sent an unexpected response"
                    ) from None
                if not isinstance(completion, ChatCompletion):
                    raise ProviderUnavailable("The model server sent an unexpected response")
                try:
                    content = completion.choices[0].message.content if completion.choices else None
                except (AttributeError, IndexError, TypeError):
                    raise ProviderUnavailable(
                        "The model server sent an unexpected response"
                    ) from None
                status = "success"
                usage = completion.usage
                if usage is not None:
                    tokens = (usage.prompt_tokens or 0, usage.completion_tokens or 0)
                    current_span().set_attribute("llm.tokens.prompt", tokens[0])
                    current_span().set_attribute("llm.tokens.completion", tokens[1])
                return content, usage
            finally:
                elapsed = time.monotonic() - started
                record_llm_call(self.name, self.model, status, elapsed, tokens)
                provider_status = "2xx" if status in ("success", "invalid_response") else status
                record_provider_call(self.name, provider_status, elapsed)
