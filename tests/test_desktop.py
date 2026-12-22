import json
import os
import threading

import httpx
import keyring

from coach import desktop
from coach.coach import _llm_provider_name
from coach.credentials import SERVICE_NAME, get_api_key, set_api_key
from coach.domain import Message
from coach.providers.llm.openai_compatible import OpenAICompatibleProvider


def test_preferences_save_folder_choices_without_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    choices = {"provider": "openai", "workspace": "C:/work", "notes": "C:/notes"}

    desktop.save_preferences(choices)

    assert desktop.load_preferences() == choices
    assert "api_key" not in json.loads(desktop.settings_path().read_text(encoding="utf-8"))


def test_configure_environment_uses_custom_gateway_and_local_data(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    desktop.configure_environment(
        {
            "provider": "openai",
            "model": "gateway-model",
            "base_url": "https://gateway.example/v1",
            "key_header": "api-key",
            "workspace": "C:/work",
            "notes": "C:/notes",
        }
    )

    assert os.environ["COACH_LLM_PROVIDER"] == "openai"
    assert os.environ["COACH_OPENAI_BASE_URL"] == "https://gateway.example/v1"
    assert os.environ["COACH_OPENAI_API_KEY_HEADER"] == "api-key"
    assert os.environ["COACH_DATA_DIR"] == str(tmp_path / "HoldMyHorses" / "data")


def test_configure_environment_defaults_openai_header_to_api_key(monkeypatch):
    desktop.configure_environment({"provider": "openai"})

    assert os.environ["COACH_OPENAI_API_KEY_HEADER"] == "api-key"


def test_openai_provider_recognizes_standard_api_key_environment_variable(monkeypatch):
    monkeypatch.delenv("COACH_OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("coach.credentials.get_api_key", lambda provider: None)

    assert _llm_provider_name("openai") == "openai"


def test_openai_compatible_stream_and_custom_header(monkeypatch):
    seen = {}
    header_name = "api-key"

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers[header_name]
        seen["authorization"] = request.headers.get("Authorization")
        seen["body"] = request.read().decode()
        return httpx.Response(
            200,
            content=b'data: {"choices":[{"delta":{"content":"Hi"}}]}\n\ndata: [DONE]\n\n',
        )

    monkeypatch.setenv("COACH_OPENAI_BASE_URL", "https://gateway.example/v1/")
    monkeypatch.setenv("COACH_OPENAI_MODEL", "custom-model")
    monkeypatch.setenv("COACH_OPENAI_API_KEY_HEADER", header_name)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatibleProvider(api_key="secret", client=client)

    assert "".join(provider.stream("system", [Message(role="user", content="hello")])) == "Hi"
    assert seen["url"] == "https://gateway.example/v1/chat/completions"
    assert seen["key"] == "secret"
    assert seen["authorization"] is None
    assert json.loads(seen["body"])["model"] == "custom-model"


def test_credential_store_uses_separate_provider_accounts(monkeypatch):
    seen = {}

    def save(service, user, password):
        seen.update(service=service, user=user, password=password)

    monkeypatch.setattr(keyring, "set_password", save)
    monkeypatch.setattr(keyring, "get_password", lambda service, user: seen["password"])

    set_api_key("openai", "secret")

    assert seen == {"service": SERVICE_NAME, "user": "openai", "password": "secret"}
    assert get_api_key("openai") == "secret"


def test_start_server_disables_console_logging(monkeypatch, tmp_path):
    import uvicorn

    class FakeRoot:
        def after(self, *_args):
            pass

    class FakeStatus:
        def configure(self, **_kwargs):
            pass

    class FakeServer:
        def __init__(self, config):
            self.config = config

        def run(self):
            pass

    class FakeThread:
        def __init__(self, **_kwargs):
            pass

        def start(self):
            pass

    config = {}
    monkeypatch.setattr("coach.config.get_settings", lambda: object())
    monkeypatch.setattr("coach.tls.certificate", lambda _settings: (tmp_path / "cert", tmp_path / "key"))
    monkeypatch.setattr("coach.web.app.create_app", lambda _settings: object())
    monkeypatch.setattr(uvicorn, "Config", lambda _app, **kwargs: config.update(kwargs))
    monkeypatch.setattr(uvicorn, "Server", FakeServer)
    monkeypatch.setattr(threading, "Thread", FakeThread)

    desktop.start_server(FakeRoot(), FakeStatus())

    assert config["log_config"] is None
    assert config["access_log"] is False
