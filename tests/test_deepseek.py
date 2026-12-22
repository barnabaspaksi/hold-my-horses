import json
import ssl

import httpx
import pytest

from coach.domain import Message
from coach.providers.llm import deepseek
from coach.providers.llm.deepseek import DeepSeekProvider, read_env_file


def sse(*chunks: str) -> bytes:
    lines = [f"data: {json.dumps({'choices': [{'delta': {'content': c}}]})}\n\n" for c in chunks]
    return ("".join(lines) + "data: [DONE]\n\n").encode()


def test_streams_answer_and_sends_system_prompt(monkeypatch):
    monkeypatch.setenv("COACH_DEEPSEEK_API_KEY_HEADER", "Authorization")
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


def test_custom_api_key_header(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["headers"] = request.headers
        return httpx.Response(200, content=sse("ok"))

    monkeypatch.setenv("COACH_DEEPSEEK_API_KEY_HEADER", "api-key")
    client = httpx.Client(transport=httpx.MockTransport(handler))
    llm = DeepSeekProvider(api_key="subscription-key", client=client)

    assert "".join(llm.stream("system", [])) == "ok"
    assert seen["headers"]["api-key"] == "subscription-key"
    assert "authorization" not in seen["headers"]


def test_default_client_uses_system_trust_store(monkeypatch):
    ssl_context = object()
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    seen = {}

    def make_client(**kwargs):
        seen.update(kwargs)
        return client

    seen_protocol = {}

    def make_ssl_context(protocol):
        seen_protocol["value"] = protocol
        return ssl_context

    monkeypatch.setattr(deepseek.truststore, "SSLContext", make_ssl_context)
    monkeypatch.setattr(deepseek.httpx, "Client", make_client)

    DeepSeekProvider(api_key="sk-test")

    assert seen["verify"] is ssl_context
    assert seen_protocol["value"] == ssl.PROTOCOL_TLS_CLIENT
    assert seen["timeout"] == httpx.Timeout(10.0, read=120.0)


def test_http_error_is_shown_without_the_key():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, text="bad key")))
    out = "".join(DeepSeekProvider(api_key="sk-secret", client=client).stream("s", []))
    assert "401" in out and "sk-secret" not in out


def test_key_comes_from_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("COACH_DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(deepseek, "get_api_key", lambda provider: None)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError, match="exactly .env"):
        DeepSeekProvider()
    (tmp_path / ".env").write_text('# comment\nDEEPSEEK_API_KEY="sk-from-file"\n')
    assert read_env_file()["DEEPSEEK_API_KEY"] == "sk-from-file"
    assert DeepSeekProvider().api_key == "sk-from-file"


def test_keyring_key_is_used_when_no_environment_key(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("COACH_DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("COACH_DEEPSEEK_API_KEY_HEADER", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(deepseek, "get_api_key", lambda provider: "credential-key")

    assert DeepSeekProvider().api_key == "credential-key"
