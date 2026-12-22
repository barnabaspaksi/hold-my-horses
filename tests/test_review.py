from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from coach.domain import Goal, ReviewItem, ReviewRating
from coach.review import ReviewDeck, items_from_quiz_misses
from coach.store import Store
from coach.web.app import create_app

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)


def test_store_round_trip_and_existing_goals_survive(tmp_path):
    path = tmp_path / "coach.sqlite3"
    store = Store(path)
    store.add_goal(Goal(title="Keep this goal"))
    deck = ReviewDeck(store)
    card = deck.add(
        ReviewItem(
            prompt="What does a LEFT JOIN keep?",
            answer="Every left row",
            kind="quiz_question",
            source_kind="quiz",
            source_id="SQL joins",
            session_id=7,
            extra={"chosen": "Only matches"},
        ),
        now=NOW,
    )
    assert card.item.id == 1 and card.state.due_at == NOW
    graded = deck.grade(card.item.id, ReviewRating.good, now=NOW)
    assert graded is not None and graded.state.repetitions == 1
    store.conn.close()

    again = Store(path)
    loaded = ReviewDeck(again).card(1)
    assert loaded is not None
    assert loaded.item.prompt.startswith("What does a LEFT JOIN")
    assert loaded.item.extra["chosen"] == "Only matches"
    assert loaded.item.session_id == 7
    assert loaded.state.repetitions == 1 and loaded.state.last_rating == ReviewRating.good
    assert again.review_log(1)[0].rating == ReviewRating.good
    assert again.goals()[0].title == "Keep this goal"


def test_due_queue_and_suspend(tmp_path):
    deck = ReviewDeck(Store(tmp_path / "coach.sqlite3"))
    older = deck.add(ReviewItem(prompt="older"), now=NOW - timedelta(days=2))
    newer = deck.add(ReviewItem(prompt="newer"), now=NOW - timedelta(hours=1))
    later = deck.add(ReviewItem(prompt="later"), now=NOW)
    deck.grade(later.item.id, ReviewRating.good, now=NOW)  # due tomorrow
    deck.suspend(newer.item.id)
    due = deck.due(now=NOW)
    assert [card.item.prompt for card in due] == ["older"]
    deck.suspend(newer.item.id, suspended=False)
    assert [card.item.prompt for card in deck.due(now=NOW)] == ["older", "newer"]
    assert older.item.id == 1


def test_preview_does_not_write(tmp_path):
    deck = ReviewDeck(Store(tmp_path / "coach.sqlite3"))
    card = deck.add(ReviewItem(prompt="preview me"), now=NOW)
    planned = deck.preview(card.item.id, now=NOW)
    assert planned is not None and planned["good"].interval_days == 1
    assert deck.card(card.item.id).state.repetitions == 0
    assert deck.store.review_log(card.item.id) == []


def test_items_from_quiz_misses_skips_right_answers():
    items = items_from_quiz_misses(
        "Joins",
        [
            {"question": "Q1", "chosen": "A", "correct": "A", "right": True},
            {"question": "Q2", "chosen": "B", "correct": "C", "right": False},
            {"question": "", "chosen": "B", "correct": "C", "right": False},
        ],
        session_id=3,
        goal_id=9,
    )
    assert len(items) == 1
    assert items[0].prompt == "Q2" and items[0].answer == "C"
    assert items[0].source_kind == "quiz" and items[0].source_id == "Joins"
    assert items[0].session_id == 3 and items[0].goal_id == 9


def test_review_api_stays_quiet_until_items_exist_and_quiz_does_not_fill_it(settings, coach):
    client = TestClient(create_app(settings, coach))
    empty = client.get("/api/reviews").json()
    assert empty["total"] == 0 and empty["due"] == 0 and empty["cards"] == []
    page = client.get("/").text
    assert 'id="tReviewsTile"' in page and "hidden" in page.split('id="tReviewsTile"', 1)[1][:40]
    assert ".tile[hidden]" in client.get("/static/today.css").text

    quiz = client.post("/api/quiz", json={"topic": "SQL joins"}).json()
    items = [
        {
            "question": q["question"],
            "chosen": q["options"][0],
            "correct": q["options"][q["answer"]],
            "right": q["answer"] == 0,
        }
        for q in quiz["questions"]
    ]
    client.post("/api/quiz/result", json={"topic": "SQL joins", "items": items})
    assert client.get("/api/reviews").json()["total"] == 0

    added = client.post(
        "/api/reviews",
        json={"prompt": "What is a covering index?", "answer": "An index that holds the needed columns"},
    ).json()
    assert added["item"]["id"] == 1 and added["state"]["repetitions"] == 0
    due = client.get("/api/reviews/due").json()
    assert len(due) == 1 and due[0]["item"]["prompt"].startswith("What is a covering")
    preview = client.get("/api/reviews/1/preview").json()
    assert preview["good"]["interval_days"] == 1 and preview["again"]["lapses"] == 1
    graded = client.post("/api/reviews/1/grade", json={"rating": "good"}).json()
    assert graded["state"]["repetitions"] == 1
    assert client.get("/api/reviews").json()["due"] == 0
    assert client.post("/api/reviews/1/grade", json={"rating": "nope"}).status_code == 422
    assert client.get("/api/reviews/99").status_code == 404
    assert client.post("/api/reviews", json={"prompt": ""}).status_code == 422

    misses = client.post("/api/reviews/from-quiz", json={"topic": "SQL joins", "items": items}).json()
    assert misses["added"] == sum(1 for item in items if not item["right"])
    client.post("/api/reviews/1/suspend", json={"suspended": True})
    assert all(card["item"]["id"] != 1 for card in client.get("/api/reviews/due").json())
