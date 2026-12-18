"""Scheduled check-ins and the basic progress numbers shown in the chat."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel

from coach.config import Settings
from coach.domain import CheckIn, Goal, GoalStatus
from coach.store import Store
from coach.vault_notes import notes_root, write_note

_CHECKIN = re.compile(r"^\s*(?:check-?in|progress)\s*:\s*(.+)$", re.I | re.M)
_RATING = re.compile(r"\b(?:rating|rated|rate it)\s*([1-5])\b", re.I)
_ASKED = re.compile(r"\b(check-?in|progress|what moved|how (?:is|did) .+ goal)\b", re.I)
_BARE_RATING = re.compile(r"^\s*([1-5])\s*$")


class GoalProgress(BaseModel):
    goal_id: int
    title: str
    streak: int = 0
    checkins: int = 0
    last_rating: int | None = None
    trend: str = "none"  # up | down | steady | none
    last_checkin: str = ""
    due: bool = False
    evidence: str = ""


class ProgressView(BaseModel):
    coaching_streak: int = 0
    checkin_streak: int = 0
    goals_done: int = 0
    goals_active: int = 0
    checkins: int = 0
    average_rating: float | None = None
    trend: str = "none"
    due: list[GoalProgress] = []
    goals: list[GoalProgress] = []


class Progress:
    def __init__(self, store: Store, settings: Settings) -> None:
        self.store = store
        self.settings = settings

    def view(self, now: datetime | None = None) -> ProgressView:
        now = now or datetime.now(UTC)
        goals = [self._goal_progress(goal, now) for goal in self.store.goals() if goal.id is not None]
        rated = sorted(
            (
                checkin
                for goal in self.store.goals()
                if goal.id is not None
                for checkin in self.store.checkins(goal.id)
                if checkin.self_rating
            ),
            key=lambda item: item.created_at,
        )
        ratings = [item.self_rating for item in rated if item.self_rating]
        return ProgressView(
            coaching_streak=_day_streak(self._coaching_days(), now.date()),
            checkin_streak=_day_streak(self._checkin_days(), now.date()),
            goals_done=sum(1 for goal in self.store.goals() if goal.status == GoalStatus.done),
            goals_active=sum(1 for goal in self.store.goals() if goal.status == GoalStatus.active),
            checkins=sum(item.checkins for item in goals),
            average_rating=round(sum(ratings) / len(ratings), 1) if ratings else None,
            trend=_trend(ratings),
            due=[item for item in goals if item.due],
            goals=goals,
        )

    def prompt_text(self, now: datetime | None = None) -> str:
        view = self.view(now)
        lines = [
            "Progress so far: "
            f"coaching streak {view.coaching_streak} day(s), "
            f"check-in streak {view.checkin_streak} day(s), "
            f"{view.goals_done} goal(s) done, {view.checkins} check-in(s)."
        ]
        if view.average_rating is not None:
            lines.append(f"Average self-rating {view.average_rating} ({view.trend}).")
        if view.due:
            names = ", ".join(item.title for item in view.due[:3])
            lines.append(
                "Check-in due for: "
                + names
                + ". Ask what moved on that goal and ask for a rating from 1 to 5. "
                "They can answer in this chat."
            )
        return "\n".join(lines)

    def capture_from_chat(self, text: str, previous: str) -> CheckIn | None:
        """Save a check-in the person wrote in the chat, and a note in the passed folder."""
        note, rating = _chat_checkin(text, previous)
        if not note and rating is None:
            return None
        goal = self._target_goal(text)
        if goal is None or goal.id is None:
            return None
        return self.record(CheckIn(goal_id=goal.id, note=note or text.strip(), self_rating=rating))

    def record(self, checkin: CheckIn) -> CheckIn:
        saved = self.store.add_checkin(checkin)
        goal = next((item for item in self.store.goals() if item.id == saved.goal_id), None)
        title = goal.title if goal else f"goal {saved.goal_id}"
        root = notes_root(self.settings)
        if root is not None:
            rating = f"\n- Rating: {saved.self_rating}/5" if saved.self_rating else ""
            write_note(
                root,
                f"coach-progress-{saved.created_at.date().isoformat()}-{title}",
                f"# Progress: {title}\n\n"
                f"- When: {saved.created_at.date().isoformat()}{rating}\n\n"
                f"{saved.note.strip()}\n",
            )
        return saved

    def _goal_progress(self, goal: Goal, now: datetime) -> GoalProgress:
        checkins = self.store.checkins(goal.id or 0)
        ratings = [item.self_rating for item in checkins if item.self_rating]
        last = checkins[-1] if checkins else None
        days = {item.created_at.date() for item in checkins}
        return GoalProgress(
            goal_id=goal.id or 0,
            title=goal.title,
            streak=_day_streak(days, now.date()),
            checkins=len(checkins),
            last_rating=ratings[-1] if ratings else None,
            trend=_trend(ratings),
            last_checkin=last.created_at.date().isoformat() if last else "",
            due=goal.status == GoalStatus.active and _due(goal, last, now, self.settings.checkin_days),
            evidence=last.note if last else "",
        )

    def _target_goal(self, text: str) -> Goal | None:
        active = self.store.goals(GoalStatus.active)
        lowered = text.lower()
        named = [goal for goal in active if goal.title.lower() in lowered]
        if len(named) == 1:
            return named[0]
        due = [goal for goal in active if self._goal_progress(goal, datetime.now(UTC)).due]
        if len(due) == 1:
            return due[0]
        if len(active) == 1:
            return active[0]
        return None

    def _coaching_days(self) -> set[date]:
        rows = self.store.conn.execute(
            "SELECT created_at FROM usage_events WHERE kind = 'turn'"
        ).fetchall()
        return {datetime.fromisoformat(row["created_at"]).date() for row in rows}

    def _checkin_days(self) -> set[date]:
        days: set[date] = set()
        for goal in self.store.goals():
            if goal.id is None:
                continue
            days.update(item.created_at.date() for item in self.store.checkins(goal.id))
        return days


def _due(goal: Goal, last: CheckIn | None, now: datetime, days: int) -> bool:
    anchor = last.created_at if last else goal.created_at
    return _aware(now) - _aware(anchor) >= timedelta(days=max(1, days))


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _day_streak(days: set[date], today: date) -> int:
    if not days:
        return 0
    cursor = today if today in days else today - timedelta(days=1)
    if cursor not in days:
        return 0
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def _trend(ratings: list[int]) -> str:
    if len(ratings) < 2:
        return "none"
    if ratings[-1] > ratings[-2]:
        return "up"
    if ratings[-1] < ratings[-2]:
        return "down"
    return "steady"


def _chat_checkin(text: str, previous: str) -> tuple[str, int | None]:
    rating_match = _RATING.search(text)
    bare = _BARE_RATING.match(text)
    if rating_match:
        rating = int(rating_match.group(1))
    elif bare:
        rating = int(bare.group(1))
    else:
        rating = None
    marked = _CHECKIN.search(text)
    if marked:
        return marked.group(1).strip(), rating
    asked = _ASKED.search(previous or "")
    statement = text.strip() and not text.strip().endswith("?")
    if asked and statement and (rating is not None or len(text.split()) >= 4):
        return text.strip(), rating
    return "", None
