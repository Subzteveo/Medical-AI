"""C5: every response carries browser hardening headers and a hashed inline CSP."""
import base64
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

import medical_ai.api as api
from medical_ai.engine import EvidenceEngine

TOKEN = "headers-test-token-" + ("H" * 40)
SECRET = "headers-session-secret-" + ("S" * 40)
BASELINE = {
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
}


def _configure(monkeypatch, fake_connector):
    monkeypatch.setenv(
        "MEDICAL_AI_PILOT_ACCESS_JSON",
        json.dumps({"participants": [{
            "participant_id": "headers-user",
            "credential_id": "headers-credential",
            "token_sha256": hashlib.sha256(TOKEN.encode("utf-8")).hexdigest(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "revoked": False,
        }]}),
    )
    monkeypatch.setenv("MEDICAL_AI_PILOT_SESSION_SECRET", SECRET)
    monkeypatch.setenv("MEDICAL_AI_PILOT_COOKIE_SECURE", "false")
    monkeypatch.setattr(api, "build_engine", lambda: EvidenceEngine(fake_connector))


def _inline_hashes(document: str, tag: str) -> set[str]:
    blocks = re.findall(rf"<{tag}>(.*?)</{tag}>", document, flags=re.DOTALL)
    assert blocks, f"no inline <{tag}> found"
    return {
        "'sha256-" + base64.b64encode(hashlib.sha256(block.encode("utf-8")).digest()).decode("ascii") + "'"
        for block in blocks
    }


def _responses(client):
    return {
        "/": client.get("/"),
        "/access/session": client.post("/access/session", json={"token": TOKEN}),
        "/v1/evidence/query": client.post("/v1/evidence/query", json={"question": "What evidence exists about treatment X?"}),
        "/health": client.get("/health"),
        "/health/ready": client.get("/health/ready"),
        "unknown": client.get("/no-such-route"),
    }


def test_headers_on_every_route(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector)
    for name, response in _responses(TestClient(api.app)).items():
        for header, value in BASELINE.items():
            assert response.headers.get(header) == value, (name, header)
        assert response.headers["content-security-policy"].startswith("default-src 'none'"), name


def test_app_policy_directives(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector)
    policy = TestClient(api.app).get("/").headers["content-security-policy"]
    directives = dict(part.strip().split(" ", 1) for part in policy.split(";") if part.strip())
    assert directives["default-src"] == "'none'"
    assert directives["connect-src"] == "'self'"
    assert directives["img-src"] == "'self'"
    assert directives["base-uri"] == "'none'"
    assert directives["form-action"] == "'self'"
    assert directives["frame-ancestors"] == "'none'"


def test_csp_hashes_match_current_inline_blocks(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector)
    policy = TestClient(api.app).get("/").headers["content-security-policy"]
    workbench = (api.STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for document in (workbench, api.ACCESS_PAGE):
        for token in _inline_hashes(document, "script"):
            assert token in policy.split("script-src", 1)[1].split(";", 1)[0]
        for token in _inline_hashes(document, "style"):
            assert token in policy.split("style-src", 1)[1].split(";", 1)[0]


def test_no_unsafe_inline_in_app_policy(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector)
    policy = TestClient(api.app).get("/").headers["content-security-policy"]
    assert "unsafe-inline" not in policy
    assert "unsafe-eval" not in policy
    assert "http:" not in policy and "https:" not in policy


def test_hsts_absent_without_proxy_and_present_with_proxy(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector)
    client = TestClient(api.app)
    assert "strict-transport-security" not in client.get("/health").headers
    monkeypatch.setenv("MEDICAL_AI_TRUSTED_PROXY_COUNT", "1")
    assert client.get("/health").headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"


def test_docs_policy_is_separate(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector)
    client = TestClient(api.app)
    app_policy = client.get("/").headers["content-security-policy"]
    client.post("/access/session", json={"token": TOKEN})
    docs = client.get("/docs")
    assert docs.status_code == 200
    docs_policy = docs.headers["content-security-policy"]
    assert "https://cdn.jsdelivr.net" in docs_policy
    assert "frame-ancestors 'none'" in docs_policy and "base-uri 'none'" in docs_policy
    assert "cdn.jsdelivr.net" not in app_policy
    for header, value in BASELINE.items():
        assert docs.headers.get(header) == value
