from collections.abc import Iterator, Sequence
from typing import Protocol, runtime_checkable

from coach.domain import Message


@runtime_checkable
class LLMProvider(Protocol):
    """Streams a reply. Implementations read their own settings from COACH_<NAME>_* env vars."""

    name: str

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        """Yield text chunks of the assistant reply as soon as they arrive."""
        ...
