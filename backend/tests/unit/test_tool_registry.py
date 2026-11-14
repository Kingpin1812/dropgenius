from typing import Any

import pytest
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.llm.errors import AgentsDisabled
from app.tools.registry import (
    ToolBudgetExceeded,
    ToolCallBudget,
    ToolInputInvalid,
    ToolNotFound,
    ToolOutputInvalid,
    ToolPermissionDenied,
    ToolRegistry,
    ToolSpec,
)


class EchoIn(BaseModel):
    text: str = Field(max_length=50)


class EchoOut(BaseModel):
    text: str


def echo(args: EchoIn) -> EchoOut:
    return EchoOut(text=args.text)


ECHO = ToolSpec(
    name="echo",
    description="Return the input text.",
    access="read",
    input_model=EchoIn,
    output_model=EchoOut,
    func=echo,
)
PUBLISH = ToolSpec(
    name="publish_post",
    description="Pretend to publish.",
    access="write",
    input_model=EchoIn,
    output_model=EchoOut,
    func=echo,
)


def settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, app_env="test", **overrides)


@pytest.fixture
def registry() -> ToolRegistry:
    r = ToolRegistry()
    r.register(ECHO)
    r.register(PUBLISH)
    r.allow("research", ["echo", "publish_post"])
    return r


def call(r: ToolRegistry, tool: str = "echo", agent: str = "research", **kw: Any) -> BaseModel:
    return r.invoke(
        agent=agent,
        tool_name=tool,
        raw_args=kw.pop("raw_args", {"text": "hi"}),
        budget=kw.pop("budget", ToolCallBudget(10)),
        settings=kw.pop("settings", settings()),
    )


def test_allowed_read_tool_invokes_and_validates(registry: ToolRegistry) -> None:
    assert call(registry) == EchoOut(text="hi")
    assert [t.name for t in registry.tools_for("research")] == ["echo", "publish_post"]


def test_unknown_tool_raises_not_found(registry: ToolRegistry) -> None:
    with pytest.raises(ToolNotFound):
        call(registry, tool="rm_rf")


def test_tool_not_allowlisted_for_agent_denied(registry: ToolRegistry) -> None:
    with pytest.raises(ToolPermissionDenied):
        call(registry, agent="marketing")
    assert registry.tools_for("marketing") == []


def test_write_tool_denied_by_default(registry: ToolRegistry) -> None:
    with pytest.raises(ToolPermissionDenied):
        call(registry, tool="publish_post")


def test_write_tool_denied_in_dry_run_even_if_writes_enabled(registry: ToolRegistry) -> None:
    with pytest.raises(ToolPermissionDenied):
        call(registry, tool="publish_post", settings=settings(external_writes_enabled=True))


def test_write_tool_allowed_only_with_writes_on_and_dry_run_off(registry: ToolRegistry) -> None:
    s = settings(external_writes_enabled=True, dry_run=False)
    assert call(registry, tool="publish_post", settings=s) == EchoOut(text="hi")


def test_budget_exceeded_on_eleventh_call(registry: ToolRegistry) -> None:
    budget = ToolCallBudget(10)
    for _ in range(10):
        call(registry, budget=budget)
    with pytest.raises(ToolBudgetExceeded):
        call(registry, budget=budget)


def test_denied_calls_do_not_consume_budget(registry: ToolRegistry) -> None:
    budget = ToolCallBudget(1)
    with pytest.raises(ToolPermissionDenied):
        call(registry, tool="publish_post", budget=budget)
    assert call(registry, budget=budget) == EchoOut(text="hi")


def test_invalid_args_do_not_echo_values(registry: ToolRegistry) -> None:
    with pytest.raises(ToolInputInvalid) as e:
        call(registry, raw_args={"text": "SECRET" * 20})
    assert "SECRET" not in str(e.value)
    assert "text" in str(e.value)


def test_extra_args_rejected(registry: ToolRegistry) -> None:
    with pytest.raises(ToolInputInvalid):
        call(registry, raw_args={"text": "hi", "url": "http://evil"})


def test_kill_switch_blocks_tools(registry: ToolRegistry) -> None:
    with pytest.raises(AgentsDisabled):
        call(registry, settings=settings(agents_enabled=False))


def test_duplicate_and_bad_names_rejected(registry: ToolRegistry) -> None:
    with pytest.raises(ValueError, match="already registered"):
        registry.register(ECHO)
    with pytest.raises(ValueError, match="Invalid tool name"):
        ToolRegistry().register(
            ToolSpec(
                name="Bad Name!",
                description="x",
                access="read",
                input_model=EchoIn,
                output_model=EchoOut,
                func=echo,
            )
        )


def test_allow_unknown_tool_rejected(registry: ToolRegistry) -> None:
    with pytest.raises(ToolNotFound):
        registry.allow("research", ["does_not_exist"])


def test_bad_tool_output_rejected() -> None:
    r = ToolRegistry()
    r.register(
        ToolSpec(
            name="broken",
            description="returns garbage",
            access="read",
            input_model=EchoIn,
            output_model=EchoOut,
            func=lambda args: {"wrong": "SECRETVALUE"},  # type: ignore[arg-type,return-value]
        )
    )
    r.allow("research", ["broken"])
    with pytest.raises(ToolOutputInvalid) as e:
        call(r, tool="broken")
    assert "SECRETVALUE" not in str(e.value)
