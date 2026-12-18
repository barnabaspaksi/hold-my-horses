from coach.goal_capture import GoalCapture


def test_explicit_goal_is_created(coach):
    cap = GoalCapture(coach.store)
    out = cap.capture("My goal is to ship the roadmap page so that the team can see progress.")
    assert [g.title for g in out.created] == ["Ship the roadmap page"]
    assert coach.store.goals()[0].why.startswith("the team")  # the reason after "so that" becomes the why
    assert cap.capture("my goal is to ship the roadmap page").created == []  # no duplicates


def test_intent_becomes_a_proposal_until_accepted(coach):
    cap = GoalCapture(coach.store)
    out = cap.capture("I want to get better at writing tests for async code")
    assert out.created == [] and len(out.proposed) == 1
    assert coach.store.goals() == []
    assert "confirm" in cap.prompt_text(out).lower() or "goal" in cap.prompt_text(out).lower()
    proposal = cap.resolve(out.proposed[0].id, accept=True)
    assert proposal.status == "accepted" and proposal.goal_id
    assert cap.pending() == []
    assert len(coach.store.goals()) == 1


def test_dismissed_proposal_is_not_asked_again(coach):
    cap = GoalCapture(coach.store)
    p = cap.capture("I'd like to learn Rust ownership").proposed[0]
    cap.resolve(p.id, accept=False)
    assert cap.capture("I'd like to learn Rust ownership").proposed == []


def test_small_talk_is_not_a_goal(coach):
    cap = GoalCapture(coach.store)
    out = cap.capture("thanks, that helps")
    assert out.created == [] and out.proposed == []
    assert "no goals" in cap.prompt_text(out).lower() or cap.prompt_text(out)
