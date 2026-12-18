"""Recommend the next concept to learn: the core of the coach.

A good next concept sits where three things meet: it shows up in the person's
real work, it moves a goal or their guiding star forward, and they do not know
it yet. Candidates come from several places, every candidate is scored on the
same features, and every pick carries plain reasons the person can check.

Sources (base weight)
- struggles in the conversation ("how does X work", "stuck on X")   1.0
- the model's reading of recent work (plan.next_topics)              0.7
- the next unit or step toward the guiding star                     0.7
- open goals                                                         0.6
- files and notes worth studying (plan.study)                        0.5
- busy, high-potential areas of the work (plan.areas)               0.45
- focus areas of the coach persona                                   0.4
- goal templates of the coach persona                                0.35

Near-duplicates merge, so the list stays distinct; at least ten picks are
returned when the sources allow it (the topic selector shows them all).

Features: work (seen in recently changed files), aim (moves a goal or the
star), struggle (asked about recently) and history (learned concepts drop out;
"not now" and repeated suggestions that were never taken fade).

History is kept locally in the settings table as JSON, so the recommender
learns from "got it" and "not now" without a schema change.
"""

import json
import re
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from coach.domain import CurriculumNode, Goal, Message, Persona, WorkPlan
from coach.store import Store

HISTORY_KEY = "concept_history"
WORD = re.compile(r"[A-Za-z][A-Za-z0-9+#.-]*[A-Za-z0-9+#]|[A-Za-z]{2,}")
STOP = {
    "the", "and", "for", "with", "that", "this", "from", "your", "into", "about", "have", "will",
    "what", "when", "then", "than", "them", "they", "their", "how", "does", "do", "is", "are",
    "work", "works", "working", "learn", "learning", "understand", "get", "better", "at", "it",
    "a", "an", "of", "to", "in", "on", "my", "our", "we", "you", "me", "i", "be", "can", "should",
    "really", "actually", "exactly", "properly", "one", "new", "more", "some", "any", "all",
}  # fmt: skip
SUFFIXES = ("ations", "ation", "ings", "ing", "ies", "ers", "ed", "er", "es", "s")
GOAL_VERBS = re.compile(
    r"^(learn|understand|master|get better at|improve( at| my)?|practice|study|ship|build|finish|read)\s+",
    re.I,
)
STRUGGLE = [
    re.compile(
        r"how (?:does|do|would|should) (?:a |an |the )?(?P<c>[^?.!\n]{3,60}?) (?:work|fit|behave)", re.I
    ),
    re.compile(r"what (?:is|are) (?:a |an |the )?(?P<c>[^?.!\n,]{3,50})\?", re.I),
    re.compile(
        r"(?:don'?t|do not|never) (?:really )?(?:get|understand|understood|know|grasp) "
        r"(?:how |what |why )?(?:a |an |the )?(?P<c>[^?.!\n,]{3,60})",
        re.I,
    ),
    re.compile(
        r"(?:confused|stuck|struggling|lost) (?:about|by|with|on|in) "
        r"(?:a |an |the )?(?P<c>[^?.!\n,]{3,60})",
        re.I,
    ),
    re.compile(r"(?:explain|teach me) (?:a |an |the )?(?P<c>[^?.!\n,]{3,60})", re.I),
]  # fmt: skip
TRAILING = re.compile(r"\b(?:here|there|again|now|today|exactly|actually|in (?:this|our|my) \w+)\s*$", re.I)


def stem(word: str) -> str:
    word = word.lower()
    for suf in SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            return word[: -len(suf)]
    return word


def terms(text: str) -> set[str]:
    return {stem(w) for w in WORD.findall(text) if w.lower() not in STOP and len(w) >= 2}


def key(name: str) -> str:
    return " ".join(sorted(terms(name))) or name.strip().lower()


def similar(a: set[str], b: set[str]) -> bool:
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= 0.6


class ConceptPick(BaseModel):
    name: str
    score: float
    reasons: list[str] = []
    evidence: list[str] = []  # files or notes where it shows up
    sources: list[str] = []
    status: str = "new"  # new | teaching | later


class Candidate(BaseModel):
    name: str
    base: float
    sources: list[str] = []
    goal: str = ""
    step: str = ""
    struggle: int = 0


def concept_from_goal(title: str) -> str:
    text = GOAL_VERBS.sub("", title.strip()).strip()
    return text[:1].upper() + text[1:] if text else title


