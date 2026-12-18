import json
from types import SimpleNamespace

import pytest

from coach.coach import GRAPH_GUIDANCE, Coach, build_system_prompt
from coach.domain import Message
from coach.providers.llm.base import ToolUsingLLMProvider


def test_echo_coach_adds_learning_topic(coach):
    assert coach.uses_tools
    reply = "".join(coach.reply("I want to learn SQL window functions."))
    assert 'Added "SQL window functions"' in reply
    topic = coach.graph.find_topic("sql window functions")
    assert topic is not None and topic.source == "chat"


def test_events_reach_graph_listeners(coach):
    events = []
    coach.graph.subscribe(events.append)
    "".join(coach.reply("help me learn about Docker networking"))
    assert events == [{"kind": "topic_added", "topic_id": events[0]["topic_id"], "source": "chat"}]


def test_plain_messages_add_nothing(coach):
    "".join(coach.reply("How do I test this?"))
    assert coach.graph.graph().topics == []


def test_provider_without_tools_still_works(settings):
    class Plain:
        name = "plain"

        def stream(self, system, messages):
            assert GRAPH_GUIDANCE not in system
            yield "hello"

    coach = Coach(settings, llm=Plain())
    assert not coach.uses_tools
    assert "".join(coach.reply("I want to learn Rust")) == "hello"
    assert coach.graph.graph().topics == []


def test_system_prompt_mentions_graph_only_with_tools(coach):
    with_tools = build_system_prompt(coach.persona, [], [], "Mira", uses_graph=True)
    assert "add_learning_topic" in with_tools
    assert "add_learning_topic" not in build_system_prompt(coach.persona, [], [], "Mira")


# --- Anthropic provider tool loop, against a fake client (offline) ---------------


class FakeStream:
    def __init__(self, text, final):
        self.text_stream = iter(text)
        self._final = final

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self._final


def block(**kw):
    return SimpleNamespace(**kw)


def make_provider(rounds):
    anthropic_mod = pytest.importorskip("coach.providers.llm.anthropic")
    calls = []

    def stream(**kwargs):
        calls.append(kwargs)
        text, final = rounds[len(calls) - 1]
        return FakeStream(text, final)

    provider = anthropic_mod.AnthropicProvider.__new__(anthropic_mod.AnthropicProvider)
    provider.model, provider.effort = "claude-opus-5-5", "medium"
    provider.client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    return provider, calls


def test_anthropic_tool_loop_runs_tools_and_streams_text():
    tool_call = block(type="tool_use", id="toolu_1", name="add_learning_topic", input={"name": "CTEs"})
    rounds = [
        (["Let me add that."], block(stop_reason="tool_use", content=[block(type="text"), tool_call])),
        (["Added CTEs."], block(stop_reason="end_turn", content=[block(type="text")])),
    ]
    provider, calls = make_provider(rounds)
    assert isinstance(provider, ToolUsingLLMProvider)
    ran = []

    def run_tool(name, args):
        ran.append((name, args))
        return {"ok": True, "topic": "CTEs"}

    tools = [{"name": "add_learning_topic", "description": "x", "input_schema": {"type": "object"}}]
    out = "".join(
        provider.stream_with_tools("sys", [Message(role="user", content="learn CTEs")], tools, run_tool)
    )
    assert out == "Let me add that.\n\nAdded CTEs."
    assert ran == [("add_learning_topic", {"name": "CTEs"})]
    assert calls[0]["tools"][0]["eager_input_streaming"] is True
    assert calls[0]["fallbacks"] == "default"
    result_msg = calls[1]["messages"][-1]
    assert result_msg["role"] == "user"
    assert result_msg["content"][0]["tool_use_id"] == "toolu_1"
    assert json.loads(result_msg["content"][0]["content"]) == {"ok": True, "topic": "CTEs"}
    assert result_msg["content"][0]["is_error"] is False


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_anthropic_tool_loop_never_runs_tools_on_cut_turns(stop):
    tool_call = block(type="tool_use", id="toolu_1", name="add_learning_topic", input={"name": "X"})
    provider, calls = make_provider([([], block(stop_reason=stop, content=[tool_call]))])
    ran = []
    out = "".join(provider.stream_with_tools("s", [], [], lambda n, a: ran.append(n) or {"ok": True}))
    assert ran == [] and len(calls) == 1 and out.strip()
