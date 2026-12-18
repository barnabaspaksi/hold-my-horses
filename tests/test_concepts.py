from datetime import UTC, datetime, timedelta

from coach.concepts import ConceptHistory, recommend, struggles
from coach.domain import Goal, Message


def test_concepts_change_when_the_coach_changes(coach):
    before = [pick.name for pick in coach.concepts(limit=12)]
    coach.use_pack("philosopher")
    after = [pick.name for pick in coach.concepts(limit=12)]
    assert before != after
    assert any(name in after for name in ("first principles thinking", "steelmanning", "assumptions"))
    coach.use_pack("business-coach")
    business = [pick.name for pick in coach.concepts(limit=12)]
    assert business != after
    assert any(name in business for name in ("unit economics", "jobs to be done", "customer value"))


def test_visible_concepts_follow_the_selected_coach(settings, coach):
    for name in ("roadmap.md", "concepts.md", "evolve.md", "packs.md"):
        (settings.workspace / name).write_text(f"{name} notes about recent work\n", encoding="utf-8")
    coach.planner.refresh()
    ren = [pick.name for pick in coach.concepts(limit=12)]
    coach.use_pack("philosopher")
    philosopher = coach.concepts(limit=12)
    visible = [pick.name for pick in philosopher[:6]]
    assert visible != ren[:6]
    assert sum(1 for pick in philosopher[:6] if set(pick.sources) <= {"focus area", "core concept"}) >= 2
    assert any(name in visible for name in ("first principles thinking", "assumptions", "the real question"))
    coach.use_pack("business-coach")
    business = [pick.name for pick in coach.concepts(limit=6)]
    assert business != visible
    wanted = ("customer value", "unit economics", "scope", "priorities and trade-offs")
    assert any(name in business for name in wanted)


def test_top_ten_distinct_concepts_even_on_a_fresh_start(coach):
    picks = coach.concepts(limit=12)
    names = [p.name.lower() for p in picks]
    assert len(picks) >= 10
    assert len(set(names)) == len(names)
    assert all(p.reasons for p in picks)


def test_questions_in_the_chat_rank_first(coach):
    msgs = [
        Message(role="user", content="How does dependency injection work?"),
        Message(role="user", content="I still don't understand dependency injection"),
    ]
    assert "dependency injection" in struggles(msgs)
    picks = recommend(coach.persona, None, [], msgs, {})
    assert picks[0].name.lower() == "dependency injection"
    assert "conversation" in picks[0].sources


def test_goals_feed_concepts(coach):
    goal = Goal(id=1, title="Learn SQL window functions", why="reports at work")
    picks = recommend(coach.persona, None, [goal], [], {})
    top = next(p for p in picks if "window" in p.name.lower())
    assert any("goal" in r for r in top.reasons)


def test_feedback_learned_hides_and_later_lowers(coach):
    history = ConceptHistory(coach.store)
    before = {p.name: p.score for p in coach.concepts(limit=30)}
    first, second = list(before)[:2]
    history.mark(first, "learned")
    history.mark(second, "later")
    after = {p.name: p.score for p in coach.concepts(limit=30)}
    assert first not in after
    assert after[second] < before[second]


def test_repeated_suggestions_rotate(coach):
    history = ConceptHistory(coach.store)
    top = coach.concepts()[0].name
    day = datetime.now(UTC)
    for i in range(4):
        history.suggested(top, now=day + timedelta(days=i))
    assert coach.concepts()[0].name != top
