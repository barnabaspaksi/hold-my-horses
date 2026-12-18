# ADR 0003: Tool use as an optional provider capability

- Status: accepted
- Date: 2026-12-18

## Context
The coach should add topics to the learning graph while it talks (E1-07). That needs
tool calling, which works differently in every LLM API.

## Decision
- A second, optional Protocol `ToolUsingLLMProvider` in `providers/llm/base.py` with
  `stream_with_tools(system, messages, tools, run_tool)`. The provider owns the tool loop
  because the loop is API-specific; `coach.py` still sees only interfaces.
- `LLMProvider.stream` is unchanged. Providers without tools keep working; the coach then
  replies without tools and leaves the graph guidance out of the system prompt.
- Tools are plain JSON Schema dicts; `run_tool(name, args)` returns a dict and never raises
  (`coach.graph.tools.handle`).
- `anthropic`: manual streaming loop (text streams every round), tool inputs streamed with
  `eager_input_streaming`, at most 6 rounds; no tools run on `refusal` or `max_tokens` turns.
- `echo`: a fake call ("I want to learn X" adds X) so the flow works and is tested offline.

## Consequences
- New tool-capable providers (Ollama, E1-05) implement one extra method.
- Tool turns are not stored in conversation history, only the final text, like before.
