from pathlib import Path

import pytest

from coach.coach import Coach
from coach.config import Settings

ROOT = Path(__file__).parents[1]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    workspace = tmp_path / "workspace"
    notes = tmp_path / "notes"
    workspace.mkdir()
    notes.mkdir()
    return Settings(
        data_dir=tmp_path / "data",
        packs_dir=ROOT / "packs",
        assets_dir=ROOT / "assets",
        llm_provider="echo",
        context_sources="",
        workspace=workspace,
        notes=str(notes),
        force_https=False,  # TestClient talks plain http to "testserver"
        allowed_hosts="testserver,127.0.0.1,localhost",
    )


@pytest.fixture
def coach(settings: Settings) -> Coach:
    return Coach(settings)
