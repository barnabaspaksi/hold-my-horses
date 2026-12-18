"""Offline provider for development and tests. Needs no network and no key."""

import re
from collections.abc import Iterator, Sequence

from coach.domain import Message
from coach.providers.llm.base import RunTool, ToolSpec

# "I want to learn SQL joins", "help me learn about Docker networking", "learning: Rust"
LEARN = re.compile(r"\blearn(?:ing)?\b(?:\s+about)?[\s:]+(?P<topic>[^.!?\n]{2,80})", re.IGNORECASE)


class EchoProvider:
    name = "echo"

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        last = next((m.content for m in reversed(messages) if m.role == "user"), "")
        persona_line = system.splitlines()[0] if system else ""
        reply = (
            f"[echo] {persona_line}\n"
            f"You said: {last}\n"
            "Next step: set COACH_LLM_PROVIDER=anthropic to get real coaching."
        )
        for word in reply.split(" "):
            yield word + " "

    def stream_with_tools(
        self,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        run_tool: RunTool,
    ) -> Iterator[str]:
        """Like ``stream``, plus a fake tool call: "I want to learn X" adds X to the learning graph."""
        last = next((m.content for m in reversed(messages) if m.role == "user"), "")
        names = {t["name"] for t in tools}
        match = LEARN.search(last)
        if match and "add_learning_topic" in names:
            topic = match["topic"].strip()
            result = run_tool("add_learning_topic", {"name": topic})
            if result.get("ok"):
                yield f'[echo] Added "{result["topic"]}" to your learning graph.\n'
            else:
                yield f"[echo] Could not add that topic: {result.get('error')}\n"
        yield from self.stream(system, messages)
