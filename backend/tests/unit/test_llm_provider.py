import json
import threading
from collections.abc import Callable
from typing import Literal

# openai 3.x runs on httpx2 (its own dependency), so fakes use httpx2 to match production.
import httpx2 as httpx
import openai
import pytest
from pydantic import BaseModel

from app.core.config import Settings
from app.llm import provider as provider_module
from app.llm.errors import (
    AgentsDisabled,
    InputTooLarge,
    InvalidModelOutput,
    LLMBusy,
    ModelNotAllowed,
    ModelNotFound,
    ProviderNotSupported,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.llm.factory import make_provider
from app.llm.provider import OpenAICompatibleProvider
from app.llm.types import ChatMessage

Handler = Callable[[httpx.Request], httpx.Response]


class Answer(BaseModel):
    product: str
    confidence: Literal["low", "medium", "high"]


def chat_response(
    content: str | None, prompt_tokens: int = 10, completion_tokens: int = 5
) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 0,
            "model": "llama3.2:latest",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        },
    )


def make_settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, app_env="test", **overrides)  # type: ignore[arg-type]


def provider(
    handler: Handler, settings: Settings | None = None, model: str = "llama3.2:latest"
) -> OpenAICompatibleProvider:
    client = openai.OpenAI(
        base_url="http://fake/v1",
        api_key="x",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        max_retries=0,
    )
    return OpenAICompatibleProvider(
        name="ollama",
        client=client,
        model=model,
        settings=settings or make_settings(),
        langfuse_kwargs=False,
    )


def ask(p: OpenAICompatibleProvider, content: str = "hi"):  # type: ignore[no-untyped-def]
    return p.generate_structured(
        messages=[ChatMessage(role="user", content=content)],
        output_model=Answer,
        generation_name="test",
    )


def never_called(request: httpx.Request) -> httpx.Response:
    pytest.fail("network was called")


def test_structured_output_validated_and_request_shape() -> None:
    seen: dict[str, object] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.content))
        return chat_response('{"product":"Fan","confidence":"high"}')

    result = ask(provider(handler))
    assert result.data == Answer(product="Fan", confidence="high")
    assert result.attempts == 1
    assert result.usage.prompt_tokens == 10
    assert result.usage.completion_tokens == 5
    assert result.model == "llama3.2:latest"
    assert seen["model"] == "llama3.2:latest"
    assert seen["max_tokens"] == 1024
    assert seen["temperature"] == 0.0
    rf = seen["response_format"]
    assert isinstance(rf, dict)
    assert rf["type"] == "json_schema"
    assert rf["json_schema"]["schema"]["required"] == ["product", "confidence"]
    assert "name" not in seen and "metadata" not in seen  # plain client: no Langfuse kwargs


def test_invalid_then_valid_output_retries_once() -> None:
    replies = iter(["not json", '{"product":"Fan","confidence":"low"}'])
    bodies: list[dict[str, object]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(req.content))
        return chat_response(next(replies))

    result = ask(provider(handler))
    assert result.attempts == 2
    repair = bodies[1]["messages"]
    assert isinstance(repair, list)
    assert repair[-1]["role"] == "user"
    assert "did not match the required JSON schema" in repair[-1]["content"]


def test_empty_content_counts_as_invalid() -> None:
    replies = iter([None, '{"product":"Fan","confidence":"low"}'])
    assert ask(provider(lambda r: chat_response(next(replies)))).attempts == 2


def test_invalid_output_twice_raises_invalid_model_output() -> None:
    p = provider(lambda r: chat_response('{"product": 5, "confidence": "certain"}'))
    with pytest.raises(InvalidModelOutput) as e:
        ask(p)
    assert e.value.attempts == 2
    assert "certain" not in str(e.value)


def test_connection_error_maps_to_provider_unavailable() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(ProviderUnavailable):
        ask(provider(handler))


def test_timeout_maps_to_provider_timeout() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(ProviderTimeout):
        ask(provider(handler))


def test_unknown_model_404_maps_to_model_not_found() -> None:
    p = provider(lambda r: httpx.Response(404, json={"error": {"message": "model 'x' not found"}}))
    with pytest.raises(ModelNotFound):
        ask(p)


def test_server_error_maps_to_provider_unavailable_without_body() -> None:
    p = provider(lambda r: httpx.Response(500, json={"error": {"message": "SECRET internals"}}))
    with pytest.raises(ProviderUnavailable) as e:
        ask(p)
    assert "SECRET" not in str(e.value)


def test_kill_switch_blocks_calls() -> None:
    with pytest.raises(AgentsDisabled):
        ask(provider(never_called, make_settings(agents_enabled=False)))


