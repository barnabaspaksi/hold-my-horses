import pytest

from coach.context.base import ContextSource
from coach.plugins import REGISTRY, PluginError, Registry
from coach.providers.llm.base import LLMProvider
from coach.providers.voice.base import STTProvider, TTSProvider


def test_builtins_satisfy_interfaces(tmp_path):
    assert isinstance(REGISTRY.create("llm", "echo"), LLMProvider)
    assert isinstance(REGISTRY.create("stt", "browser"), STTProvider)
    assert isinstance(REGISTRY.create("tts", "browser"), TTSProvider)
    assert isinstance(REGISTRY.create("context", "folder", tmp_path), ContextSource)
    assert isinstance(REGISTRY.create("context", "git", tmp_path), ContextSource)
    assert isinstance(REGISTRY.create("context", "vault", tmp_path), ContextSource)


def test_register_custom_provider():
    class Shout:
        name = "shout"

        def stream(self, system, messages):
            yield messages[-1].content.upper()

    reg = Registry()
    reg.register("llm", "shout", Shout)
    assert "shout" in reg.names("llm")
    assert isinstance(reg.create("llm", "shout"), LLMProvider)


def test_unknown_plugin_lists_alternatives():
    with pytest.raises(PluginError, match="echo"):
        REGISTRY.load("llm", "nope")
