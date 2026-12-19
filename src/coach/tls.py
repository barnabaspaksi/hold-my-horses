"""TLS for `coach serve`: the web UI runs on https only.

COACH_TLS_CERT and COACH_TLS_KEY point at your own certificate (for example one made
with mkcert, which browsers trust without a warning). Without them, a self-signed
certificate for localhost and 127.0.0.1 is made once with openssl and kept in
COACH_DATA_DIR/tls (the key is readable by you only).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from coach.config import Settings


def certificate(settings: Settings) -> tuple[Path, Path]:
    if settings.tls_cert and settings.tls_key:
        cert, key = Path(settings.tls_cert).expanduser(), Path(settings.tls_key).expanduser()
        if not cert.is_file() or not key.is_file():
            raise RuntimeError("COACH_TLS_CERT or COACH_TLS_KEY does not point at a file.")
        return cert, key
    folder = settings.data_dir.expanduser() / "tls"
    cert, key = folder / "localhost.crt", folder / "localhost.key"
    if cert.is_file() and key.is_file():
        return cert, key
    openssl = shutil.which("openssl")
    if not openssl:
        raise RuntimeError(
            "HTTPS needs a certificate: install openssl, or set COACH_TLS_CERT and COACH_TLS_KEY."
        )
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    subprocess.run(
        [
            openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "825",
            "-subj", "/CN=localhost",
            "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:::1",
            "-keyout", str(key), "-out", str(cert),
        ],
        check=True,
        capture_output=True,
    )  # fmt: skip
    key.chmod(0o600)
    return cert, key


def redirect_app(https_port: int):
    """A tiny ASGI app for the old http port: every request goes to the https address."""

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return
        headers = dict(scope.get("headers") or [])
        host = headers.get(b"host", b"127.0.0.1").decode("latin-1")
        host = host[: host.rfind("]") + 1] if host.startswith("[") else host.split(":")[0]
        if host not in {"127.0.0.1", "localhost", "[::1]"}:
            host = "127.0.0.1"
        path = scope.get("raw_path") or scope.get("path", "/").encode()
        query = scope.get("query_string") or b""
        target = f"https://{host}:{https_port}{path.decode('latin-1')}"
        if query:
            target += "?" + query.decode("latin-1")
        await send(
            {
                "type": "http.response.start",
                "status": 308,
                "headers": [(b"location", target.encode("latin-1")), (b"content-length", b"0")],
            }
        )
        await send({"type": "http.response.body", "body": b""})

    return app
