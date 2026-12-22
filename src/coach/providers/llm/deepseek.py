"""DeepSeek via its OpenAI-compatible Chat Completions API, streamed with httpx.

No extra dependency: httpx is already part of the core install.

Settings (env or the project's .env file):
  DEEPSEEK_API_KEY          required (COACH_DEEPSEEK_API_KEY also works)
  COACH_DEEPSEEK_API_KEY_HEADER default Authorization; custom endpoints can use api-key
  COACH_DEEPSEEK_MODEL      default deepseek-flash (deepseek-v4-pro costs about 4x more and is slower)
  COACH_DEEPSEEK_THINKING   default off; "on" lets the model think first (slower, billed as output)
  COACH_DEEPSEEK_MAX_TOKENS default 900, the longest reply in tokens
  COACH_DEEPSEEK_BASE_URL   default https://api.deepseek.com

Cost: DeepSeek bills a repeated prompt start (cache hit) at about 1/50 of a new one, so
callers keep the stable part of the system prompt first and the per-turn part last.
"""

import json
import os
import ssl
from collections.abc import Iterator, Sequence
from pathlib import Path

import httpx
import truststore

from coach.credentials import get_api_key
from coach.domain import Message

DEFAULT_MODEL = "deepseek-flash"
DEFAULT_MAX_TOKENS = 900
DEFAULT_BASE_URL = "https://api.deepseek.com"


def read_env_file(path: Path = Path(".env")) -> dict[str, str]:
    """Minimal KEY=VALUE reader, so values in .env work without exporting them."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    return values


def setting(*names: str, default: str | None = None) -> str | None:
    """First value found for any of ``names`` in the environment, then in .env."""
    file_values: dict[str, str] | None = None
    for name in names:
        if os.getenv(name):
            return os.environ[name]
    for name in names:
        file_values = read_env_file() if file_values is None else file_values
        if file_values.get(name):
            return file_values[name]
    return default


class DeepSeekProvider:
    name = "deepseek"

    def __init__(
        self, model: str | None = None, api_key: str | None = None, client: httpx.Client | None = None
    ) -> None:
        self.client = client or httpx.Client(
            timeout=httpx.Timeout(10.0, read=120.0), verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        )
        self.api_key = (
            api_key or setting("DEEPSEEK_API_KEY", "COACH_DEEPSEEK_API_KEY") or get_api_key("deepseek")
        )
        if not self.api_key:
            raise RuntimeError(
                "DeepSeek needs an API key: put DEEPSEEK_API_KEY=... in the .env file at the project "
                "root (the file must be named exactly .env), or set COACH_LLM_PROVIDER=echo to run offline."
            )
        self.model = model or setting("COACH_DEEPSEEK_MODEL", default=DEFAULT_MODEL)
        self.api_key_header = setting("COACH_DEEPSEEK_API_KEY_HEADER", default="Authorization")
        base = setting("COACH_DEEPSEEK_BASE_URL", default=DEFAULT_BASE_URL) or DEFAULT_BASE_URL
        self.url = base.rstrip("/") + "/chat/completions"
        thinking = setting("COACH_DEEPSEEK_THINKING", default="off") or "off"
        self.thinking = thinking.lower() in {"on", "1", "true"}
        try:
            self.max_tokens = int(setting("COACH_DEEPSEEK_MAX_TOKENS", default="") or DEFAULT_MAX_TOKENS)
        except ValueError:
            self.max_tokens = DEFAULT_MAX_TOKENS

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        body = {
            "model": self.model,
            "stream": True,
            # Thinking is on by default at DeepSeek: hidden tokens that are billed and waited for.
            "thinking": {"type": "enabled" if self.thinking else "disabled"},
            "max_tokens": self.max_tokens,
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
        }
        api_key_value = (
            f"Bearer {self.api_key}" if self.api_key_header.lower() == "authorization" else self.api_key
        )
        headers = {self.api_key_header: api_key_value, "Accept": "text/event-stream"}
        with self.client.stream("POST", self.url, json=body, headers=headers) as resp:
            if resp.status_code != 200:
                resp.read()
                # Never echo the request (it carries the key); the error body is safe to show.
                yield f"(DeepSeek returned HTTP {resp.status_code}: {resp.text[:300]})"
                return
            for line in resp.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                for choice in json.loads(data).get("choices", []):
                    # Only the answer; ``reasoning_content`` (thinking) is not shown to the user.
                    text = (choice.get("delta") or {}).get("content")
                    if text:
                        yield text
