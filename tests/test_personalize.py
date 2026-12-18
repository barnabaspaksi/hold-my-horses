from collections.abc import Iterator, Sequence

from coach.coach import Coach
from coach.curriculum import Curriculum
from coach.domain import CurriculumStatus, Message
from coach.personalize import RoadmapWriter

ROADMAP = """STRETCH: Pick one painful workflow to solve | You have ideas but no chosen customer yet.
STRETCH: Interview five people who have that pain | Evidence beats your own guess.
STRETCH: Ship a paid pilot to one team | Payment shows the pain is real.
STRETCH: Make onboarding work without you | Right now every setup needs you."""

STEPS = """STEP: List three workflows you saw fail at work | Start from pain you have watched.
- Write down the last time a report was late | One real example makes it concrete.
- Ask a colleague what they redo every week | A second view checks your guess.
STEP: Show the gap you would show evidence for | bad: uses banned filler
- Something | ignored with its step
STEP: Pick the one people already pay to fix | Spending is the strongest signal.
- Look up two tools that teams buy for it | Prices show the size of the pain.
- Compare them in a short table | Clear gaps point to your angle."""


class Scripted:
    name = "scripted"

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        self.prompts.append(messages[-1].content)
        yield self.answers.pop(0) if self.answers else "NONE"


def test_model_writes_the_roadmap_and_steps_with_units(coach):
    llm = Scripted(ROADMAP, STEPS)
    curriculum = Curriculum(coach.store, RoadmapWriter(llm, lambda: "Role: developer. Goals: start a SaaS."))
    star = curriculum.set_star("Found a SaaS company")
    stretches = coach.store.curriculum_children(star.id)
    assert [s.title for s in stretches][0] == "Pick one painful workflow to solve"
    steps = curriculum.zoom(stretches[0].id)["children"]
    assert [s.title for s in steps] == [
        "List three workflows you saw fail at work",
        "Pick the one people already pay to fix",
    ]
    units = curriculum.zoom(steps[0].id)["children"]
    assert [u.title for u in units][0] == "Write down the last time a report was late"
    assert all(u.atomic for u in units)
    assert "Role: developer" in llm.prompts[0] and "Pick one painful workflow" in llm.prompts[1]


def test_bad_model_answer_falls_back_to_readable_templates(coach):
    curriculum = Curriculum(coach.store, RoadmapWriter(Scripted("nonsense", "still nonsense")))
    star = curriculum.set_star("Found a SaaS company")
    stretch = coach.store.curriculum_children(star.id)[0]
    steps = curriculum.zoom(stretch.id)["children"]
    units = curriculum.zoom(steps[0].id)["children"]
    assert len(steps) == 3 and len(units) == 3
    for step in steps:  # no parent title glued into a child title
        assert stretch.title.lower() not in step.title.lower()
    for unit in units:
        assert steps[0].title.lower() not in unit.title.lower()


def test_i_know_this_on_a_stretch_finishes_its_parts(coach):
    curriculum = Curriculum(coach.store)
    star = curriculum.set_star("FIRE")
    stretch = coach.store.curriculum_children(star.id)[0]
    curriculum.zoom(stretch.id)
    curriculum.next_atomic([])  # opens the units of the first steps
    curriculum.set_status(stretch.id, CurriculumStatus.done)
    below = [n for n in coach.store.curriculum_nodes() if n.parent_id == stretch.id]
    assert below and all(n.status == CurriculumStatus.done for n in below)
    nxt = curriculum.next_atomic([])
    assert nxt is not None and nxt.parent_id not in [b.id for b in below]


def test_chat_marks_known_items_done(settings):
    coach = Coach(settings)
    coach.curriculum.set_star("Become a staff engineer")
    stretch = coach.store.curriculum_children(coach.curriculum.star().id)[0]
    list(coach.reply(f"I already know how to {stretch.title.lower()}, I did it last year."))
    assert coach.store.curriculum_node(stretch.id).status == CurriculumStatus.done
    log = coach.evolver.log()
    assert log and log[0].kind == "done" and "our chat" in log[0].why


def test_model_detects_understanding_only_for_listed_items(settings):
    coach = Coach(settings)
    coach.curriculum.set_star("Become a staff engineer")
    items = coach.open_roadmap_items()
    target = items[0]
    coach.llm = Scripted(f"DONE: {target.id} | explained the trade-offs clearly\nDONE: 99999 | made up")
    changes = coach.check_understanding("Here is how I would weigh the two designs and why the cache wins")
    assert [c.title for c in changes] == [target.title]
    assert coach.store.curriculum_node(target.id).status == CurriculumStatus.done
