from coach.coach import Coach, build_system_prompt
from coach.context.folder import FolderSource
from coach.domain import Goal, Snippet


def test_reply_streams_and_persists(coach):
    reply = "".join(coach.reply("How do I test this?"))
    assert "How do I test this?" in reply
    roles = [m.role for m in coach.store.recent_messages()]
    assert roles == ["user", "assistant"]


def test_system_prompt_includes_goals_and_context(coach):
    prompt = build_system_prompt(
        coach.persona,
        [Goal(title="Learn observability", why="on call soon")],
        [Snippet(source="folder", location="app.py:1", text="def handler(): ...")],
        "Mira",
    )
    assert "Coach Ren" in prompt and "Mira" in prompt
    assert "Learn observability" in prompt
    assert 'location="app.py:1"' in prompt


def test_folder_source_finds_relevant_chunk(tmp_path):
    (tmp_path / "notes.md").write_text("Retry logic with exponential backoff\n")
    (tmp_path / "other.md").write_text("Lunch menu\n")
    hits = FolderSource(tmp_path).search("how should backoff work?")
    assert hits and hits[0].location.startswith("notes.md")


def test_deepseek_without_key_falls_back_to_echo(settings, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("COACH_DEEPSEEK_API_KEY", raising=False)
    settings.llm_provider = "deepseek"
    coach = Coach(settings)
    assert coach.llm.name == "echo"


def test_coach_uses_context_sources(settings, tmp_path):
    (tmp_path / "design.md").write_text("We cache sessions in Redis.\n")
    coach = Coach(settings, sources=[FolderSource(tmp_path)])
    assert coach.retrieve("redis cache")[0].location.startswith("design.md")
