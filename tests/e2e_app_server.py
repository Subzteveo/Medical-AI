"""Serve the real Medical AI app with synthetic connectors for browser end-to-end checks.

Used by scripts/evidence_atlas_e2e.cjs. Everything here is synthetic: the invite code
comes from MEDICAL_AI_E2E_TOKEN, secrets are generated per run, state lives in a fresh
temporary directory, and the PubMed/ClinicalTrials connectors are the test fakes, so
no network source is contacted. Prints ``READY <port>`` once the server is listening.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import socket
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> None:
    token = os.environ.get("MEDICAL_AI_E2E_TOKEN", "")
    if len(token) < 20:
        raise SystemExit("MEDICAL_AI_E2E_TOKEN must hold a synthetic invite code of at least 20 characters")
    state = Path(tempfile.mkdtemp(prefix="medical-ai-e2e-"))
    os.environ.update({
        "MEDICAL_AI_PILOT_ACCESS_JSON": json.dumps({"participants": [{
            "participant_id": "e2e-synthetic-user",
            "credential_id": "e2e-synthetic-credential",
            "token_sha256": hashlib.sha256(token.encode("utf-8")).hexdigest(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
            "revoked": False,
        }]}),
        "MEDICAL_AI_PILOT_SESSION_SECRET": secrets.token_urlsafe(48),
        "MEDICAL_AI_TRACE_HMAC_KEY": secrets.token_urlsafe(48),
        "MEDICAL_AI_PILOT_COOKIE_SECURE": "false",
        # One synthetic participant runs every search; keep limiting on, but fast enough
        # that the scripted walk-through is never throttled.
        "MEDICAL_AI_RATE_LIMIT_QUERY_PER_MINUTE": "600",
        "MEDICAL_AI_PILOT_SESSION_DB": str(state / "pilot_sessions.sqlite3"),
        "MEDICAL_AI_TRACE_DB": str(state / "medical_ai_traces.sqlite3"),
    })

    import uvicorn

    import medical_ai.api as api
    from conftest import FakePubMedConnector, FakeTrialConnector

    api.TRACE_DB = str(state / "medical_ai_traces.sqlite3")
    api.build_connectors = lambda: {
        "biomedical_literature": FakePubMedConnector(),
        "clinical_trial_registry": FakeTrialConnector(),
    }
    port = _free_port()
    config = uvicorn.Config(api.app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    server = uvicorn.Server(config)

    original_startup = server.startup

    async def startup(sockets=None):  # type: ignore[no-untyped-def]
        await original_startup(sockets)
        print(f"READY {port}", flush=True)

    server.startup = startup  # type: ignore[method-assign]
    server.run()


if __name__ == "__main__":
    main()
