from pathlib import Path

from typer.testing import CliRunner

from coach.cli import app
from coach.config import Settings
from coach.doctor import run_checks
from tests.conftest import ROOT


def test_doctor_passes_for_the_offline_coach(settings: Settings):
    checks = run_checks(settings, env_example=ROOT / ".env.example")
    assert checks
    assert all(check.ok for check in checks)
    names = {check.name for check in checks}
    assert {"env example", "job packs", "llm", "voice", "data folder"} <= names
    llm = next(check for check in checks if check.name == "llm")
    assert llm.detail == "echo"


def test_doctor_reports_a_missing_pack_folder(settings: Settings, tmp_path: Path):
    broken = settings.model_copy(update={"packs_dir": tmp_path / "missing-packs"})
    checks = run_checks(broken, env_example=ROOT / ".env.example")
    packs = next(check for check in checks if check.name == "job packs")
    assert packs.ok is False


def test_doctor_command_exits_zero(settings: Settings, monkeypatch):
    monkeypatch.setattr("coach.cli.get_settings", lambda: settings)
    result = CliRunner().invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "ok   llm: echo" in result.stdout
