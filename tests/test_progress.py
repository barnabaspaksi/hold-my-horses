from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from coach.domain import CheckIn, Goal, Message
from coach.progress import _day_streak
from coach.vault_notes import notes_root, write_note
from coach.web.app import create_app


def test_new_goal_is_not_due_until_the_schedule(coach):
    goal = coach.store.add_goal(Goal(title="Learn SQL"))
    view = coach.progress.view()
    assert view.due == []
    assert view.goals_active == 1
    coach.store.conn.execute(
        "UPDATE goals SET created_at = ? WHERE id = ?",
        ((datetime.now(UTC) - timedelta(days=8)).isoformat(), goal.id),
    )
    coach.store.conn.commit()
    due = coach.progress.view().due
    assert [item.title for item in due] == ["Learn SQL"]
    assert "Check-in due" in coach.progress.prompt_text()


def test_streak_counts_today_or_yesterday():
    today = datetime.now(UTC).date()
    assert _day_streak({today, today - timedelta(days=1)}, today) == 2
    assert _day_streak({today - timedelta(days=1)}, today) == 1
    assert _day_streak({today - timedelta(days=2)}, today) == 0
    assert _day_streak(set(), today) == 0


def test_checkin_writes_a_progress_note_and_metrics(coach, settings):
    goal = coach.store.add_goal(Goal(title="Learn SQL"))
    coach.progress.record(CheckIn(goal_id=goal.id, note="Finished the joins exercise", self_rating=2))
    coach.progress.record(CheckIn(goal_id=goal.id, note="Wrote the window query", self_rating=4))
    view = coach.progress.view()
    assert view.checkins == 2
    assert view.average_rating == 3.0
    assert view.trend == "up"
    assert view.checkin_streak == 1
    assert view.goals[0].evidence == "Wrote the window query"
    notes = list(Path(settings.notes).glob("coach-progress-*.md"))
    assert len(notes) == 2
    assert "Finished the joins exercise" in notes[0].read_text(encoding="utf-8") or any(
        "Finished the joins exercise" in path.read_text(encoding="utf-8") for path in notes
    )
    assert all(path.parent == Path(settings.notes).resolve() for path in notes)


def test_chat_checkin_is_saved(coach, settings):
    coach.store.add_goal(Goal(title="Learn SQL"))
    list(coach.reply("check-in: the joins exercise is done. rating 4"))
    saved = coach.store.checkins(coach.store.goals()[0].id)
    assert saved and saved[0].self_rating == 4
    assert "joins exercise" in saved[0].note
    assert list(Path(settings.notes).glob("coach-progress-*.md"))


def test_coaching_streak_counts_turns(coach):
    list(coach.reply("hello"))
    assert coach.progress.view().coaching_streak == 1


def test_decision_note_stays_at_the_folder_root(coach, settings):
    list(coach.reply("Decision: ship the smaller retry test"))
    notes = list(Path(settings.notes).glob("coach-decision-*.md"))
    assert len(notes) == 1
    body = notes[0].read_text(encoding="utf-8")
    assert "ship the smaller retry test" in body
    assert notes[0].parent == Path(settings.notes).resolve()
    assert coach.decisions.recent()[0].text == "ship the smaller retry test"


def test_ordinary_follow_up_is_not_a_decision(coach, settings):
    list(coach.reply("How do I test this?"))
    list(coach.reply("I will read the failing test first"))
    assert list(Path(settings.notes).glob("coach-decision-*.md")) == []
    assert coach.decisions.recent() == []


def test_question_is_not_saved_as_a_decision(coach):
    ask = Message(
        role="assistant",
        content="Which test should we write?\n\nNext step: Which retry case should we cover?",
    )
    coach.store.add_message(ask)
    list(coach.reply("What about the timeout?"))
    assert coach.decisions.recent() == []
    coach.store.add_message(ask)
    list(coach.reply("the timeout case"))
    assert coach.decisions.recent()[0].text == "the timeout case"


def test_note_name_cannot_escape_the_folder(tmp_path):
    root = tmp_path / "vault"
    root.mkdir()
    path = write_note(root, "../outside/secret", "nope\n")
    assert path is not None
    assert path.parent == root.resolve()
    assert not (tmp_path / "outside").exists()
    again = write_note(root, "../outside/secret", "second\n")
    assert again is not None and again.name.endswith("-2.md")


def test_notes_root_prefers_the_passed_folder(settings, tmp_path):
    passed = tmp_path / "passed"
    passed.mkdir()
    settings.context_sources = f"folder:{passed}"
    assert notes_root(settings) == passed.resolve()


def test_progress_api_and_chat_marker(settings, coach):
    client = TestClient(create_app(settings, coach))
    page = client.get("/").text
    assert 'id="progress"' in page
    assert "/api/progress" in client.get("/static/coaching.js").text
    goal = client.post("/api/goals", json={"title": "Learn SQL"}).json()
    saved = client.post(
        f"/api/goals/{goal['id']}/checkins",
        json={"note": "did 3 exercises", "self_rating": 3},
    )
    assert saved.status_code == 200
    view = client.get("/api/progress").json()
    assert view["checkins"] == 1
    assert view["average_rating"] == 3
    assert view["coaching_streak"] == 0
    assert list(Path(settings.notes).glob("coach-progress-*.md"))
    client.post("/api/chat", json={"text": "hello"})
    assert client.get("/api/progress").json()["coaching_streak"] == 1
