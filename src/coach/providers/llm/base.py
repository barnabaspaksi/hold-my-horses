from collections.abc import Callable, Iterator, Sequence
from typing import Any, Protocol, runtime_checkable

from coach.domain import Message

# A tool definition in JSON Schema form: {"name", "description", "input_schema"}.
ToolSpec = dict[str, Any]
# Runs one tool call and returns a JSON-serialisable result. Must not raise on bad input:
# return {"ok": False, "error": "..."} instead, so the model can correct itself.
RunTool = Callable[[str, dict[str, Any]], dict[str, Any]]


@runtime_checkable
class LLMProvider(Protocol):
    """Streams a reply. Implementations read their own settings from COACH_<NAME>_* env vars."""

    name: str

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        """Yield text chunks of the assistant reply as soon as they arrive."""
        ...


@runtime_checkable
class ToolUsingLLMProvider(LLMProvider, Protocol):
    """Optional extra: a provider that can call tools while it replies.

    The provider owns the tool loop (it is API-specific): it streams text, runs each tool
    call through ``run_tool``, sends the results back, and repeats until the model is done.
    Providers without this method still work; the coach then replies without tools.
    """

    def stream_with_tools(
        self,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        run_tool: RunTool,
    ) -> Iterator[str]: ...
