"""C6: token-bucket rate limits on sign-in (per client) and queries (per participant)."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

import medical_ai.api as api
from medical_ai.engine import EvidenceEngine
from medical_ai.ratelimit import (
    RateLimitPolicy,
    TokenBucketLimiter,
    client_ip_key,
    participant_key,
)

TOKEN_A = "ratelimit-token-a-" + ("A" * 40)
TOKEN_B = "ratelimit-token-b-" + ("B" * 40)
SECRET = "ratelimit-session-secret-" + ("S" * 40)
QUESTION = {"question": "What evidence exists about treatment X?"}


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _request(host="203.0.113.9", forwarded=None, participant=None):
    headers = {} if forwarded is None else {"x-forwarded-for": forwarded}
    return SimpleNamespace(
        client=SimpleNamespace(host=host),
        headers=headers,
        state=SimpleNamespace(pilot_participant_id=participant),
    )


def _ip_key(host: str) -> str:
    return "ip:" + hashlib.sha256(host.encode("utf-8")).hexdigest()[:32]


def test_capacity_then_denied_then_refill_restores():
    clock = FakeClock()
    limiter = TokenBucketLimiter(RateLimitPolicy(capacity=3, refill_per_second=1.0), clock=clock)
    assert [limiter.acquire("k").allowed for _ in range(3)] == [True, True, True]
    denied = limiter.acquire("k")
    assert denied.allowed is False and denied.retry_after_seconds >= 1
    clock.now += 1.0
    assert limiter.acquire("k").allowed is True
    assert limiter.acquire("k").allowed is False


def test_keys_are_independent():
    limiter = TokenBucketLimiter(RateLimitPolicy(capacity=1, refill_per_second=0.01), clock=FakeClock())
    assert limiter.acquire("a").allowed is True
    assert limiter.acquire("a").allowed is False
    assert limiter.acquire("b").allowed is True


def test_eviction_keeps_key_count_bounded_and_prefers_idle_full_buckets():
    clock = FakeClock()
    limiter = TokenBucketLimiter(RateLimitPolicy(capacity=2, refill_per_second=0.001), clock=clock, max_keys=3)
    limiter.acquire("busy")
    limiter.acquire("busy")  # exhausted and least recently used
    limiter.acquire("idle-1")
    limiter.acquire("idle-2")
    clock.now += 1500  # idle buckets are full again; busy has 1.5 of 2 tokens
    limiter.acquire("new")  # must evict a full idle bucket, not the partly drained oldest one
    assert len(limiter) == 3
    assert "busy" in limiter and "new" in limiter and "idle-1" not in limiter
    assert limiter.acquire("busy").allowed is True
    assert limiter.acquire("busy").allowed is False  # its drained state survived eviction


def test_eviction_falls_back_to_least_recently_used():
    limiter = TokenBucketLimiter(RateLimitPolicy(capacity=2, refill_per_second=0.001), clock=FakeClock(), max_keys=2)
    limiter.acquire("first")
    limiter.acquire("second")
    limiter.acquire("third")  # nothing is full, so the oldest goes
    assert len(limiter) == 2 and "first" not in limiter


def test_spoofed_forwarded_for_ignored_without_trusted_proxy():
    request = _request(host="203.0.113.9", forwarded="198.51.100.1")
    assert client_ip_key(request, 0) == _ip_key("203.0.113.9")


def test_trusted_proxy_count_selects_forwarded_hop():
    request = _request(host="10.0.0.2", forwarded="198.51.100.1, 10.0.0.3")
    assert client_ip_key(request, 1) == _ip_key("10.0.0.3")
    assert client_ip_key(request, 2) == _ip_key("198.51.100.1")


def test_invalid_or_missing_forwarded_value_falls_back_to_peer():
    assert client_ip_key(_request(host="10.0.0.2", forwarded="not-an-ip"), 1) == _ip_key("10.0.0.2")
    assert client_ip_key(_request(host="10.0.0.2"), 1) == _ip_key("10.0.0.2")
    assert client_ip_key(_request(host="10.0.0.2", forwarded="198.51.100.1"), 2) == _ip_key("10.0.0.2")


def test_participant_key():
    assert participant_key(_request(participant="pilot-7")) == "participant:pilot-7"


def _participant(pid, token):
    return {
        "participant_id": pid,
        "credential_id": pid + "-credential",
        "token_sha256": hashlib.sha256(token.encode("utf-8")).hexdigest(),
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "revoked": False,
    }


def _configure(monkeypatch, fake_connector, **env):
    monkeypatch.setenv(
        "MEDICAL_AI_PILOT_ACCESS_JSON",
        json.dumps({"participants": [_participant("rl-a", TOKEN_A), _participant("rl-b", TOKEN_B)]}),
    )
    monkeypatch.setenv("MEDICAL_AI_PILOT_SESSION_SECRET", SECRET)
    monkeypatch.setenv("MEDICAL_AI_PILOT_COOKIE_SECURE", "false")
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(api, "build_engine", lambda: EvidenceEngine(fake_connector))


def test_11th_access_session_is_429_constant_body(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector)
    client = TestClient(api.app)
    statuses = [client.post("/access/session", json={"token": "wrong-token-" + "x" * 20}).status_code for _ in range(10)]
    assert statuses == [401] * 10
    denied = client.post("/access/session", json={"token": TOKEN_A})
    assert denied.status_code == 429
    assert denied.json() == {"detail": "Too many requests"}
    assert TOKEN_A not in denied.text and "testclient" not in denied.text
    assert int(denied.headers["retry-after"]) >= 1
    assert denied.headers["cache-control"] == "no-store"


def test_participant_a_exhausted_while_b_allowed(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector)
    client = TestClient(api.app)
    a = {"Authorization": f"Bearer {TOKEN_A}"}
    b = {"Authorization": f"Bearer {TOKEN_B}"}
    assert [client.post("/v1/evidence/query", json=QUESTION, headers=a).status_code for _ in range(10)] == [200] * 10
    denied = client.post("/v1/evidence/query", json=QUESTION, headers=a)
    assert denied.status_code == 429
    assert denied.json() == {"detail": "Too many requests"}
    assert denied.headers["cache-control"] == "no-store"
    assert client.post("/v1/evidence/query", json=QUESTION, headers=b).status_code == 200


def test_unauthenticated_query_is_401_not_429(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector)
    client = TestClient(api.app)
    assert {client.post("/v1/evidence/query", json=QUESTION).status_code for _ in range(15)} == {401}


def test_query_limit_follows_setting(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector, MEDICAL_AI_RATE_LIMIT_QUERY_PER_MINUTE="2")
    client = TestClient(api.app)
    a = {"Authorization": f"Bearer {TOKEN_A}"}
    assert [client.post("/v1/evidence/query", json=QUESTION, headers=a).status_code for _ in range(3)] == [200, 200, 429]


def test_disabled_flag_bypasses(monkeypatch, fake_connector):
    _configure(monkeypatch, fake_connector, MEDICAL_AI_RATE_LIMIT_ENABLED="false")
    client = TestClient(api.app)
    assert {client.post("/access/session", json={"token": "wrong-token-" + "x" * 20}).status_code for _ in range(15)} == {401}
    a = {"Authorization": f"Bearer {TOKEN_A}"}
    assert {client.post("/v1/evidence/query", json=QUESTION, headers=a).status_code for _ in range(12)} == {200}
