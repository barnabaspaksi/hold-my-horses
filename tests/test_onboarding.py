"""Juno, the onboarding coach: answers from the text of the documents and shows the sources."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from coach.coach import Coach, build_system_prompt
from coach.context.folder import FolderSource
from coach.context.git import GitSource
from coach.documents import search_documents
from coach.domain import Snippet
from coach.packs import load_pack
from coach.store import Store
from coach.web.app import create_app
from coach.work.discover import demo_vault
from coach.work.recommend import _starting_goal
from tests.conftest import ROOT

LEAVE = "# Time off\n\nIntro.\n\n## Vacation\n\nRequest vacation in PeopleDesk two weeks ahead.\n"


@pytest.fixture
def juno(settings, tmp_path) -> Coach:
    handbook = tmp_path / "handbook"
    handbook.mkdir()
    (handbook / "leave.md").write_text(LEAVE, encoding="utf-8")
    (handbook / "travel.md").write_text("# Travel\n\nBook trains with the travel desk.\n", encoding="utf-8")
    (handbook / "vacation.py").write_text("vacation = 'vacation vacation'\n", encoding="utf-8")
    coach = Coach(settings, sources=[FolderSource(handbook)])
    coach.use_pack("onboarding")
    return coach


@pytest.fixture
def prompts(juno, monkeypatch) -> list[str]:
    seen: list[str] = []

    def stream(system, _messages):
        seen.append(system)
        yield "Use PeopleDesk.\n\nNext step: Tell me your dates."

    monkeypatch.setattr(juno.llm, "stream", stream)
    return seen


def last_sources(coach: Coach) -> list[str]:
    session = coach.sessions.current()
    return coach.store.session_messages(session["id"])[-1]["sources"]


def test_juno_gets_the_document_text_and_the_reply_keeps_its_sources(juno, prompts):
    "".join(juno.reply("How do I request vacation?"))
    assert "Request vacation in PeopleDesk two weeks ahead." in prompts[0]
    assert "Never guess a company fact" in prompts[0]
    assert "Do not ask them to open a file" not in prompts[0]
    assert last_sources(juno) == ["leave.md:1"]


def test_juno_is_told_when_no_document_matches(juno, prompts):
    "".join(juno.reply("Where is the parking garage?"))
    assert "None. No document matched this message." in prompts[0]
    assert last_sources(juno) == []


def test_explain_is_a_question_to_juno_not_a_lesson(juno, prompts):
    "".join(juno.reply("Explain the vacation policy"))
    assert juno.sessions.current()["kind"] == "chat"
    assert "PeopleDesk" in prompts[0]
    # a lesson opened with another coach does not make Juno teach from general knowledge either
    juno.sessions.start("Vacation policy", "Coach Ren")
    "".join(juno.reply("how much vacation can I take?"))
    assert "Teach from your own knowledge" not in prompts[1]
    assert "PeopleDesk" in prompts[1]


def test_search_skips_code_git_demo_notes_and_duplicates(tmp_path):
    (tmp_path / "leave.md").write_text(LEAVE, encoding="utf-8")
    (tmp_path / "vacation.py").write_text("vacation = 1\n", encoding="utf-8")

    class NoGit(GitSource):
        def search(self, query, limit=5):
            raise AssertionError("git history is not a document")

    sources = [FolderSource(tmp_path), FolderSource(tmp_path), NoGit(tmp_path), FolderSource(demo_vault())]
    assert [hit.location for hit in search_documents(sources, "vacation")] == ["leave.md:1"]
    assert search_documents(sources, "caching") == []
    assert search_documents(sources, "how do I do this?") == []


def test_other_coaches_keep_their_prompt():
    ren = load_pack(ROOT / "packs", "generalist-dev")
    assert not ren.reads_documents
    prompt = build_system_prompt(ren, [], [Snippet(source="folder", location="a.md", text="hi")], "Mira")
    assert "Excerpts from their own work" in prompt
    assert "Never guess a company fact" not in prompt


def test_juno_starts_with_the_first_30_days():
    persona = load_pack(ROOT / "packs", "onboarding")
    assert [t.title.split(":")[0] for t in persona.goal_templates] == [
        "First 30 days",
        "By day 60",
        "By day 90",
    ]
    assert _starting_goal(persona).title.startswith("First 30 days")


def test_sources_reach_the_page_and_open_in_the_reader(settings, juno):
    client = TestClient(create_app(settings, juno))
    assert client.post("/api/chat", json={"text": "How do I request vacation?"}).status_code == 200
    transcript = client.get("/api/sessions/current").json()["transcript"]
    assert transcript[0]["sources"] == []
    assert transcript[-1]["sources"] == ["leave.md:1"]
    assert "PeopleDesk" in client.get("/api/read?path=leave.md").json()["text"]


def test_an_older_database_gets_the_sources_column(tmp_path):
    path = tmp_path / "coach.sqlite3"
    old = sqlite3.connect(path)
    old.execute(
        "CREATE TABLE messages (id INTEGER PRIMARY KEY, role TEXT NOT NULL, content TEXT NOT NULL, "
        "created_at TEXT NOT NULL DEFAULT (datetime('now')), session_id INTEGER)"
    )
    old.execute("INSERT INTO messages (role, content, session_id) VALUES ('user', 'hi', 1)")
    old.commit()
    old.close()
    assert Store(path).session_messages(1)[0]["sources"] == []
