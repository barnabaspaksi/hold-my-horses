import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from coach.coach import Coach
from coach.context.git import GitSource
from coach.context.vault import VaultSource
from coach.domain import Goal
from coach.work.graph import build_graph
from coach.work.plan import Planner


def _write(path: Path, text: str, when: datetime | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if when is not None:
        stamp = when.timestamp()
        os.utime(path, (stamp, stamp))


def _planner(settings, coach) -> Planner:
    return Planner(settings, coach.store, coach.persona)


def test_plan_reads_repo_tasks_and_note_links(settings, coach):
    now = datetime.now(UTC)
    _write(
        settings.workspace / "docs" / "roadmap.md",
        "# Roadmap\n\n- [~] Finish the retry test\n- [ ] Write the migration note\n",
        now,
    )
    notes = Path(settings.notes)
    _write(notes / "Retry.md", "# Retry\n\nSee [[Backoff]] before changing the client.\n", now)
    _write(notes / "Backoff.md", "# Backoff\n\nExponential backoff notes.\n", now - timedelta(days=20))

    plan = _planner(settings, coach).refresh()
    titles = [task.title for task in plan.open_tasks]
    assert "Finish the retry test" in titles
    assert plan.next_actions[0].title == "Finish the retry test"
    assert plan.changed_files >= 2
    assert "Finish the retry test" in plan.compact_text
    assert len(plan.compact_text) <= 2000
    assert plan.proposed_goals

    records = {record["relpath"]: record for record in coach.store.work_files()}
    assert records["Retry.md"]["links"]
    graph = build_graph(coach.store, plan, coach.store.goals())
    assert any(node["recent"] for node in graph["nodes"])
    assert any(edge["kind"] == "link" for edge in graph["edges"])
    backoff = next(node for node in graph["nodes"] if node["label"] == "Backoff")
    assert backoff["potential"] is True
    assert backoff["recent"] is False


def test_quiet_open_work_is_high_potential(settings, coach):
    old = datetime.now(UTC) - timedelta(days=21)
    _write(
        settings.workspace / "billing" / "invoice.md",
        "# Invoice\n\n- [ ] Reconcile the ledger export\n",
        old,
    )
    coach.store.add_goal(Goal(title="Reconcile billing ledger"))
    plan = _planner(settings, coach).refresh()
    area = next(item for item in plan.areas if item.name == "billing")
    assert area.high_potential
    assert area.recent is False
    graph = build_graph(coach.store, plan, coach.store.goals())
    node = next(item for item in graph["nodes"] if item["id"] == "area:workspace:billing")
    assert node["potential"] is True
    assert node["recent"] is False


def test_refresh_rereads_only_changed_files(settings, coach):
    _write(settings.workspace / "notes.md", "# Notes\n\n- [ ] Try the cache\n")
    planner = _planner(settings, coach)
    first = planner.refresh()
    assert first.files_read == 1
    second = planner.refresh()
    assert second.files_read == 0
    assert second.files_seen == 1


def test_week_of_files_stays_compact(settings, coach):
    now = datetime.now(UTC)
    old = now - timedelta(days=30)
    for index in range(100):
        _write(
            settings.workspace / "week" / f"change-{index:03}.md",
            f"# Change {index}\n\n- [ ] Follow up on change {index}\n",
            now,
        )
    for index in range(20):
        _write(settings.workspace / "archive" / f"old-{index:03}.md", f"# Old {index}\n", old)
    plan = _planner(settings, coach).refresh()
    assert plan.changed_files == 100
    assert plan.files_seen == 120
    assert len(plan.compact_text) <= 2000
    assert len(plan.recent_files) <= 30
    graph = build_graph(coach.store, plan, [])
    assert len(graph["nodes"]) <= 72


def test_git_commit_date_beats_fresh_mtime(settings, coach):
    repo = settings.workspace
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "coach@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Coach"], cwd=repo, check=True)
    target = repo / "legacy.py"
    _write(target, "VALUE = 1\n")
    subprocess.run(["git", "add", "legacy.py"], cwd=repo, check=True, capture_output=True)
    env = os.environ.copy()
    env["GIT_AUTHOR_DATE"] = "2020-01-02T00:00:00"
    env["GIT_COMMITTER_DATE"] = "2020-01-02T00:00:00"
    subprocess.run(["git", "commit", "-m", "legacy"], cwd=repo, check=True, capture_output=True, env=env)
    os.utime(target, None)

    plan = _planner(settings, coach).refresh()
    assert plan.changed_files == 0
    hits = GitSource(repo).search("legacy")
    assert hits and any("legacy" in hit.text for hit in hits)


def test_code_strings_are_not_checkbox_tasks(settings, coach):
    _write(
        settings.workspace / "sample.py",
        'TEXT = "- [ ] not a real task"\n# TODO: cover the retry path\n',
    )
    plan = _planner(settings, coach).refresh()
    titles = [task.title for task in plan.open_tasks]
    assert "not a real task" not in titles
    assert any("retry path" in title for title in titles)


def test_vault_source_finds_a_note(settings):
    notes = Path(settings.notes)
    _write(notes / "Retry.md", "Retry logic with exponential backoff\n")
    _write(notes / ".obsidian" / "app.json", "{}\n")
    hits = VaultSource(notes).search("backoff retry")
    assert hits and hits[0].location.startswith("Retry.md")


def test_coach_reply_refreshes_the_plan(settings, coach):
    _write(settings.workspace / "todo.md", "# Todo\n\n- [~] Finish the retry test\n")
    reply = "".join(coach.reply("What should I do next?"))
    assert "What should I do next?" in reply
    plan = coach.store.latest_plan()
    assert plan is not None
    assert "Finish the retry test" in plan.compact_text


def test_model_reading_updates_next_topics(settings, coach):
    class Brief:
        name = "brief"

        def stream(self, system, messages):
            yield "WORKING ON: tightening the retry path\n"
            yield "NEXT TOPICS: backoff, observability\n"
            yield "WHY: the retry note is open and quiet."

    _write(settings.workspace / "todo.md", "# Todo\n\n- [ ] Add a retry test\n")
    plan = Planner(settings, coach.store, coach.persona, Brief()).refresh()
    assert plan.working_on.startswith("tightening")
    assert plan.next_topics == ["backoff", "observability"]
    assert plan.next_concept == "backoff"
    assert "Working on:" in plan.compact_text


def test_default_coach_reads_workspace_folder(settings):
    _write(settings.workspace / "design.md", "We cache sessions in Redis.\n")
    coach = Coach(settings)
    assert coach.retrieve("redis cache")[0].location.startswith("design.md")