def struggles(messages: list[Message]) -> dict[str, tuple[str, int]]:
    """Concepts the person asked about or said they are stuck on: key -> (name, count)."""
    found: dict[str, tuple[str, int]] = {}
    for m in messages:
        if m.role != "user":
            continue
        for pat in STRUGGLE:
            for hit in pat.finditer(m.content):
                name = TRAILING.sub("", hit.group("c")).strip(" '\"`")
                if len(terms(name)) == 0 or len(name) < 3:
                    continue
                k = key(name)
                prev = found.get(k)
                found[k] = (prev[0] if prev else name, (prev[1] if prev else 0) + 1)
    return found


class ConceptHistory:
    def __init__(self, store: Store) -> None:
        self.store = store

    def load(self) -> dict[str, dict]:
        raw = self.store.get_setting(HISTORY_KEY)
        try:
            return json.loads(raw) if raw else {}
        except ValueError:
            return {}

    def save(self, data: dict[str, dict]) -> None:
        self.store.set_setting(HISTORY_KEY, json.dumps(data))

    def mark(self, name: str, status: str, now: datetime | None = None) -> dict:
        """status: teaching (they want it now) | learned (got it) | later (not now)."""
        if status not in {"teaching", "learned", "later"}:
            raise ValueError(status)
        now = now or datetime.now(UTC)
        data = self.load()
        item = data.setdefault(key(name), {"name": name, "suggested": 0})
        item.update(status=status, updated_at=now.isoformat())
        self.save(data)
        return item

    def suggested(self, name: str, now: datetime | None = None) -> None:
        """Count a suggestion at most once a day, so repeated turns do not inflate it."""
        now = now or datetime.now(UTC)
        data = self.load()
        item = data.setdefault(key(name), {"name": name, "suggested": 0, "status": "new"})
        if item.get("last_suggested", "")[:10] != now.date().isoformat():
            item["suggested"] = item.get("suggested", 0) + 1
            item["last_suggested"] = now.isoformat()
            self.save(data)


def candidates(
    persona: Persona,
    plan: WorkPlan | None,
    goals: list[Goal],
    messages: list[Message],
    star_steps: list[CurriculumNode],
) -> list[Candidate]:
    out: list[Candidate] = []

    def add(name: str, base: float, source: str, **extra) -> None:
        name = name.strip().rstrip(".")
        if not name or not terms(name):
            return
        t = terms(name)
        for c in out:
            if similar(t, terms(c.name)):
                c.base = max(c.base, base)
                if source not in c.sources:
                    c.sources.append(source)
                for k, v in extra.items():
                    if v and not getattr(c, k):
                        setattr(c, k, v)
                return
        out.append(Candidate(name=name, base=base, sources=[source], **extra))

    for _, (name, count) in struggles(messages).items():
        add(name, 1.0, "conversation", struggle=count)
    for topic in (plan.next_topics if plan else []) or (
        [plan.next_concept] if plan and plan.next_concept else []
    ):
        add(topic, 0.7, "recent work")
    for node in star_steps:
        add(node.title, 0.7, "guiding star", step=node.title)
    for g in goals:
        add(concept_from_goal(g.title), 0.6, "goal", goal=g.title)
    for item in plan.study if plan else []:
        add(item.title, 0.5, "study")
    areas = sorted(plan.areas, key=lambda a: -a.potential) if plan else []
    for area in [a for a in areas if a.recent or a.high_potential][:6]:
        add(f"{area.name} in {area.project}" if area.project else area.name, 0.45, "work area")
    for area in persona.focus_areas:
        add(area, 0.4, "focus area")
    for name in persona.concepts:
        add(name, 0.3, "core concept")
    return out


