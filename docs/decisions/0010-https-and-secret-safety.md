# 0010 HTTPS only, and secrets never reach the model or the page

Date: 2026-12-19 · Status: accepted

## Context

The coach reads project folders and notes and sends excerpts to a hosted model. A key
inside a `config.json` or a note would go to the model and could show up in a reply or
the file reader. The app ran on plain http, and the page could call any origin, so a
prompt-injected reply had a path to send data out.

## Decision

- `coach serve` runs TLS on 8443. Without `COACH_TLS_CERT`/`COACH_TLS_KEY` it makes a
  self-signed certificate for localhost, 127.0.0.1 and ::1 once with openssl, stored in
  `COACH_DATA_DIR/tls` (key 600). Port 8000 only redirects to https.
- The app redirects any plain-http request (`COACH_FORCE_HTTPS`, default on) and refuses
  Host headers outside `COACH_ALLOWED_HOSTS` (default 127.0.0.1, localhost), against DNS
  rebinding. HSTS only for real domain names (on localhost it would hit every local server).
- Headers: a Content-Security-Policy with `connect-src 'self'` and `frame-ancestors 'none'`,
  nosniff, DENY framing, no referrer, `no-store` on `/api/*`. The API docs pages are off.
- `coach/secrets.py`: secret files (.env*, credentials/secrets config files, keys, service
  accounts) are never indexed or readable; `redact` masks known secret values from the
  environment and `.env` plus common key formats. Every model call goes through
  `RedactingLLM` (prompt in, reply out, streaming-safe), and file summaries and `/api/read`
  are redacted.

## Consequences

- The browser warns once about the self-signed certificate; mkcert removes the warning.
- Inline scripts still need `'unsafe-inline'`; moving them to files would allow a stricter CSP.
