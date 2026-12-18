"""JSON API for the graph page, included under /api/graph by web/app.py.

Writes need the header ``X-Coach: 1``. Browsers cannot send a custom header cross-site
without a CORS preflight, which this server never allows, so other websites cannot change
the graph through the local server.
"""

from __future__ import annotations

import asyncio
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from coach.domain import LearningGraph, StudySession, Topic, TopicDetail
from coach.graph.suggest import Suggestion, suggest
from coach.store import GraphError, GraphStore

router = APIRouter(prefix="/api/graph")


def get_store(request: Request) -> GraphStore:
    return request.app.state.graph_store


def require_write_header(request: Request) -> None:
    if request.headers.get("x-coach") != "1":
        raise HTTPException(status_code=403, detail="Missing X-Coach header.")


def _bad(e: GraphError) -> HTTPException:
    code = 404 if "does not exist" in str(e) else 400
    return HTTPException(status_code=code, detail=str(e))


class NewTopic(BaseModel):
    name: str = Field(max_length=200)
    note: str = Field(default="", max_length=4000)


class TopicChange(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=4000)


class NewLink(BaseModel):
    a: int
    b: int


class NewSession(BaseModel):
    weight: float = 1.0
    note: str = Field(default="", max_length=4000)


Write = Depends(require_write_header)
Store = Annotated[GraphStore, Depends(get_store)]


@router.get("")
def read_graph(store: Store) -> LearningGraph:
    return store.graph()


@router.get("/suggestions")
def suggestions(store: Store, limit: int = 3) -> list[Suggestion]:
    """What to learn next, worked out from the graph (Fading near Strong, next steps, streaks)."""
    return suggest(store.graph(), limit=max(1, min(limit, 10)))


@router.get("/topics/{topic_id}")
def read_topic(topic_id: int, store: Store) -> TopicDetail:
    try:
        return store.detail(topic_id)
    except GraphError as e:
        raise _bad(e) from None


@router.post("/topics", dependencies=[Write])
def add_topic(body: NewTopic, store: Store) -> dict:
    try:
        topic, created = store.add_topic(body.name, note=body.note)
    except GraphError as e:
        raise _bad(e) from None
    return {"topic": topic.model_dump(mode="json"), "created": created}


@router.patch("/topics/{topic_id}", dependencies=[Write])
def change_topic(topic_id: int, body: TopicChange, store: Store) -> dict:
    try:
        topic: Topic = store.update_topic(topic_id, name=body.name, note=body.note)
    except GraphError as e:
        raise _bad(e) from None
    return {"topic": topic.model_dump(mode="json")}


@router.delete("/topics/{topic_id}", dependencies=[Write])
def delete_topic(topic_id: int, store: Store) -> dict:
    try:
        store.delete_topic(topic_id)
    except GraphError as e:
        raise _bad(e) from None
    return {"ok": True}


@router.post("/links", dependencies=[Write])
def add_link(body: NewLink, store: Store) -> dict:
    try:
        return {"created": store.link(body.a, body.b)}
    except GraphError as e:
        raise _bad(e) from None


@router.delete("/links/{a}/{b}", dependencies=[Write])
def remove_link(a: int, b: int, store: Store) -> dict:
    store.unlink(a, b)
    return {"ok": True}


@router.post("/topics/{topic_id}/sessions", dependencies=[Write])
def log_session(topic_id: int, body: NewSession, store: Store) -> dict:
    try:
        session: StudySession = store.log_session(topic_id, weight=body.weight, note=body.note)
    except GraphError as e:
        raise _bad(e) from None
    return {"session": session.model_dump(mode="json")}


@router.get("/events")
async def events(request: Request, store: Store) -> StreamingResponse:
    """Server-sent events: one ``data:`` line per change, so the page redraws live.

    Covers writes in this process (the coach, the page itself) and, by watching SQLite's
    data_version, writes from other processes such as ``coach graph add``.
    """
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict] = asyncio.Queue()
    unsubscribe = store.subscribe(lambda ev: loop.call_soon_threadsafe(queue.put_nowait, ev))

    async def stream():
        version = store.data_version()
        idle = 0.0
        try:
            yield "retry: 2000\n\n"
            while not await request.is_disconnected():
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=1.5)
                    yield f"data: {json.dumps(ev)}\n\n"
                    idle = 0.0
                    continue
                except TimeoutError:
                    idle += 1.5
                now_version = store.data_version()
                if now_version != version:
                    version = now_version
                    yield 'data: {"kind": "external"}\n\n'
                    idle = 0.0
                elif idle >= 15:
                    yield ": keep-alive\n\n"
                    idle = 0.0
        finally:
            unsubscribe()

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})