def recommend(
    persona: Persona,
    plan: WorkPlan | None,
    goals: list[Goal],
    messages: list[Message],
    history: dict[str, dict],
    star_steps: list[CurriculumNode] | None = None,
    star_title: str = "",
    now: datetime | None = None,
    limit: int = 12,
) -> list[ConceptPick]:
    now = now or datetime.now(UTC)
    star_steps = star_steps or []
    recent = plan.recent_files if plan else []
    file_terms = [(f.relpath, terms(f"{f.title} {f.summary} {f.relpath}")) for f in recent]
    working = terms(plan.working_on) if plan and plan.working_on else set()
    goal_terms = [(g.title, terms(f"{g.title} {g.why}")) for g in goals]
    star_terms = terms(star_title)
    for node in star_steps:
        star_terms |= terms(node.title)

    picks: list[ConceptPick] = []
    for c in candidates(persona, plan, goals, messages, star_steps):
        t = terms(c.name)
        hist = next((h for k, h in history.items() if similar(t, set(k.split()))), None)
        status = (hist or {}).get("status", "new")
        if status == "learned":
            continue
        reasons: list[str] = []

        if c.struggle:
            reasons.append(
                f"You asked about it {c.struggle} times recently"
                if c.struggle > 1
                else "You asked about it in our conversation"
            )
        hits = [path for path, ft in file_terms if t & ft]
        work = min(1.0, len(hits) / 3) + (0.3 if t & working else 0)
        if hits:
            reasons.append(f"It shows up in {len(hits)} recently changed file{'s' if len(hits) > 1 else ''}")
        elif t & working:
            reasons.append("It is part of what you are working on now")

        linked_goal = c.goal or next((title for title, gt in goal_terms if t & gt), "")
        aim = 0.0
        if linked_goal:
            aim += 0.6
            reasons.append(f"It moves your goal \u201c{linked_goal}\u201d forward")
        if c.step or (t & star_terms):
            aim += 0.5
            reasons.append(f"It is a step toward your guiding star{' (' + c.step + ')' if c.step else ''}")
        aim = min(1.0, aim)
        if "focus area" in c.sources and not linked_goal:
            reasons.append(f"{persona.name} sees it as a core skill for your role, and no goal covers it yet")
        if "study" in c.sources and not hits:
            reasons.append("Worth studying in your own files")
        if "work area" in c.sources and not hits:
            reasons.append("A busy part of your own work right now")
        if "core concept" in c.sources and len(reasons) < 2:
            reasons.append(f"A building block {persona.name} teaches people in your role")

        score = 0.3 * c.base + 0.3 * work + 0.3 * aim + 0.35 * min(1.0, c.struggle / 2)
        if status == "teaching":
            score += 0.25
            reasons.insert(0, "You said you want to learn this now")
        if status == "later":
            updated = datetime.fromisoformat((hist or {}).get("updated_at", now.isoformat()))
            if now - updated < timedelta(days=7):
                score *= 0.3
        n = (hist or {}).get("suggested", 0)
        if status != "teaching" and n:
            score /= 1 + 0.25 * n  # suggested before and not taken up: let others through
        picks.append(
            ConceptPick(
                name=c.name, score=round(score, 3), reasons=reasons[:3] or ["A good general next step"],
                evidence=hits[:2], sources=c.sources, status=status,
            )
        )  # fmt: skip
    picks.sort(key=lambda p: -p.score)
    return prefer_coach_lens(picks, limit)


_LENS = {"focus area", "core concept"}
_VISIBLE = 6
_LENS_IN_VIEW = 3


def _coach_lens(pick: ConceptPick) -> bool:
    sources = set(pick.sources)
    return bool(sources) and sources <= _LENS


def _pinned(pick: ConceptPick) -> bool:
    return pick.status == "teaching" or "conversation" in pick.sources


def prefer_coach_lens(picks: list[ConceptPick], limit: int) -> list[ConceptPick]:
    """Keep the selected coach's own concepts in the first screen of the list.

    Recent files and shared goals can otherwise fill every visible card, so
    switching coach would leave “What should we work on?” looking the same.
    Questions from the chat and a concept the person chose to learn stay put.
    """
    ranked = list(picks)
    view = min(_VISIBLE, limit, len(ranked))
    lens = [pick for pick in ranked if _coach_lens(pick)]
    need = min(_LENS_IN_VIEW, len(lens), view)
    have = sum(1 for pick in ranked[:view] if _coach_lens(pick))
    if have < need:
        missing = [pick for pick in lens if pick not in ranked[:view]]
        for pick in missing:
            if have >= need:
                break
            slot = next(
                (
                    index
                    for index in range(view - 1, -1, -1)
                    if not _coach_lens(ranked[index]) and not _pinned(ranked[index])
                ),
                None,
            )
            if slot is None:
                break
            ranked.remove(pick)
            ranked.insert(slot, pick)
            have += 1
    return ranked[:limit]


def prompt_text(picks: list[ConceptPick], learned: list[str]) -> str:
    if not picks:
        return ""
    top = picks[0]
    lines = [
        f"Concept worth teaching next, when the moment fits: {top.name}. Why: {'; '.join(top.reasons)}.",
        "Teach one concept at a time: ask what they already know, explain it, and use their own work "
        "as an example only when that makes the concept clearer. Then ask one question they can "
        "answer in this chat.",
    ]
    if top.evidence:
        lines.append(
            "Where it shows up in their work (use only as an example): " + ", ".join(top.evidence) + "."
        )
    if len(picks) > 1:
        lines.append("Other candidates: " + ", ".join(p.name for p in picks[1:]) + ".")
    if learned:
        lines.append(
            "Concepts they already marked as learned (do not re-teach): " + ", ".join(learned[:8]) + "."
        )
    return "\n".join(lines)
