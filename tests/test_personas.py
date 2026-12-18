import os
from datetime import UTC, datetime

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
    before = coach.planner.current()
    chosen = coach.use_pack("philosopher")
    after = coach.planner.current()
    assert chosen.id == "philosopher"
    assert coach.store.get_setting("pack") == "philosopher"
    assert coach.planner.persona.id == "philosopher"
    assert after.pack == "philosopher"
    assert after.next_concept in chosen.focus_areas
    assert after.next_concept != before.next_concept or before.next_concept in chosen.focus_areas
    assert [item.title for item in after.recommendations] != [item.title for item in before.recommendations]
    assert after.recommendations[0].title != before.recommendations[0].title
    reply = "".join(coach.reply("What should I do with this task?"))
    assert "Philosopher" in reply


def test_saved_coach_is_restored(settings, coach):
    coach.use_pack("business-coach")
    again = Coach(settings)
    assert again.persona.id == "business-coach"
    assert again.persona.label == "Business coach"


def test_each_coach_recommends_from_the_same_work(settings, coach):
    note = settings.workspace / "todo.md"
    note.write_text("# Todo\n\n- [ ] Finish the retry test\n", encoding="utf-8")
    stamp = datetime.now(UTC).timestamp()
    os.utime(note, (stamp, stamp))

    coach.planner.refresh()
    starting = [item.title for item in coach.planner.current().recommendations]
    coach.use_pack("software-coach")
    software = [item.title for item in coach.planner.current().recommendations]
    assert software[0] != starting[0]
    assert software
    coach.use_pack("business-coach")
    business = coach.planner.current()
    coach.use_pack("philosopher")
    philosopher = coach.planner.current()

    assert starting
    assert business.recommendations
    assert philosopher.recommendations
    assert starting[0] != business.recommendations[0].title
    assert business.recommendations[0].title != philosopher.recommendations[0].title
    assert "outcome" in business.recommendations[0].title.lower()
    assert "assumption" in philosopher.recommendations[0].title.lower()
    assert business.pack == "business-coach"
    prompt = build_system_prompt(load_pack(ROOT / "packs", "philosopher"), [], [], "Mira", philosopher)
    assert philosopher.recommendations[0].title in prompt


def test_unknown_coach_is_rejected(coach):
    try:
        coach.use_pack("not-a-coach")
    except KeyError:
        pass
    else:
        raise AssertionError("unknown coach should fail")
    assert coach.persona.id == "generalist-dev"
