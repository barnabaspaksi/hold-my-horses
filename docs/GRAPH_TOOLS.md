# Graph tools for the coach

The coach changes the learning graph by giving the model four tools and running them
with `handle()`. Topics are addressed by name. Decision record: [ADR 0002](decisions/0002-learning-graph.md).

```python
from coach.graph import tools
from coach.store import GraphStore

store = GraphStore(settings.db_path)

# Anthropic Messages API
response = client.messages.create(model=..., tools=tools.TOOLS, messages=...)
for block in response.content:
    if block.type == "tool_use":
        result = tools.handle(store, block.name, block.input)
        # reply with {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result)}

# OpenAI-compatible APIs (Ollama, vLLM, ...)
tools.openai_tools()
```

`handle()` never raises for bad input: it returns `{"ok": false, "error": "..."}` so the
model can retry. The graph page updates by itself.

| Tool | Arguments | What it does |
|---|---|---|
| `add_learning_topic` | `name`, `note?`, `related_to?: [names]` | Adds an orb (or returns the existing one) and links it to related topics, creating those if needed. |
| `log_learning` | `topic`, `weight?` (0.1–5, default 1), `note?` | Records a study session; the orb gets stronger. Creates the topic if missing. |
| `link_topics` | `a`, `b` | Links two existing topics. |
| `get_learning_graph` | — | Every topic with status, level, sessions, days since last study, plus links. |

Topics the coach adds get a dashed blue ring in the page until the user opens them.

Suggested system prompt lines:

> When the user says they want to learn something, call `add_learning_topic` with a short,
> specific name and link it to related topics. When you help them study a topic, call
> `log_learning`. Before suggesting what to learn next, call `get_learning_graph` and prefer
> topics that are Fading or Not started and linked to their Strong ones.

Try the tools without the coach: `uv run coach graph --help`.
