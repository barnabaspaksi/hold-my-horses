from datetime import UTC, datetime
from pathlib import Path

from coach.coach import Coach, build_system_prompt
from coach.context.folder import FolderSource
from coach.domain import Goal, PlanAction, Snippet, WorkPlan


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
    assert "Keep the conversation in this chat" in prompt
    assert "Do not ask them to open a file" in prompt
    assert "Name a location only when it is the example" in prompt
    assert "Refer to them by location" not in prompt


def test_system_prompt_includes_compact_plan(coach):
    plan = WorkPlan(
        generated_at=datetime.now(UTC),
        recent_days=7,
        weekly_budget=100,
        files_seen=2,
        files_read=2,
        changed_files=1,
        next_actions=[PlanAction(title="Finish the retry test", why="It is already in progress.")],
        compact_text="Recommended next step: Finish the retry test.",
    )
    prompt = build_system_prompt(coach.persona, [], [], "Mira", plan)
    assert "Finish the retry test" in prompt
    assert "compacted from their local projects" in prompt
    assert 'starts with "Next step:"' in prompt


def test_folder_source_finds_relevant_chunk(tmp_path):
    (tmp_path / "notes.md").write_text("Retry logic with exponential backoff\n")
    (tmp_path / "other.md").write_text("Lunch menu\n")
    hits = FolderSource(tmp_path).search("how should backoff work?")
    assert hits and hits[0].location.startswith("notes.md")


def test_deepseek_without_key_falls_back_to_echo(settings, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # ignore a developer's real .env with a key in it
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("COACH_DEEPSEEK_API_KEY", raising=False)
    settings.llm_provider = "deepseek"
    coach = Coach(settings)
    assert coach.llm.name == "echo"


def test_chat_uses_the_index_and_does_not_reread_documents(settings, coach, monkeypatch):
    (Path(settings.notes) / "design.md").write_text("We cache sessions in Redis.\n")
    coach.planner.refresh()

    def fail(*_args, **_kwargs):
        raise AssertionError("documents were read again")

    monkeypatch.setattr("coach.work.plan.newest_mtime", fail)
    monkeypatch.setattr("coach.work.scan.iter_files", fail)
    monkeypatch.setattr("coach.context.folder.FolderSource.search", fail)
    monkeypatch.setattr("coach.context.git.GitSource.search", fail)
    seen: dict[str, str] = {}

    def stream(_system, _messages):
        seen["system"] = _system
        yield "Next step: Tell me what you already know."

    monkeypatch.setattr(coach.llm, "stream", stream)
    "".join(coach.reply("How does the redis cache work?"))
    assert "design.md" in seen["system"]
    assert "Redis" in seen["system"]


def test_coach_uses_context_sources(settings, tmp_path):
    (tmp_path / "design.md").write_text("We cache sessions in Redis.\n")
    coach = Coach(settings, sources=[FolderSource(tmp_path)])
    assert coach.retrieve("redis cache")[0].location.startswith("design.md")
