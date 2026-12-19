from pathlib import Path

from fastapi.testclient import TestClient

from coach.domain import Message
from coach.secrets import RedactingLLM, is_secret_file, redact
from coach.web.app import create_app

FAKE_KEY = "sk-" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6"


def test_secret_files_are_skipped():
    secret = [".env", ".env.local", "credentials.json", "secrets.yaml", "id_ed25519", "server.pem", "x.key"]
    for name in secret + ["my-service-account-prod.json", ".npmrc"]:
        assert is_secret_file(Path("proj") / name), name
    for name in ["Secrets.md", "notes.md", "app.py", "config.toml", "keyboard.md"]:
        assert not is_secret_file(Path("proj") / name), name


def test_redact_common_formats():
    text = (
        f"key {FAKE_KEY} and stripe sk_live_{'x' * 24} and ghp_{'A' * 36} and AKIA{'B' * 16}\n"
        'DEEPSEEK_API_KEY="abcdefgh12345678"\npassword: hunter2hunter2\n'
        "-----BEGIN PRIVATE KEY-----\nMIIB\n-----END PRIVATE KEY-----"
    )
    out = redact(text)
    assert FAKE_KEY not in out and "sk_live_" not in out and "ghp_" not in out and "AKIA" not in out
    assert "DEEPSEEK_API_KEY=" in out and "abcdefgh12345678" not in out and "hunter2" not in out
    assert "MIIB" not in out
    assert redact("plain text about secrets and tokens") == "plain text about secrets and tokens"


class Leaky:
    name = "leaky"

    def __init__(self):
        self.seen = []

    def stream(self, system, messages):
        self.seen.append(system + " ".join(m.content for m in messages))
        # the key arrives split across chunks
        yield "Sure, the key is " + FAKE_KEY[:10]
        yield FAKE_KEY[10:] + " and that is all. " + "more words " * 40


def test_wrapped_model_never_sees_or_says_a_key():
    inner = Leaky()
    llm = RedactingLLM(inner)
    asked = [Message(role="user", content=f"note: {FAKE_KEY}")]
    reply = "".join(llm.stream(f"system with {FAKE_KEY}", asked))
    assert FAKE_KEY not in inner.seen[0]
    assert FAKE_KEY not in reply and "[redacted]" in reply and reply.endswith("more words ")


def test_coach_wraps_its_model(coach):
    assert isinstance(coach.llm, RedactingLLM) and coach.llm.name == "echo"


def test_security_headers_and_hosts(settings, coach):
    client = TestClient(create_app(settings, coach))
    res = client.get("/")
    csp = res.headers["content-security-policy"]
    assert "connect-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert res.headers["x-frame-options"] == "DENY" and res.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/goals").headers["cache-control"] == "no-store"
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/docs").status_code == 404


def test_http_is_redirected_to_https(settings, coach):
    settings.force_https = True
    client = TestClient(create_app(settings, coach), base_url="http://127.0.0.1:8443")
    res = client.get("/api/goals?x=1", follow_redirects=False)
    assert res.status_code == 308 and res.headers["location"] == "https://127.0.0.1:8443/api/goals?x=1"
    secure = TestClient(create_app(settings, coach), base_url="https://127.0.0.1:8443")
    ok = secure.get("/health")
    assert ok.status_code == 200 and "strict-transport-security" not in ok.headers  # no HSTS for IPs


def test_read_endpoint_redacts_and_refuses_secret_files(settings, coach, tmp_path):
    notes = Path(settings.notes)
    (notes / "keys.md").write_text(f"my key: {FAKE_KEY}\n")
    (notes / "credentials.json").write_text('{"k": "v"}')
    settings.context_sources = f"folder:{notes}"
    client = TestClient(create_app(settings, coach))
    from coach.coach import default_context_sources

    coach.sources = default_context_sources(settings)
    body = client.get("/api/read", params={"path": "keys.md"})
    assert body.status_code == 200, body.text
    assert FAKE_KEY not in body.json()["text"] and "[redacted]" in body.json()["text"]
    assert client.get("/api/read", params={"path": "credentials.json"}).status_code == 404
