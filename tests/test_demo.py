import re
from pathlib import Path

from coach.goalmap import build_goal_map
from coach.vault_notes import notes_root
from coach.work.discover import demo_vault, discover_notes
from coach.work.plan import Planner

WIKI = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")


def test_demo_vault_has_a_hundred_linked_notes():
    vault = demo_vault()
    notes = sorted(vault.rglob("*.md"))
    assert len(notes) == 100
    titles = {path.stem for path in notes}
    assert len(titles) == 100
    graph: dict[str, set[str]] = {title: set() for title in titles}
    for path in notes:
        links = WIKI.findall(path.read_text(encoding="utf-8"))
        assert 3 <= len(links) <= 6
        assert len(set(links)) == len(links)
        assert path.stem not in links
        assert set(links) <= titles
        graph[path.stem].update(links)
    seen = set()
    stack = [notes[0].stem]
    while stack:
        title = stack.pop()
        if title in seen:
            continue
        seen.add(title)
        stack.extend(graph[title] - seen)
    assert seen == titles


def test_empty_notes_use_the_demo_vault(tmp_path):
    assert discover_notes("", home=tmp_path) == [demo_vault().resolve()]
    passed = tmp_path / "mine"
    passed.mkdir()
    assert discover_notes(str(passed), home=tmp_path) == [passed.resolve()]


def test_demo_vault_is_not_where_coach_notes_are_written(settings, tmp_path, monkeypatch):
    settings.notes = ""
    settings.context_sources = ""
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    root = notes_root(settings)
    assert root == (settings.data_dir / "notes").resolve()
    assert root != demo_vault().resolve()


def test_plan_and_map_read_the_demo_vault(settings, coach, tmp_path, monkeypatch):
    settings.notes = ""
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    plan = Planner(settings, coach.store, coach.persona).refresh()
    assert str(demo_vault().resolve()) in plan.notes_roots
    records = coach.store.work_files()
    assert len([row for row in records if row["relpath"].endswith(".md")]) == 100
    assert any(row["links"] for row in records)
    graph = build_goal_map(coach.persona, [], {}, [demo_vault()], 14, [])
    files = [node for node in graph.nodes if node.kind == "file"]
    assert len(files) == 100
    assert any(edge.kind == "links" for edge in graph.edges)
