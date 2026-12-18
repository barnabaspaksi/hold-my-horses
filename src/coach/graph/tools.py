"""Tools a chat agent can call to change the learning graph.

This is the seam between the coach (chat) and the graph page. The coach:

1. passes ``TOOLS`` to its LLM as tool definitions (JSON Schema, Anthropic format;
   for OpenAI-style APIs use ``openai_tools()``),
2. when the model calls a tool, runs ``handle(store, name, arguments)`` and sends the
   returned dict back as the tool result.

``handle`` never raises on bad input: it returns ``{"ok": False, "error": "..."}`` so
the model can correct itself. The graph page updates by itself after every change.
Topics are addressed by name, because that is what a model knows.
"""

from __future__ import annotations

from typing import Any

from coach.domain import Topic, now
from coach.graph.suggest import suggest
from coach.store import GraphError, GraphStore

SOURCE = "chat"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "add_learning_topic",
        "description": (
            "Add a topic the person wants to learn to their learning graph, shown as an orb. "
            "Use short, specific names like 'SQL joins' or 'Docker networking'. If the topic "
            "already exists it is returned unchanged. Optionally link it to related existing "
            "or new topics."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Short topic name, max 80 characters."},
                "note": {
                    "type": "string",
                    "description": "Optional: why they want to learn it or what it covers.",
                },
                "related_to": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional: names of related topics to link to. Missing ones are created.",
                },
            },
            "required": ["name"],
        },
    },
    {
        "name": "log_learning",
        "description": (
            "Record that the person just studied, practised or discussed a topic. Topics studied "
            "often and recently are highlighted in the graph; old ones fade. Use weight 1 for an "
            "ordinary session, up to 5 for a long or deep one, below 1 for a brief mention."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Name of the topic. Created if missing."},
                "weight": {"type": "number", "minimum": 0.1, "maximum": 5, "default": 1},
                "note": {"type": "string", "description": "Optional: what was covered."},
            },
            "required": ["topic"],
        },
    },
    {
        "name": "link_topics",
        "description": "Link two existing topics in the learning graph because they are related.",
        "input_schema": {
            "type": "object",
            "properties": {"a": {"type": "string"}, "b": {"type": "string"}},
            "required": ["a", "b"],
        },
    },
    {
        "name": "get_learning_graph",
        "description": (
            "Read the person's learning graph: every topic with its status (Not started, "
            "Building, Strong, Fading), session count, days since last study, links, and "
            "suggested_next (ranked from the graph). Use it to suggest what to learn or revisit next."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
]


def openai_tools() -> list[dict[str, Any]]:
    """``TOOLS`` in OpenAI / OpenAI-compatible (Ollama, vLLM, ...) function format."""
    return [
        {
            "type": "function",
            "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]},
        }
        for t in TOOLS
    ]


def _topic_json(t: Topic, current) -> dict[str, Any]:
    days = None if t.last_at is None else round((current - t.last_at).total_seconds() / 86_400, 1)
    return {
        "name": t.name,
        "status": t.status.value,
        "level": round(t.level, 2),
        "sessions": t.session_count,
        "days_since_last": days,
        "note": t.note,
    }


def _ensure(store: GraphStore, name: Any, note: str = "") -> tuple[Topic, bool]:
    return store.add_topic(name, note=note, source=SOURCE)


def handle(store: GraphStore, name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if name == "add_learning_topic":
            topic, created = _ensure(store, args.get("name"), args.get("note") or "")
            related = args.get("related_to") or []
            if not isinstance(related, list):
                raise GraphError("related_to must be a list of topic names.")
            linked = []
            for other_name in related[:20]:
                other, _ = _ensure(store, other_name)
                if other.id != topic.id:
                    store.link(topic.id, other.id)
                    linked.append(other.name)
            return {"ok": True, "topic": topic.name, "created": created, "linked_to": linked}

        if name == "log_learning":
            topic, created = _ensure(store, args.get("topic"))
            weight = args.get("weight", 1)
            store.log_session(topic.id, weight=weight, note=args.get("note") or "", source=SOURCE)
            topic = store.topic(topic.id)
            return {
                "ok": True,
                "topic": topic.name,
                "created": created,
                "status": topic.status.value,
                "sessions": topic.session_count,
            }

        if name == "link_topics":
            a, b = store.find_topic(args.get("a") or ""), store.find_topic(args.get("b") or "")
            missing = [n for n, t in ((args.get("a"), a), (args.get("b"), b)) if t is None]
            if missing:
                raise GraphError(f"Unknown topic(s): {', '.join(map(str, missing))}. Add them first.")
            new = store.link(a.id, b.id)
            return {"ok": True, "linked": [a.name, b.name], "already_linked": not new}

        if name == "get_learning_graph":
            current = now()
            g = store.graph()
            names = {t.id: t.name for t in g.topics}
            return {
                "ok": True,
                "topics": [_topic_json(t, current) for t in g.topics],
                "links": [[names[a], names[b]] for a, b in g.links],
                "suggested_next": [{"topic": x.name, "why": x.reason} for x in suggest(g, current=current)],
            }

        return {"ok": False, "error": f"Unknown tool: {name}"}
    except GraphError as e:
        return {"ok": False, "error": str(e)}
