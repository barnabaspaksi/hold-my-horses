from pathlib import Path

from fastapi.testclient import TestClient

from coach.files import readable_file
from coach.web.app import create_app


def test_read_note_and_refuse_escape(settings, coach):
    note = Path(settings.notes) / "today.md"
    note.write_text("# Next\nSee [[plan]].\n", encoding="utf-8")
    secret = note.parent.parent / "secret.txt"
    secret.write_text("nope", encoding="utf-8")

    assert readable_file([note.parent], "today.md") == note.resolve()
    assert readable_file([note.parent], "../secret.txt") is None
    assert readable_file([note.parent], "today.md/../../secret.txt") is None

    client = TestClient(create_app(settings, coach))
    page = client.get("/").text
    assert 'id="reader"' in page and 'id="minCoaches"' in page
    assert 'data-act="read"' in page and "ctrlKey" in page
    assert "contenteditable" not in page

    ok = client.get("/api/read", params={"path": "today.md"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["name"] == "today.md"
    assert "[[plan]]" in body["text"]
    assert body["truncated"] is False
    assert client.get("/api/read", params={"path": "../secret.txt"}).status_code == 404
    assert client.get("/api/read", params={"path": "missing.md"}).status_code == 404
