from fastapi.testclient import TestClient

from coach.profile import Profile, learner_text, load_profile, save_profile
from coach.web.app import create_app


def test_profile_round_trip_and_cleaning(coach):
    assert load_profile(coach.store) == Profile()
    saved = save_profile(coach.store, Profile(name="  Max   T ", color="pink", level="wizard", style="quiz"))
    assert saved.name == "Max T" and saved.color == "blue" and saved.level == "some" and saved.style == "quiz"
    assert load_profile(coach.store) == saved


def test_profile_shapes_the_lesson(coach):
    profile = Profile(name="Max", role="backend developer", level="new", about="I learn on the bus")
    save_profile(coach.store, profile)
    assert coach.user_name() == "Max"
    seen = []
    real = coach.llm.stream
    coach.llm.stream = lambda system, messages: seen.append(system) or real(system, messages)
    "".join(coach.reply("Teach me caching"))
    assert "The learner is Max" in seen[0] and "backend developer" in seen[0]
    assert "start from the basics" in seen[0] and "I learn on the bus" in seen[0]


def test_learner_text_is_short():
    text = learner_text(Profile(about="x" * 400))
    assert len(text) < 700


def test_profile_api(settings, coach):
    client = TestClient(create_app(settings, coach))
    got = client.get("/api/profile").json()
    assert got["level"] == "some" and got["team"] is False and "display_name" in got
    body = {"name": "Max", "role": "dev", "color": "green", "level": "experienced"}
    saved = client.post("/api/profile", json=body)
    assert saved.status_code == 200
    assert saved.json()["display_name"] == "Max" and saved.json()["color"] == "green"
    assert client.post("/api/profile", json={"name": "x" * 61}).status_code == 422
