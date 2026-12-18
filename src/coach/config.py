"""Typed settings. Every value can be set with a COACH_* env var or in .env."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COACH_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    packs_dir: Path = Path("packs")
    assets_dir: Path = Path("assets")

    pack: str = "generalist-dev"
    asset_pack: str = "default"

    # Needs DEEPSEEK_API_KEY in .env; use "echo" to run offline with no key.
    llm_provider: str = "deepseek"
    stt_provider: str = "browser"
    tts_provider: str = "browser"
    # Comma-separated "kind:arg" entries, e.g. "folder:~/notes,folder:~/code/app"
    context_sources: str = ""

    user_name: str = Field(default="the user", description="How the coach addresses the user")

    # Goal planning: local projects and Obsidian vaults. Empty notes = discover vaults.
    workspace: Path = Path(".")
    notes: str = ""
    recent_days: int = 7
    checkin_days: int = 7  # ask about a goal again after this many days
    weekly_file_budget: int = 100
    plan_max_age_minutes: int = 15

    # Team view: a shared folder with team.yaml and people/*.json snapshots (ADR 0005).
    # Unset = /team shows the read-only example team and sharing is off.
    team_dir: Path | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "coach.sqlite3"


@lru_cache
def get_settings() -> Settings:
    return Settings()
