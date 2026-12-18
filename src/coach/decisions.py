"""Save decisions from the chat as markdown notes in the passed folder."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

from pydantic import BaseModel

from coach.config import Settings
from coach.store import Store
from coach.vault_notes import notes_root, write_note

KEY = "decisions"
_EXPLICIT = [
    re.compile(r"^\s*decision\s*:\s*(?P<d>.+)$", re.I | re.M),
    re.compile(r"\bI decide(?:d)? (?:to |that )?(?P<d>[^.!\n]{4,180})", re.I),
    re.compile(r"\b(?:let's|lets|I'll|I will) go with (?P<d>[^.!\n]{3,180})", re.I),
    re.compile(r"\bmy decision is (?:to )?(?P<d>[^.!\n]{4,180})", re.I),
]
# The usual closing line starts with "Tell me whether to start with…". That is
# a next step, not a decision, so an answer is saved only when the coach asked
# a real question or used decide / which / choose.
_ASKS = re.compile(r"\b(decide|decision|choose|which|go with)\b|\?", re.I)
_CLOSING = re.compile(
    r"tell me whether to start with|tell me what you already know|tell me the next decision|"
    r"tell me what you want to decide",
    re.I,
)


class Decision(BaseModel):
    text: str
    asked: str = ""
    coach: str = ""
    note: str = ""
    created_at: datetime


class DecisionLog:
    def __init__(self, store: Store, settings: Settings) -> None:
        self.store = store
        self.settings = settings

    def recent(self, limit: int = 5) -> list[Decision]:
        return self._load()[-limit:]

    def prompt_text(self) -> str:
        items = self.recent()
        if not items:
            return ""
        lines = ["Recent decisions saved from this chat:"]
        lines.extend(f"- {item.text}" for item in items)
        return "\n".join(lines)

    def capture(self, text: str, previous: str, coach: str) -> Decision | None:
        chosen = _explicit(text) or _answer(text, previous)
        if not chosen:
            return None
        asked = _next_step(previous)
        decision = Decision(text=chosen, asked=asked, coach=coach, created_at=datetime.now(UTC))
        root = notes_root(self.settings)
        if root is not None:
            path = write_note(
                root,
                f"coach-decision-{decision.created_at.date().isoformat()}-{chosen}",
                _markdown(decision),
            )
            if path is not None:
                decision.note = path.name
        items = self._load()
        items.append(decision)
        self.store.set_setting(KEY, json.dumps([item.model_dump(mode="json") for item in items[-40:]]))
        return decision

    def _load(self) -> list[Decision]:
        raw = self.store.get_setting(KEY)
        if not raw:
            return []
        return [Decision(**item) for item in json.loads(raw)]


def _explicit(text: str) -> str:
    for pattern in _EXPLICIT:
        match = pattern.search(text)
        if match:
            return " ".join(match.group("d").split()).strip(" .")
    return ""


def _answer(text: str, previous: str) -> str:
    asked = _next_step(previous)
    statement = " ".join(text.split()).strip()
    if not asked or _CLOSING.search(asked) or not _ASKS.search(asked):
        return ""
    if not statement or statement.endswith("?") or len(statement) < 3:
        return ""
    if _explicit(text):
        return ""
    return statement[:240]


def _next_step(previous: str) -> str:
    for line in reversed((previous or "").splitlines()):
        if line.strip().lower().startswith("next step:"):
            return line.split(":", 1)[1].strip()
    return ""


def _markdown(decision: Decision) -> str:
    asked = f"\n- Asked: {decision.asked}" if decision.asked else ""
    coach = f"\n- Coach: {decision.coach}" if decision.coach else ""
    return (
        f"# Decision\n\n"
        f"- When: {decision.created_at.date().isoformat()}{coach}{asked}\n\n"
        f"{decision.text}\n"
    )
