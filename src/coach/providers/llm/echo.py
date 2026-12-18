"""Offline provider for development and tests. Needs no network and no key."""

from collections.abc import Iterator, Sequence

from coach.domain import Message


class EchoProvider:
    name = "echo"

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        last = next((m.content for m in reversed(messages) if m.role == "user"), "")
        persona_line = system.splitlines()[0] if system else ""
        reply = (
            f"[echo] {persona_line}\n"
            f"You said: {last}\n"
            "Next step: put DEEPSEEK_API_KEY in .env (or pick another LLM provider) to get real coaching."
        )
        for word in reply.split(" "):
            yield word + " "
