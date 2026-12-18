from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_ci_workflow_runs_ruff_and_pytest():
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "uv run ruff check ." in workflow
    assert "uv run pytest" in workflow
    assert "pull_request" in workflow
