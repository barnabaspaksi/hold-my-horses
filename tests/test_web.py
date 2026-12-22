from fastapi.testclient import TestClient

from coach.web.app import create_app


def test_web_flow(settings, coach):
    client = TestClient(create_app(settings, coach))
    assert client.get("/health").json()["llm"] == "echo"
    page = client.get("/").text
    assert "Coach Ren" in page
    assert 'id="persona"' not in page
    assert 'data-id="software-coach"' in page and 'data-id="business-coach"' in page
    assert 'data-id="philosopher"' in page and 'data-id="generalist-dev"' in page
    assert "Software coach" in page and "Business coach" in page and "Philosopher" in page
    assert "/assets/avatar" in page
    assert 'id="mic"' in page
    assert "/api/chat" in page
    assert "What should we work on?" in page
    assert "carousel" in page
    assert "Event Loop" not in page
    assert "order-sync" not in page
    assert 'id="graph"' in page and 'id="plan"' in page
    assert "n.status === \"done\"" in page and "--done" in page
    assert 'id="zoomIn"' in page and 'id="zoomOut"' in page and 'id="zoomLevel"' in page
    assert 'aria-label="Map zoom"' in page
    assert "zoomAt(" in page and "startPinch" in page and "ZOOM_MAX" in page
    assert "revealFocus(" in page and "/api/map/focus" in page
    assert "Mini steps to reach this goal" in page
    assert "zoomCluster(" in page
    assert 'id="coachList"' in page
    assert "Coaches" in page
    assert "Coach Vik" not in page and 'data-id="sparring"' not in page
    assert 'data-id="onboarding"' in page and "Onboarding coach" in page
    assert "SourceList(" in page and "Looked at" in page
    assert "This coach" in page
    css = client.get("/static/chat.css").text
    assert "#161513" in css
    assert 'id="theme"' in page
    assert "localStorage" in page and "hmh-theme" in page
    assert "Looking at your notes…" in page
    assert "Checking recent work…" in page
    assert "Thinking…" in page
    assert "Connecting the dots…" in page
    assert "1400" in page
    assert 'id="coachSwitch"' in page
    assert "SWITCHING COACH" in page
    assert "Please wait. The new coach is getting ready." in page
    assert "Reading your work through this coach…" in page
    assert "Updating the plan, topics, and goal map…" in page
    assert "showCoachSwitch" in page and "hideCoachSwitch" in page
    assert ".coach-switch-spin" in page and "display: block" in page.split(".coach-switch-spin", 1)[1][:180]
    switch = page.split("async function chooseCoach", 1)[1].split("const FALLBACK_TOPICS", 1)[0]
    assert "showCoachSwitch(name)" in switch
    assert "hideCoachSwitch()" in switch
    assert "await Graph.load()" in switch
    stream = page.split("async function streamReply", 1)[1].split("function send", 1)[0]
    assert "revealReply" in stream
    assert "stopTyping(typing)" in stream
    assert "typing.remove()" not in stream
    assert "✦" not in page
    assert "backdrop-filter" not in page
    assert "backdrop-filter" not in css
    assert client.get("/assets/avatar").status_code == 200
    assert client.get("/favicon.ico").status_code == 200
    plan = client.get("/api/plan").json()
    assert "compact_text" in plan and "next_actions" in plan and "study" in plan
    assert plan["pack"] == "generalist-dev"
    assert plan["recommendations"]
    assert client.get("/api/study").status_code == 200
    assert client.get("/api/memory").json()["summary"] == ""
    assert client.get("/api/usage").json()["turns"] == 0
    graph = client.get("/api/graph").json()
    assert "nodes" in graph and "edges" in graph

    goal = client.post("/api/goals", json={"title": "Learn SQL window functions"}).json()
    checkin = {"note": "did 3 exercises", "self_rating": 3}
    assert client.post(f"/api/goals/{goal['id']}/checkins", json=checkin).status_code == 200
    assert client.post(f"/api/goals/{goal['id']}/status/done").json() == {"ok": True}
    assert client.get("/api/goals").json()[0]["status"] == "done"

    assert "window" in client.post("/api/chat", json={"text": "window functions?"}).text
    assert client.get("/api/usage").json()["turns"] == 1

    graph = client.get("/api/map?days=7").json()
    kinds = {n["kind"] for n in graph["nodes"]}
    assert {"goal", "focus"} <= kinds and graph["recent_days"] == 7

    listed = client.get("/api/personas").json()
    assert listed["current"] == "generalist-dev"
    assert [item["id"] for item in listed["personas"][:3]] == [
        "software-coach",
        "business-coach",
        "philosopher",
    ]
    chosen = client.post("/api/personas/business-coach").json()
    assert chosen["label"] == "Business coach"
    assert "customer value" in chosen["focus_areas"]
    business_plan = client.get("/api/plan").json()
    assert business_plan["pack"] == "business-coach"
    assert business_plan["recommendations"][0]["title"] != plan["recommendations"][0]["title"]
    assert client.get("/health").json()["pack"] == "business-coach"
    assert "Business coach" in client.post("/api/chat", json={"text": "What matters here?"}).text
    assert client.post("/api/personas/missing").status_code == 404
    assert "Business coach" in client.get("/").text


