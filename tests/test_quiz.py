import pytest
from fastapi.testclient import TestClient

from coach.quiz import parse_questions, quiz_topic, result_text
from coach.web.app import create_app


def test_quiz_requests():
    assert quiz_topic("quiz me") == ""
    assert quiz_topic("Quiz me on SQL joins!") == "SQL joins"
    assert quiz_topic("test me about recursion") == "recursion"
    assert quiz_topic("the quiz was hard") is None
    assert quiz_topic("quiz me on this and then explain caching in detail please. ok?") is None


def test_parse_questions_tolerates_fences_and_drops_bad_items():
    reply = """```json
{"questions": [
  {"question": "What does a LEFT JOIN keep?",
   "options": ["Only matches", "All left rows", "All right rows", "Nothing"],
   "answer": 1, "why": "It keeps every left row."},
  {"question": "Broken", "options": ["a", "b"], "answer": 7},
  {"options": ["no question"], "answer": 0}
]}
```"""
    questions = parse_questions(reply)
    assert len(questions) == 1 and questions[0].answer == 1 and questions[0].why
    with pytest.raises(ValueError):
        parse_questions("Sorry, I cannot.")


def test_result_text():
    text = result_text("Joins", [
        {"question": "Q1", "chosen": "A", "correct": "A", "right": True},
        {"question": "Q2", "chosen": "B", "correct": "C", "right": False},
    ])
    assert text.startswith("Quiz on Joins: 1 of 2 right.") and "the answer was: C" in text


def test_quiz_api_and_result_lands_in_the_session_note(settings, coach):
    client = TestClient(create_app(settings, coach))
    quiz = client.post("/api/quiz", json={"topic": "SQL joins"}).json()
    assert quiz["topic"] == "SQL joins" and len(quiz["questions"]) == 5
    first = quiz["questions"][0]
    assert len(first["options"]) == 4 and 0 <= first["answer"] < 4

    items = [{"question": q["question"], "chosen": q["options"][0], "correct": q["options"][q["answer"]],
              "right": q["answer"] == 0} for q in quiz["questions"]]
    saved = client.post("/api/quiz/result", json={"topic": "SQL joins", "items": items}).json()
    assert saved["total"] == 5 and saved["session_id"] == quiz["session_id"]
    detail = client.get(f"/api/sessions/{saved['session_id']}").json()
    assert "Quiz on SQL joins" in detail["transcript"][-1]["content"]
    note = client.post(f"/api/sessions/{saved['session_id']}/end").json()["summary"]
    assert "Quiz me on SQL joins" in note

    # no topic: uses the open lesson, else a suggested concept
    assert client.post("/api/quiz", json={}).json()["topic"]
    assert client.post("/api/quiz/result", json={"topic": "x", "items": []}).status_code == 422
