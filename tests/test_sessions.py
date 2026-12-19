from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from coach.sessions import topic_from
from coach.web.app import create_app


def test_topic_from_teach_messages():
    assert topic_from("Teach me SQL joins. Start by asking what I know.") == "SQL joins"
    assert topic_from("explain the event loop?") == "The event loop"
    assert topic_from("help me understand recursion") == "Recursion"
    assert topic_from("I finished the tests today") == ""


def test_teach_message_opens_a_session_and_keeps_the_conversation(coach):
    "".join(coach.reply("Teach me SQL joins. Start by asking what I already know about it."))
    "".join(coach.reply("I know inner joins"))
    current = coach.sessions.current()
    assert current["topic"] == "SQL joins"
    detail = coach.sessions.detail(current["id"])
    assert [t["role"] for t in detail["transcript"]] == ["user", "assistant", "user", "assistant"]

    # a new topic ends the first session and writes its note
    "".join(coach.reply("Teach me indexes"))
    first = coach.store.session(current["id"])
    assert first["status"] == "ended"
    assert "## Covered" in first["summary"] and "I know inner joins" in first["summary"]
    assert coach.sessions.current()["topic"] == "Indexes"


def test_idle_session_ends_on_its_own(coach):
    "".join(coach.reply("Teach me recursion"))
    item = coach.sessions.current()
    later = datetime.now(UTC) + timedelta(minutes=coach.settings.session_idle_minutes + 1)
    assert coach.sessions.current(now=later) is None
    assert coach.store.session(item["id"])["status"] == "ended"


def test_plain_chat_opens_a_chat_session_with_a_note(coach):
    "".join(coach.reply("how should I structure my week?"))
    item = coach.sessions.current()
    assert item["kind"] == "chat" and item["topic"].startswith("How should I structure")
    ended = coach.sessions.end(item["id"])
    assert ended["status"] == "ended" and "## Covered" in ended["summary"]
    # asking to learn something ends the chat and starts a lesson
    "".join(coach.reply("Teach me SQL joins"))
    assert coach.sessions.current()["kind"] == "learn"


def test_lesson_uses_the_small_tutor_prompt(coach):
    seen = []
    real = coach.llm.stream

    def spy(system, messages):
        seen.append((system, list(messages)))
        return real(system, messages)

    coach.llm.stream = spy
    "".join(coach.reply("hello there"))
    "".join(coach.reply("Teach me recursion"))
    "".join(coach.reply("a function that calls itself"))
    lesson_system, lesson_history = seen[-1]
    assert "patient tutor" in lesson_system and "Topic of this lesson: Recursion" in lesson_system
    assert len(lesson_system) < len(seen[0][0])  # much smaller than the coaching prompt
    # only this lesson's turns, not the earlier chat
    said = [m.content for m in lesson_history if m.role == "user"]
    assert said == ["Teach me recursion", "a function that calls itself"]


def test_summary_title_renames_a_chat_session():
    from coach.sessions import _split_title

    note = "Title: Planning the week\n## Covered\n- x"
    assert _split_title(note) == ("Planning the week", "## Covered\n- x")
    assert _split_title("## Covered\n- x") == ("", "## Covered\n- x")


def test_session_api(settings, coach):
    client = TestClient(create_app(settings, coach))
    assert client.get("/api/sessions/current").json() is None
    assert client.post("/api/sessions", json={"topic": " "}).status_code == 422
    started = client.post("/api/sessions", json={"topic": "Big O notation"}).json()
    assert client.post("/api/chat", json={"text": "what is O(n)?"}).status_code == 200
    current = client.get("/api/sessions/current").json()
    assert current["id"] == started["id"] and len(current["transcript"]) == 2

    ended = client.post(f"/api/sessions/{started['id']}/end").json()
    assert ended["status"] == "ended" and ended["summary"]
    listed = client.get("/api/sessions").json()
    assert listed[0]["topic"] == "Big O notation" and listed[0]["messages"] == 2

    resumed = client.post(f"/api/sessions/{started['id']}/resume").json()
    assert resumed["status"] == "open" and len(resumed["transcript"]) == 2
    assert client.get("/api/sessions/999").status_code == 404
    assert client.post("/api/sessions/999/end").status_code == 404
