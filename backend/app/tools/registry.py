"""Typed tool registry with per-agent allowlists, write gating, and a call budget.

Agents never call arbitrary URLs or code: they may only invoke registered tools,
with arguments that validate against the tool's input model (FREE_APIS §4).
Error messages name fields, never the values passed in.
"""

import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.llm.errors import AgentsDisabled

I = TypeVar("I", bound=BaseModel)  # noqa: E741 - conventional name for the input type
O = TypeVar("O", bound=BaseModel)  # noqa: E741 - conventional name for the output type

ToolAccess = Literal["read", "write"]
_NAME = re.compile(r"^[a-z][a-z0-9_]{2,63}$")


class ToolError(Exception):
    pass


class ToolNotFound(ToolError):
    pass


class ToolPermissionDenied(ToolError):
    pass


class ToolBudgetExceeded(ToolError):
    pass


class ToolInputInvalid(ToolError):
    pass


class ToolOutputInvalid(ToolError):
    pass


@dataclass(frozen=True)
class ToolSpec(Generic[I, O]):
    name: str
    description: str
    access: ToolAccess
    input_model: type[I]
    output_model: type[O]
    func: Callable[[I], O]


class ToolCallBudget:
    """At most `max_calls` tool invocations per agent run."""

    def __init__(self, max_calls: int) -> None:
        self._remaining = max_calls
        self._max = max_calls
        self._lock = threading.Lock()

    def consume(self) -> None:
        with self._lock:
            if self._remaining <= 0:
                raise ToolBudgetExceeded(f"Tool call budget of {self._max} exhausted")
            self._remaining -= 1


def _describe(errors: ValidationError) -> str:
    """Field locations and messages only — never the offending values."""
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or '(root)'}: {e['msg']}"
        for e in errors.errors(include_input=False, include_url=False)
    )


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec[Any, Any]] = {}
        self._allowed: dict[str, list[str]] = {}

    def register(self, spec: ToolSpec[Any, Any]) -> None:
        if not _NAME.fullmatch(spec.name):
            raise ValueError(f"Invalid tool name {spec.name!r}")
        if spec.name in self._tools:
            raise ValueError(f"Tool {spec.name!r} is already registered")
        self._tools[spec.name] = spec

    def allow(self, agent: str, tool_names: list[str]) -> None:
        unknown = [n for n in tool_names if n not in self._tools]
        if unknown:
            raise ToolNotFound(f"Unknown tool(s): {', '.join(unknown)}")
        self._allowed[agent] = list(tool_names)

    def tools_for(self, agent: str) -> list[ToolSpec[Any, Any]]:
        return [self._tools[n] for n in self._allowed.get(agent, [])]

    def invoke(
        self,
        *,
        agent: str,
        tool_name: str,
        raw_args: dict[str, Any],
        budget: ToolCallBudget,
        settings: Settings,
    ) -> BaseModel:
        if not settings.agents_enabled:
            raise AgentsDisabled("AI features are disabled (AGENTS_ENABLED=false)")
        spec = self._tools.get(tool_name)
        if spec is None:
            raise ToolNotFound(f"Unknown tool {tool_name!r}")
        if tool_name not in self._allowed.get(agent, []):
            raise ToolPermissionDenied(f"Agent {agent!r} may not use tool {tool_name!r}")
        if spec.access == "write" and not (
            settings.external_writes_enabled and not settings.dry_run
        ):
            raise ToolPermissionDenied(
                f"Tool {tool_name!r} writes externally; requires EXTERNAL_WRITES_ENABLED=true "
                "and DRY_RUN=false"
            )
        budget.consume()

        unexpected = sorted(set(raw_args) - set(spec.input_model.model_fields))
        if unexpected:
            raise ToolInputInvalid(
                f"Invalid arguments for {tool_name!r}: unexpected {', '.join(unexpected)}"
            )
        try:
            args = spec.input_model.model_validate(raw_args)
        except ValidationError as exc:
            raise ToolInputInvalid(
                f"Invalid arguments for {tool_name!r}: {_describe(exc)}"
            ) from None

        result = spec.func(args)
        try:
            output: BaseModel = spec.output_model.model_validate(result, from_attributes=True)
        except ValidationError as exc:
            raise ToolOutputInvalid(
                f"Invalid output from {tool_name!r}: {_describe(exc)}"
            ) from None
        return output
