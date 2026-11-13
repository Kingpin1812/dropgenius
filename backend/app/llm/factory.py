"""Build the configured model provider."""

import openai

from app.core.config import Settings
from app.llm.errors import ProviderNotSupported
from app.llm.provider import OpenAICompatibleProvider


def make_provider(
    settings: Settings,
    *,
    openai_client_class: type[openai.OpenAI],
) -> OpenAICompatibleProvider:
    """Create the provider for LLM_PROVIDER.

    `openai_client_class` is either `openai.OpenAI` or Langfuse's traced drop-in
    replacement; the provider passes Langfuse-only kwargs only to the latter.
    """
    if settings.llm_provider == "ollama":
        base_url = settings.ollama_base_url.rstrip("/") + "/v1"
        api_key = "ollama"  # required by the client, ignored by Ollama
    elif settings.llm_provider == "vllm":
        base_url = settings.vllm_base_url
        api_key = settings.vllm_api_key.get_secret_value() or "EMPTY"
    else:
        raise ProviderNotSupported(
            f"LLM_PROVIDER={settings.llm_provider} is not implemented yet; use LLM_PROVIDER=ollama"
        )
    client = openai_client_class(
        base_url=base_url,
        api_key=api_key,
        timeout=settings.llm_timeout_seconds,
        max_retries=0,  # retries are decided by the provider, never hidden in the client
    )
    return OpenAICompatibleProvider(
        name=settings.llm_provider,
        client=client,
        model=settings.active_model,
        settings=settings,
        langfuse_kwargs=openai_client_class.__module__.startswith("langfuse"),
    )
