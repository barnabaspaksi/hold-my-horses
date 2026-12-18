from datetime import UTC, datetime

from coach.domain import Goal
from tests.test_plan import _planner, _write


def test_study_pick_names_the_changed_file_with_open_work(settings, coach):
    now = datetime.now(UTC)
    _write(
        settings.workspace / "client" / "retry.md",
        "# Retry client\n\nBackoff notes for the release.\n\n- [ ] Finish the retry test\n",
        now,
    )
    coach.store.add_goal(Goal(title="Finish the retry client"))
    plan = _planner(settings, coach).refresh()
    assert plan.study
    pick = plan.study[0]
    assert pick.location.endswith("client/retry.md")
    assert "Finish the retry test" in pick.look_for
    assert "Study next:" in plan.compact_text
    assert len(plan.compact_text) <= 2000
