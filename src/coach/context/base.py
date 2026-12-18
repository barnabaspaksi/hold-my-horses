from typing import Protocol, runtime_checkable

from coach.domain import Snippet


@runtime_checkable
class ContextSource(Protocol):
    """Read-only access to the user's own material (docs, code, notes, chats)."""

    name: str

    def search(self, query: str, limit: int = 5) -> list[Snippet]: ...