def test_model_not_in_allowlist_refused() -> None:
    with pytest.raises(ModelNotAllowed):
        ask(provider(never_called, model="not-allowed:1b"))


def test_input_too_large_refused_before_network() -> None:
    with pytest.raises(InputTooLarge):
        ask(provider(never_called, make_settings(llm_max_input_chars=500)), "x" * 600)


def test_concurrency_cap_raises_busy() -> None:
    entered, release = threading.Event(), threading.Event()

    def slow(req: httpx.Request) -> httpx.Response:
        entered.set()
        release.wait(5)
        return chat_response('{"product":"Fan","confidence":"low"}')

    p = provider(slow)
    t = threading.Thread(target=ask, args=(p,))
    t.start()
    try:
        assert entered.wait(5)
        with pytest.raises(LLMBusy):
            ask(p)
    finally:
        release.set()
        t.join(5)


def test_semaphore_released_after_error() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    p = provider(handler)
    for _ in range(3):  # would raise LLMBusy if the slot leaked
        with pytest.raises(ProviderUnavailable):
            ask(p)


def test_factory_gemini_not_supported() -> None:
    s = make_settings(llm_provider="gemini")
    with pytest.raises(ProviderNotSupported):
        make_provider(s)


def test_factory_ollama_base_url_has_v1() -> None:
    p = make_provider(make_settings())
    assert isinstance(p, OpenAICompatibleProvider)
    assert str(p.client.base_url) == "http://127.0.0.1:11434/v1/"
    assert p.model == "llama3.2:latest"
    assert p.name == "ollama"


def test_factory_vllm_uses_configured_url_and_model() -> None:
    s = make_settings(
        llm_provider="vllm", vllm_base_url="http://gpu:8000/v1", vllm_model="llama3.1:latest"
    )
    p = make_provider(s)
    assert isinstance(p, OpenAICompatibleProvider)
    assert str(p.client.base_url) == "http://gpu:8000/v1/"
    assert p.model == "llama3.1:latest"


def test_semaphore_is_module_level() -> None:
    # Two providers built from the same settings share one concurrency cap.
    assert provider_module.get_semaphore(1) is provider_module.get_semaphore(1)


def test_factory_passes_langfuse_kwargs_only_when_tracing() -> None:
    assert make_provider(make_settings())._langfuse_kwargs is False
    assert make_provider(make_settings(), tracing_enabled=True)._langfuse_kwargs is True


def test_langfuse_kwargs_sent_when_tracing() -> None:
    seen: dict[str, object] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.content))
        return chat_response('{"product":"Fan","confidence":"high"}')

    p = provider(handler)
    p._langfuse_kwargs = True
    # With tracing on, langfuse's wrapper strips name/metadata before the HTTP call;
    # without the wrapper installed they would be rejected by the OpenAI client, so
    # here we only check the provider forwards them to `create`.
    calls: list[dict[str, object]] = []
    real_create = p.client.chat.completions.create

    def spy(**kwargs: object) -> object:
        calls.append(dict(kwargs))
        kwargs.pop("name", None)
        kwargs.pop("metadata", None)
        return real_create(**kwargs)  # type: ignore[call-overload]

    p.client.chat.completions.create = spy  # type: ignore[method-assign]
    p.generate_structured(
        messages=[ChatMessage(role="user", content="hi")],
        output_model=Answer,
        generation_name="extract-product",
        metadata={"prompt_version": "1"},
    )
    assert calls[0]["name"] == "extract-product"
    assert calls[0]["metadata"] == {"prompt_version": "1"}


def test_is_model_available_reads_model_list() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path.endswith("/models")
        return httpx.Response(
            200,
            json={
                "object": "list",
                "data": [
                    {"id": "llama3.2:latest", "object": "model", "created": 0, "owned_by": "x"}
                ],
            },
        )

    assert provider(handler).is_model_available() is True
    assert provider(handler, model="qwen3:latest").is_model_available() is False


def test_is_model_available_false_when_unreachable() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    assert provider(handler).is_model_available() is False


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(
            200, text="<html>not an AI server</html>", headers={"content-type": "text/html"}
        ),
        httpx.Response(200, text="{not json", headers={"content-type": "application/json"}),
        httpx.Response(
            200,
            json={
                "id": "x",
                "object": "chat.completion",
                "created": 0,
                "model": "m",
                "choices": [{"index": 0, "message": None, "finish_reason": "stop"}],
            },
        ),
    ],
    ids=["html-page", "broken-json", "null-message"],
)
def test_malformed_200_maps_to_provider_unavailable(response: httpx.Response) -> None:
    # e.g. OLLAMA_BASE_URL pointing at some other local web server: never a raw 500.
    with pytest.raises(ProviderUnavailable):
        ask(provider(lambda r: response))
