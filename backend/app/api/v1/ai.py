"""/api/v1/ai — AI features (Phase 2: product extraction) and AI status."""

from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Request

from app.agents.product_extraction import ProductExtraction, run_product_extraction
from app.api.deps import get_llm_provider, require_roles
from app.llm.errors import (
    AgentsDisabled,
    InputTooLarge,
    InvalidModelOutput,
    LLMBusy,
    LLMError,
    ModelNotAllowed,
    ModelNotFound,
    ProviderNotSupported,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.llm.provider import LLMProvider
from app.models import User
from app.schemas.ai import AgentResult, AIStatus, ExtractProductRequest

router = APIRouter(prefix="/ai", tags=["ai"])

Operator = Annotated[User, Depends(require_roles("admin", "operator"))]
Admin = Annotated[User, Depends(require_roles("admin"))]
Provider = Annotated[LLMProvider, Depends(get_llm_provider)]


def raise_llm_http(exc: LLMError, model: str) -> NoReturn:
    """Translate model errors into clear, actionable HTTP responses (no internals)."""
    if isinstance(exc, AgentsDisabled):
        raise HTTPException(503, "AI features are disabled (AGENTS_ENABLED=false)") from None
    if isinstance(exc, LLMBusy):
        raise HTTPException(
            429,
            "The AI model is busy with another request. Try again shortly.",
            headers={"Retry-After": "5"},
        ) from None
    if isinstance(exc, ProviderTimeout):
        raise HTTPException(504, "The AI model took too long to answer.") from None
    if isinstance(exc, ModelNotFound):
        raise HTTPException(
            503, f"Model '{model}' is not installed. Run: ollama pull {model}"
        ) from None
    if isinstance(exc, ProviderUnavailable):
        raise HTTPException(
            503, "The AI model is not reachable. Is Ollama running? (ollama serve)"
        ) from None
    if isinstance(exc, InvalidModelOutput):
        raise HTTPException(502, "The AI model returned an invalid response.") from None
    if isinstance(exc, InputTooLarge):
        raise HTTPException(422, "The text is too long for the AI model.") from None
    if isinstance(exc, (ModelNotAllowed, ProviderNotSupported)):
        raise HTTPException(503, str(exc)) from None
    raise HTTPException(500, "Unexpected AI error.") from None


@router.post("/extract-product")
def extract_product(
    body: ExtractProductRequest, request: Request, user: Operator, provider: Provider
) -> AgentResult[ProductExtraction]:
    """Extract a product candidate (name, category, quoted features) from pasted text.

    Reads only the text you send; saves nothing. Can take 20-60 s on a CPU-only laptop.
    """
    try:
        return run_product_extraction(
            text=body.text,
            provider=provider,
            tracing=request.app.state.tracing,
            settings=request.app.state.settings,
            user_id=str(user.id),
            request_id=getattr(request.state, "request_id", None),
        )
    except LLMError as exc:
        raise_llm_http(exc, provider.model)


@router.get("/status")
def ai_status(request: Request, user: Admin, provider: Provider) -> AIStatus:
    settings = request.app.state.settings
    return AIStatus(
        provider=settings.llm_provider,
        model=settings.active_model,
        model_available=provider.is_model_available(),
        tracing="langfuse" if request.app.state.tracing.enabled else "off",
        agents_enabled=settings.agents_enabled,
    )
