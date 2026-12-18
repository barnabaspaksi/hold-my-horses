"""Refresh the work index and return the current compact plan."""

from datetime import UTC, datetime
from pathlib import Path

from coach.config import Settings
from coach.domain import Persona, WorkPlan
from coach.providers.llm.base import LLMProvider
from coach.store import Store
from coach.work.brief import enrich_plan
from coach.work.compact import COMPACT_LIMIT, build_plan
from coach.work.discover import discover_notes, discover_projects
from coach.work.recommend import build_recommendations, render_recommendations
from coach.work.scan import newest_mtime, scan_roots
from coach.work.study import pick_study, render_study


class Planner:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        persona: Persona,
        llm: LLMProvider | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.persona = persona
        self.llm = llm

    def roots(self) -> tuple[list[Path], list[Path]]:
        projects = discover_projects(self.settings.workspace)
        notes = discover_notes(self.settings.notes)
        return projects, notes

    def refresh(self) -> WorkPlan:
        projects, notes = self.roots()
        scanned = scan_roots(
            self.store,
            [(path, "project") for path in projects] + [(path, "notes") for path in notes],
        )
        plan = build_plan(
            scanned["records"],
            goals=self.store.goals(),
            persona=self.persona,
            recent_days=self.settings.recent_days,
            weekly_budget=self.settings.weekly_file_budget,
            files_seen=scanned["files_seen"],
            files_read=scanned["files_read"],
            workspace_roots=[str(path) for path in projects],
            notes_roots=[str(path) for path in notes],
        )
        if self.llm is not None:
            plan = enrich_plan(self.llm, plan, self.persona)
        self._finish(plan, scanned["records"])
        self.store.save_plan(plan)
        return plan

    def saved(self) -> WorkPlan | None:
        """The last plan for this coach, with no disk walk. Documents are static until an explicit refresh."""
        latest = self.store.latest_plan()
        if latest and latest.pack == self.persona.id:
            return latest
        return None

    def current(self) -> WorkPlan:
        latest = self.store.latest_plan()
        projects, notes = self.roots()
        watched = projects + notes
        if latest and latest.pack == self.persona.id and self._fresh(latest, watched):
            changed = False
            if self.llm is not None and self.llm.name != "echo" and not latest.model_reading:
                latest = enrich_plan(self.llm, latest, self.persona)
                changed = True
            if not latest.study or not latest.recommendations:
                self._finish(latest, self.store.work_files())
                changed = True
            if changed:
                self.store.save_plan(latest)
            return latest
        return self.refresh()

    def _finish(self, plan: WorkPlan, records: list[dict]) -> None:
        plan.pack = self.persona.id
        self._attach_study(plan, records)
        plan.recommendations = build_recommendations(self.persona, plan)
        extra = render_recommendations(plan.recommendations)
        if extra and extra not in plan.compact_text:
            text = plan.compact_text.rstrip() + "\n" + extra
            if len(text) <= COMPACT_LIMIT:
                plan.compact_text = text
            else:
                plan.compact_text = text[: COMPACT_LIMIT - 1].rstrip() + "…"

    def _attach_study(self, plan: WorkPlan, records: list[dict]) -> None:
        plan.study = pick_study(records, plan, self.store.goals())
        extra = render_study(plan.study)
        if extra and extra not in plan.compact_text:
            text = plan.compact_text.rstrip() + "\n" + extra
            if len(text) <= COMPACT_LIMIT:
                plan.compact_text = text
            else:
                plan.compact_text = text[: COMPACT_LIMIT - 1].rstrip() + "…"

    def _fresh(self, plan: WorkPlan, watched: list[Path]) -> bool:
        age = datetime.now(UTC) - plan.generated_at
        if age.total_seconds() > self.settings.plan_max_age_minutes * 60:
            return False
        newest, count = newest_mtime(watched)
        if count != plan.files_seen:
            return False
        if newest and newest > plan.generated_at.timestamp() + 1:
            return False
        return True
