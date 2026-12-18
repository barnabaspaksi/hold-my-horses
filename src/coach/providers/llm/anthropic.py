"""Claude via the official Anthropic SDK. Install with `uv sync --extra anthropic`.

Settings (env):
  COACH_ANTHROPIC_MODEL   default claude-opus-5-5
  COACH_ANTHROPIC_EFFORT  low | medium | high | xhigh | max (default medium)
  Credentials: `ant auth login`, or ANTHROPIC_API_KEY.
"""

import json
import os
from collections.abc import Iterator, Sequence
from typing import Any

import anthropic

from coach.domain import Message
from coach.providers.llm.base import RunTool, ToolSpec

MAX_TOOL_ROUNDS = 6
REFUSAL_NOTE = "\n\n(The model declined to answer this one. Try rephrasing.)"


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str | None = None, effort: str | None = None) -> None:
        self.model = model or os.getenv("COACH_ANTHROPIC_MODEL", "claude-opus-5-5")
        self.effort = effort or os.getenv("COACH_ANTHROPIC_EFFORT", "medium")
        self.client = anthropic.Anthropic()

    def _stream(self, system: str, messages: list[dict[str, Any]], **extra: Any):
        return self.client.beta.messages.stream(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=messages,
            output_config={"effort": self.effort},
            # On a policy decline, the API retries on a suitable fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            **extra,
        )

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        with self._stream(system, [{"role": m.role, "content": m.content} for m in messages]) as stream:
            yield from stream.text_stream
            final = stream.get_final_message()
        if final.stop_reason == "refusal":
            yield REFUSAL_NOTE

    def stream_with_tools(
        self,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        run_tool: RunTool,
    ) -> Iterator[str]:
        """Manual tool loop: stream each round's text, run the tool calls, send results back."""
        # Inputs stream as generated; run_tool validates every input, so a broken one
        # becomes an error result the model can fix, never a crash.
        api_tools = [{**t, "eager_input_streaming": True} for t in tools]
        history: list[dict[str, Any]] = [{"role": m.role, "content": m.content} for m in messages]
        wrote_text = False
        for _ in range(MAX_TOOL_ROUNDS):
            try:
                with self._stream(system, history, tools=api_tools) as stream:
                    for i, chunk in enumerate(stream.text_stream):
                        if i == 0 and wrote_text:
                            yield "\n\n"
                        wrote_text = True
                        yield chunk
                    final = stream.get_final_message()
            except ValueError:  # tool input JSON the SDK could not parse at all
                yield "\n\n(Something went wrong while using a tool. Please ask again.)"
                return
            if final.stop_reason == "refusal":
                yield REFUSAL_NOTE
                return
            calls = [b for b in final.content if b.type == "tool_use"]
            if final.stop_reason == "max_tokens" and calls:
                yield "\n\n(The reply was cut off before a tool call finished. Please ask again.)"
                return
            if final.stop_reason != "tool_use" or not calls:
                return
            history.append({"role": "assistant", "content": final.content})
            results = []
            for call in calls:
                args = call.input if isinstance(call.input, dict) else {}
                result = run_tool(call.name, args)
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": json.dumps(result),
                        "is_error": not result.get("ok", False),
                    }
                )
            history.append({"role": "user", "content": results})
        yield "\n\n(I stopped after several tool steps. Tell me if you want me to continue.)"
