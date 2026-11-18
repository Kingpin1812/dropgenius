from app.api.deps import get_research_llm_provider
from app.core.config import Settings
from app.main import create_app


def test_research_llm_timeout_default_is_longer() -> None:
    # Measured 2026-11-18 on the dev laptop (llama3.2, CPU): 5 trend topics 121.7 s,
    # 10 topics 151.7 s — over the interactive 120 s limit.
    s = Settings(_env_file=None)
    assert s.research_llm_timeout_seconds == 300
    assert s.llm_timeout_seconds == 120


def test_research_runs_use_their_own_longer_timeout_provider() -> None:
    app = create_app(Settings(_env_file=None, app_env="test"))
    assert app.state.llm_provider.client.timeout == 120
    assert app.state.research_llm_provider.client.timeout == 300
    assert app.state.research_llm_provider.model == app.state.llm_provider.model


def test_research_dependency_returns_research_provider() -> None:
    app = create_app(Settings(_env_file=None, app_env="test"))

    class _Req:
        pass

    req = _Req()
    req.app = app  # type: ignore[attr-defined]
    assert get_research_llm_provider(req) is app.state.research_llm_provider  # type: ignore[arg-type]
