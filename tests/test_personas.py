from coach.coach import Coach, build_system_prompt
from coach.packs import load_pack
from tests.conftest import ROOT


def test_each_coach_reads_the_same_work_through_its_own_lens(coach):
    business = load_pack(ROOT / "packs", "business-coach")
    philosopher = load_pack(ROOT / "packs", "philosopher")
    software = load_pack(ROOT / "packs", "software-coach")
    prompts = [
        build_system_prompt(persona, [], [], "Mira")
        for persona in (business, philosopher, software)
    ]
    for prompt, persona in zip(prompts, (business, philosopher, software), strict=True):
        assert persona.name in prompt
        assert "Interpret them with your own expertise" in prompt
        assert persona.focus_areas[0] in prompt
    assert "customer value" in prompts[0]
    assert "the real question" in prompts[1]
    assert "testing strategy" in prompts[2]
    assert coach.persona.id == "generalist-dev"


def test_switching_coach_changes_the_reply_and_the_plan(coach):
    coach.planner.refresh()
    before = coach.planner.current().next_concept
    chosen = coach.use_pack("philosopher")
    assert chosen.id == "philosopher"
    assert coach.store.get_setting("pack") == "philosopher"
    assert coach.planner.persona.id == "philosopher"
    assert coach.planner.current().next_concept in chosen.focus_areas
    assert coach.planner.current().next_concept != before or before in chosen.focus_areas
    reply = "".join(coach.reply("What should I do with this task?"))
    assert "Philosopher" in reply


def test_saved_coach_is_restored(settings, coach):
    coach.use_pack("business-coach")
    again = Coach(settings)
    assert again.persona.id == "business-coach"
    assert again.persona.label == "Business coach"


def test_unknown_coach_is_rejected(coach):
    try:
        coach.use_pack("not-a-coach")
    except KeyError:
        pass
    else:
        raise AssertionError("unknown coach should fail")
    assert coach.persona.id == "generalist-dev"