def test_concepts_goals_and_roadmap_api(settings, coach):
    client = TestClient(create_app(settings, coach))
    picks = client.get("/api/concepts?limit=12").json()
    assert len(picks) >= 10 and all(p["reasons"] for p in picks)
    name = picks[0]["name"]
    assert client.post("/api/concepts/feedback", json={"name": name, "status": "learned"}).status_code == 200
    assert name not in [p["name"] for p in client.get("/api/concepts").json()]
    assert client.post("/api/concepts/feedback", json={"name": name, "status": "x"}).status_code == 400

    list(coach.reply("I want to learn how database indexes work"))
    pending = client.get("/api/goals/proposals").json()
    assert len(pending) == 1
    accepted = client.post(f"/api/goals/proposals/{pending[0]['id']}/accept").json()
    assert accepted["status"] == "accepted"
    assert client.get("/api/goals/proposals").json() == []
    assert any("indexes" in g["title"] for g in client.get("/api/goals").json())
    assert client.post("/api/goals/proposals/nope/accept").status_code == 404

    list(coach.reply("My goal is to ship the roadmap page"))
    assert any(g["title"] == "Ship the roadmap page" for g in client.get("/api/goals").json())
    assert isinstance(client.get("/api/roadmap/changes").json(), list)


def test_today_view_and_tabs(settings, coach):
    client = TestClient(create_app(settings, coach))
    page = client.get("/").text
    assert 'data-view="today"' in page and 'id="today"' in page
    for view in ("today", "chat", "map", "notes"):
        assert f'<button type="button" data-view="{view}"' in page
    assert 'id="strip"' in page and 'id="tGoals"' in page and 'id="tNextTalk"' in page
    script = client.get("/static/today.js")
    assert script.status_code == 200 and "window.setView" in script.text
    assert client.get("/static/today.css").status_code == 200
    assert 'id="notes"' in page and 'id="sessionBar"' in page and 'id="tTopicForm"' in page
    assert "/api/sessions" in client.get("/static/notes.js").text
    assert 'id="settings"' in page and 'id="profileForm"' in page and 'id="railSearch"' in page
    assert 'class="dock"' in page and 'id="meAvatar"' in page
    assert "/api/profile" in client.get("/static/settings.js").text


def test_page_warns_when_the_code_changed_after_start(settings, coach, monkeypatch):
    import coach.web.app as web

    client = TestClient(create_app(settings, coach))
    assert "older code" not in client.get("/").text
    monkeypatch.setattr(web, "code_stamp", lambda: 9e12)
    assert "older code" in client.get("/").text
