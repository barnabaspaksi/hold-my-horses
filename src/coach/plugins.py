"""One registry for every code plug-in kind.

Built-ins are registered lazily by dotted path so optional dependencies (e.g.
the anthropic SDK) are only imported when that provider is selected. External
packages add plug-ins with entry points in the groups ``coach.<kind>``.
"""

from collections.abc import Callable
from importlib import import_module
from importlib.metadata import entry_points
from typing import Any

KINDS = ("llm", "stt", "tts", "context")

BUILTINS: dict[str, dict[str, str]] = {
    "llm": {
        "echo": "coach.providers.llm.echo:EchoProvider",
        "anthropic": "coach.providers.llm.anthropic:AnthropicProvider",
        "deepseek": "coach.providers.llm.deepseek:DeepSeekProvider",
        "openai": "coach.providers.llm.openai_compatible:OpenAICompatibleProvider",
    },
    "stt": {"browser": "coach.providers.voice.browser:BrowserSTT"},
    "tts": {"browser": "coach.providers.voice.browser:BrowserTTS"},
    "context": {
        "folder": "coach.context.folder:FolderSource",
        "git": "coach.context.git:GitSource",
        "vault": "coach.context.vault:VaultSource",
    },
}


class PluginError(LookupError):
    pass


class Registry:
    def __init__(self) -> None:
        self._targets: dict[str, dict[str, str | Callable[..., Any]]] = {
            kind: dict(BUILTINS.get(kind, {})) for kind in KINDS
        }
        self._discovered = False

    def register(self, kind: str, name: str, target: str | Callable[..., Any]) -> None:
        if kind not in self._targets:
            raise PluginError(f"unknown plug-in kind {kind!r}; expected one of {KINDS}")
        self._targets[kind][name] = target

    def discover(self) -> None:
        """Load third-party plug-ins declared as entry points."""
        if self._discovered:
            return
        for kind in KINDS:
            for ep in entry_points(group=f"coach.{kind}"):
                self._targets[kind].setdefault(ep.name, ep.value)
        self._discovered = True

    def names(self, kind: str) -> list[str]:
        self.discover()
        return sorted(self._targets[kind])

    def load(self, kind: str, name: str) -> Callable[..., Any]:
        self.discover()
        try:
            target = self._targets[kind][name]
        except KeyError:
            raise PluginError(
                f"no {kind} plug-in named {name!r}; available: {', '.join(self.names(kind))}"
            ) from None
        if isinstance(target, str):
            module, _, attr = target.partition(":")
            try:
                target = getattr(import_module(module), attr)
            except ImportError as exc:
                raise PluginError(
                    f"{kind} plug-in {name!r} needs an optional dependency: {exc}. "
                    f"Try `uv sync --extra {name}`."
                ) from exc
        return target

    def create(self, kind: str, name: str, *args: Any, **kwargs: Any) -> Any:
        return self.load(kind, name)(*args, **kwargs)


REGISTRY = Registry()
