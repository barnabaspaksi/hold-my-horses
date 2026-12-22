"""Claude via the official Anthropic SDK. Install with `uv sync --extra anthropic`.

Settings (env):
  COACH_ANTHROPIC_MODEL   default claude-opus-5-5
  COACH_ANTHROPIC_EFFORT  low | medium | high | xhigh | max (default medium)
  Credentials: `ant auth login`, or ANTHROPIC_API_KEY.
"""

import os
from collections.abc import Iterator, Sequence

import anthropic

from coach.credentials import get_api_key
from coach.domain import Message


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str | None = None, effort: str | None = None) -> None:
        self.model = model or os.getenv("COACH_ANTHROPIC_MODEL", "claude-opus-5-5")
        self.effort = effort or os.getenv("COACH_ANTHROPIC_EFFORT", "medium")
        api_key = os.getenv("ANTHROPIC_API_KEY") or get_api_key("anthropic")
        self.client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        with self.client.beta.messages.stream(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=[{"role": m.role, "content": m.content} for m in messages],
            output_config={"effort": self.effort},
            # On a policy decline, the API retries on a suitable fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            yield from stream.text_stream
            final = stream.get_final_message()
        if final.stop_reason == "refusal":
            yield "\n\n(The model declined to answer this one. Try rephrasing.)"
