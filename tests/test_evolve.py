from coach.domain import CurriculumNode, CurriculumStatus, Goal, GoalStatus
from coach.evolve import RoadmapEvolver


def seed(store):
    star = store.add_curriculum_node(CurriculumNode(title="Lead backend work", kind="star"))
    stretch = store.add_curriculum_node(
        CurriculumNode(parent_id=star.id, title="Testing and reliability", kind="roadmap")
    )
    step = store.add_curriculum_node(
        CurriculumNode(parent_id=stretch.id, title="Write property-based tests", kind="step")
    )
    return star, stretch, step


def test_goals_move_the_roadmap(coach):
    _, stretch, step = seed(coach.store)
    ev = RoadmapEvolver(coach.store)
    goal = coach.store.add_goal(Goal(title="Write property-based tests for the parser"))
    changes = ev.evolve()
    assert [c.kind for c in changes] == ["doing"]
    coach.store.set_goal_status(goal.id, GoalStatus.done)
    kinds = [c.kind for c in ev.evolve()]
    assert kinds == ["done", "closed"]
    statuses = {n.id: n.status for n in coach.store.curriculum_nodes()}
    assert statuses[step.id] == statuses[stretch.id] == CurriculumStatus.done
    assert ev.log()[0].kind == "closed"
    assert "Testing and reliability" in ev.prompt_text()


def test_new_goal_is_added_as_a_step(coach):
    _, stretch, _ = seed(coach.store)
    coach.store.add_goal(Goal(title="Add reliability alerts for the queue"))
    changes = RoadmapEvolver(coach.store).evolve()
    assert changes[0].kind == "added"
    kids = coach.store.curriculum_children(stretch.id)
    assert any(k.title == "Add reliability alerts for the queue" for k in kids)


def test_unrelated_goal_leaves_roadmap_alone(coach):
    seed(coach.store)
    coach.store.add_goal(Goal(title="Bake sourdough bread"))
    assert RoadmapEvolver(coach.store).evolve() == []


def test_no_star_no_changes(coach):
    coach.store.add_goal(Goal(title="Anything"))
    assert RoadmapEvolver(coach.store).evolve() == []
