"""HTTP security for the web app: HTTPS only, known hosts only, strict browser headers.

- Requests for another Host are refused, so a web page on another domain cannot reach
  this server through DNS rebinding and read notes or goals.
- Plain http is redirected to https (the server itself runs TLS, see coach/tls.py).
- The Content-Security-Policy lets the page talk only to this server: even if a model
  reply or a note tried to make the page send data elsewhere, the browser blocks it.
- HSTS is sent only for real domain names: on "localhost" it would force https on every
  other local dev server in the browser too.
"""

from __future__ import annotations

import ipaddress

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, RedirectResponse

from coach.config import Settings

CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'unsafe-inline'",  # the page still has inline scripts
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data:",
        "connect-src 'self'",
        "media-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def _host(request: Request) -> str:
    host = request.headers.get("host", "")
    if host.startswith("["):  # [::1]:8443
        return host[1 : host.find("]")]
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def install(app: FastAPI, settings: Settings) -> None:
    allowed = {h.strip().lower() for h in settings.allowed_hosts.split(",") if h.strip()}

    @app.middleware("http")
    async def security(request: Request, call_next):
        host = _host(request).lower()
        if allowed and "*" not in allowed and host not in allowed:
            return PlainTextResponse("Unknown host.", status_code=400)
        if settings.force_https and request.url.scheme != "https":
            return RedirectResponse(str(request.url.replace(scheme="https")), status_code=308)
        response = await call_next(request)
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.scheme == "https" and host != "localhost" and not _is_ip(host):
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response
