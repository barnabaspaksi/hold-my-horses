"""DeepSeek via its OpenAI-compatible Chat Completions API, streamed with httpx.

No extra dependency: httpx is already part of the core install.

Settings (env or the project's .env file):
  DEEPSEEK_API_KEY          required (COACH_DEEPSEEK_API_KEY also works)
  COACH_DEEPSEEK_MODEL      default deepseek-v4-pro (deepseek-flash is cheaper and faster)
  COACH_DEEPSEEK_BASE_URL   default https://api.deepseek.com
"""

import json
import os
from collections.abc import Iterator, Sequence
from pathlib import Path

import httpx

from coach.domain import Message

DEFAULT_MODEL = "deepseek-v4-pro"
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
        self.client = client or httpx.Client(timeout=httpx.Timeout(10.0, read=120.0))
        self.api_key = api_key or setting("DEEPSEEK_API_KEY", "COACH_DEEPSEEK_API_KEY")
        if not self.api_key:
            raise RuntimeError(
                "DeepSeek needs an API key: put DEEPSEEK_API_KEY=... in the .env file at the project "
                "root (the file must be named exactly .env), or set COACH_LLM_PROVIDER=echo to run offline."
            )
        self.model = model or setting("COACH_DEEPSEEK_MODEL", default=DEFAULT_MODEL)
        base = setting("COACH_DEEPSEEK_BASE_URL", default=DEFAULT_BASE_URL) or DEFAULT_BASE_URL
        self.url = base.rstrip("/") + "/chat/completions"

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        body = {
            "model": self.model,
            "stream": True,
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "text/event-stream"}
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
