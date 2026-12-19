import json

import httpx
import pytest

from coach.domain import Message
from coach.providers.llm.deepseek import DeepSeekProvider, read_env_file


def sse(*chunks: str) -> bytes:
    lines = [f"data: {json.dumps({'choices': [{'delta': {'content': c}}]})}\n\n" for c in chunks]
    return ("".join(lines) + "data: [DONE]\n\n").encode()


def test_streams_answer_and_sends_system_prompt():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=sse("Hello", " there"))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    llm = DeepSeekProvider(model="deepseek-flash", api_key="sk-test", client=client)
    out = "".join(llm.stream("You are Ren.", [Message(role="user", content="hi")]))
    assert out == "Hello there"
    assert seen["auth"] == "Bearer sk-test"
    assert seen["body"]["model"] == "deepseek-flash" and seen["body"]["stream"] is True
    assert seen["body"]["thinking"] == {"type": "disabled"} and seen["body"]["max_tokens"] == 900
    assert seen["body"]["messages"][0] == {"role": "system", "content": "You are Ren."}


def test_http_error_is_shown_without_the_key():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, text="bad key")))
    out = "".join(DeepSeekProvider(api_key="sk-secret", client=client).stream("s", []))
    assert "401" in out and "sk-secret" not in out


def test_key_comes_from_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("COACH_DEEPSEEK_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError, match="exactly .env"):
        DeepSeekProvider()
    (tmp_path / ".env").write_text('# comment\nDEEPSEEK_API_KEY="sk-from-file"\n')
    assert read_env_file()["DEEPSEEK_API_KEY"] == "sk-from-file"
    assert DeepSeekProvider().api_key == "sk-from-file"
