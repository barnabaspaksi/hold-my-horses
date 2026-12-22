"""OpenAI-compatible Chat Completions endpoint, streamed with httpx."""

import json
import os
import ssl
from collections.abc import Iterator, Sequence

import httpx
import truststore

from coach.credentials import get_api_key
from coach.domain import Message


class OpenAICompatibleProvider:
    name = "openai"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        client: httpx.Client | None = None,
    ):
        self.model = model or os.getenv("COACH_OPENAI_MODEL", "gpt-4o")
        self.base_url = os.getenv("COACH_OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.api_key_header = os.getenv("COACH_OPENAI_API_KEY_HEADER", "Authorization")
        self.api_key = (
            api_key
            or os.getenv("COACH_OPENAI_API_KEY")
            or os.getenv("OPENAI_API_KEY")
            or get_api_key(self.name)
        )
        if not self.api_key:
            raise RuntimeError(
                "OpenAI-compatible provider needs a key; enter it in the desktop setup window."
            )
        self.client = client or httpx.Client(
            timeout=httpx.Timeout(10.0, read=120.0), verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        )

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        body = {
            "model": self.model,
            "stream": True,
            "messages": [{"role": "system", "content": system}]
            + [{"role": message.role, "content": message.content} for message in messages],
        }
        value = f"Bearer {self.api_key}" if self.api_key_header.lower() == "authorization" else self.api_key
        headers = {self.api_key_header: value, "Accept": "text/event-stream"}
        with self.client.stream(
            "POST",
            f"{self.base_url}/chat/completions",
            json=body,
            headers=headers,
        ) as response:
            if response.status_code != 200:
                response.read()
                yield (
                    f"(OpenAI-compatible endpoint returned HTTP {response.status_code}: "
                    f"{response.text[:300]})"
                )
                return
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                for choice in json.loads(data).get("choices", []):
                    text = (choice.get("delta") or {}).get("content")
                    if text:
                        yield text
