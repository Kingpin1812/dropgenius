"""LLM error hierarchy. Messages never contain raw model output or provider error bodies."""


class LLMError(Exception):
    """Base class for every model-call failure."""


class AgentsDisabled(LLMError):
    """The AGENTS_ENABLED kill switch is off."""


class LLMBusy(LLMError):
    """All model-call slots (LLM_MAX_CONCURRENCY) are in use."""


class InputTooLarge(LLMError):
    """The prompt exceeds LLM_MAX_INPUT_CHARS."""


class ProviderUnavailable(LLMError):
    """The model server could not be reached or returned a server error."""


class ProviderTimeout(LLMError):
    """The model server did not answer within LLM_TIMEOUT_SECONDS."""


class ModelNotFound(LLMError):
    """The model server does not have the requested model installed."""


class ModelNotAllowed(LLMError):
    """The model is not in LLM_ALLOWED_MODELS."""


class ProviderNotSupported(LLMError):
    """The configured LLM_PROVIDER has no adapter yet."""


class InvalidModelOutput(LLMError):
    """The model kept returning output that does not match the schema."""

    def __init__(self, attempts: int) -> None:
        self.attempts = attempts
        super().__init__(f"Model output did not match the schema after {attempts} attempt(s)")
