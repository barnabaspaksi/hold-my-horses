"""Keep secrets out of prompts, model replies and pages.

Two layers:
- secret files (.env, credentials, keys) are never indexed or read (``is_secret_file``);
- any text that goes to the model, comes back from it, or is shown in the page passes
  ``redact``, which replaces known secret values and common key formats with [redacted].

The API key itself is never put into a prompt, so the model cannot repeat it; redaction
is the second line for keys that sit inside notes or project files.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator, Sequence
from functools import lru_cache
from pathlib import Path

from coach.domain import Message

MASK = "[redacted]"

SECRET_NAMES = re.compile(
    r"^(\.env(\..*)?|\.envrc|\.npmrc|\.pypirc|\.netrc|\.pgpass|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?"
    r"|(credentials?|secrets?)(\.(json|ya?ml|toml|ini|cfg|conf|env|txt|csv|xml|properties))?"
    r"|.*service[-_]?account.*\.json|.*\.(pem|key|p12|pfx|keystore|jks))$",
    re.I,
)

_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{16,}"),  # DeepSeek, OpenAI, Anthropic
    re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"),  # Stripe
    re.compile(r"\bwhsec_[A-Za-z0-9]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    re.compile(r"\bre_[A-Za-z0-9]{8,}_[A-Za-z0-9]{16,}"),  # Resend
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),  # JWT
]
# key = value lines: keep the name, hide the value
_ASSIGN = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:api[_-]?key|secret|token|passwd|password|private[_-]?key)[A-Z0-9_]*)"
    r"(\s*[:=]\s*)(['\"]?)([^\s'\"]{8,})\3"
)
_SECRET_VAR = re.compile(r"(?i)(key|token|secret|password|passwd)")


def is_secret_file(path: Path | str) -> bool:
    return bool(SECRET_NAMES.match(Path(path).name))


@lru_cache(maxsize=1)
def _known_values() -> tuple[str, ...]:
    """Values of secret-looking settings in the environment and the project's .env."""
    values: set[str] = set()
    for name, value in os.environ.items():
        if _SECRET_VAR.search(name) and len(value) >= 12:
            values.add(value)
    env = Path(".env")
    try:
        for line in env.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            value = value.strip().strip("\"'")
            if sep and _SECRET_VAR.search(name) and len(value) >= 12:
                values.add(value)
    except OSError:
        pass
    return tuple(sorted(values, key=len, reverse=True))


def redact(text: str) -> str:
    if not text:
        return text
    for value in _known_values():
        if value in text:
            text = text.replace(value, MASK)
    for pattern in _PATTERNS:
        text = pattern.sub(MASK, text)
    return _ASSIGN.sub(lambda m: m.group(1) + m.group(2) + MASK, text)


class RedactingLLM:
    """Wraps an LLM provider: prompts go out redacted, replies come back redacted.

    Replies stream in chunks, so the tail of the buffer is held back until it can no
    longer be the start of a secret that continues in the next chunk.
    """

    HOLD = 160

    def __init__(self, inner) -> None:
        self.inner = inner
        self.name = inner.name

    def __getattr__(self, attr):  # model name, client and so on
        return getattr(self.inner, attr)

    def stream(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        clean = [m.model_copy(update={"content": redact(m.content)}) for m in messages]
        buffer = ""
        for chunk in self.inner.stream(redact(system), clean):
            buffer += chunk
            if len(buffer) > self.HOLD * 2:
                cut = len(buffer) - self.HOLD
                # cut at whitespace so a key is never split between two checks
                space = buffer.rfind(" ", 0, cut)
                newline = buffer.rfind("\n", 0, cut)
                cut = max(space, newline) + 1 if max(space, newline) > 0 else 0
                if cut:
                    out, buffer = redact(buffer[:cut]), buffer[cut:]
                    yield out
        if buffer:
            yield redact(buffer)
