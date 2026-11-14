r"""Live check against the local Ollama model (slow: ~20-60 s on a CPU-only laptop).

Skipped when Ollama isn't running or the configured model isn't installed.
Run only these: .\.venv\Scripts\python.exe -m pytest -m llm_live -rs
"""

import pytest

from app.agents.product_extraction import ProductExtraction, run_product_extraction
from app.core.config import Settings
from app.guardrails.grounding import quote_in_source
from app.llm.factory import make_provider
from app.observability.tracing import TracingState

pytestmark = pytest.mark.llm_live

SOURCE = (
    "Portable neck fan with 3 speeds and a 4000 mAh battery. Charges over USB-C. "
    "Weighs 260 g. Colour: white."
)


def test_live_extraction_is_valid_and_grounded() -> None:
    settings = Settings(_env_file=None, app_env="test")
    provider = make_provider(settings)
    if not provider.is_model_available():
        pytest.skip(f"Ollama not running or model {settings.active_model} not installed")
    result = run_product_extraction(
        text=SOURCE,
        provider=provider,
        tracing=TracingState(False, None),
        settings=settings,
        user_id="live-test",
        request_id=None,
    )
    assert isinstance(result.data, ProductExtraction)
    assert result.model == "llama3.2:latest"
    # Every feature that survives must be quoted from the source text.
    assert all(quote_in_source(f.quote, SOURCE) for f in result.data.features)
    assert result.evidence == [f.quote for f in result.data.features]
