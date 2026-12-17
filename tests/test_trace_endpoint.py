"""C12: a signed-in participant can look up the non-content audit record of a search by
its trace id. The record must hold exactly what the trace store saves, never the
question, and unknown or malformed ids must all look the same."""
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone

from conftest import FakePubMedConnector, FakeTrialConnector
from fastapi.testclient import TestClient

import medical_ai.api as api
from medical_ai.api_models import TraceRecordView
from medical_ai.schemas import AnswerStatus, ConsequenceLevel, ExecutionTrace, QueryPlan
from medical_ai.trace_store import SQLiteTraceStore

TOKEN = "trace-test-token-" + ("T" * 40)
SECRET = "trace-session-secret-" + ("S" * 40)
SENTINEL = "Sentinelquestionword about treatment X evidence"
NOT_FOUND = {"detail": "Trace not found"}


def _configure(monkeypatch):
    monkeypatch.setenv(
        "MEDICAL_AI_PILOT_ACCESS_JSON",
        json.dumps({"participants": [{
            "participant_id": "trace-user",
            "credential_id": "trace-credential",
            "token_sha256": hashlib.sha256(TOKEN.encode("utf-8")).hexdigest(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "revoked": False,
        }]}),
    )
    monkeypatch.setenv("MEDICAL_AI_PILOT_SESSION_SECRET", SECRET)
    monkeypatch.setattr(api, "build_connectors", lambda: {
        "biomedical_literature": FakePubMedConnector(),
        "clinical_trial_registry": FakeTrialConnector(),
    })


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def _synthetic_trace() -> ExecutionTrace:
    plan = QueryPlan(
        intent=["evidence_summary"], user_mode="researcher", patient_specific=False,
        known_user_facts=["synthetic fact that must not be stored"], jurisdiction="AU",
        temporal_sensitivity="normal", consequence_level=ConsequenceLevel.LOW,
        required_source_classes=["biomedical_literature"], retrieval_questions=["synthetic retrieval text"],
    )
    return ExecutionTrace(
        trace_id=str(uuid.uuid4()), query_plan=plan, retrieval_query_digests=["d1"], connectors_used=["fake"],
        source_ids=["s1"], evidence_ids=["e1"], candidate_claim_ids=["c1"], verification_results={"c1": "PASS"},
        safety_flags=[], component_versions={"engine": "x"}, final_status=AnswerStatus.EVIDENCE_INSUFFICIENT,
    )


def test_trace_view_keys_match_store_payload(tmp_path):
    store = SQLiteTraceStore(tmp_path / "traces.sqlite3")
    trace = _synthetic_trace()
    store.save(trace)
    stored = store.get(trace.trace_id)
    assert stored is not None
    assert set(TraceRecordView.model_fields) == set(stored)
    assert TraceRecordView.model_validate(stored).model_dump(mode="json") == stored


def test_unknown_and_malformed_ids_404_constant(monkeypatch):
    _configure(monkeypatch)
    client = TestClient(api.app)
    for trace_id in [str(uuid.uuid4()), "not-a-uuid", str(uuid.uuid4()).upper(), "x" * 36,
                     str(uuid.uuid1()), "00000000-0000-0000-0000-000000000000", "%2e%2e"]:
        response = client.get(f"/v1/evidence/trace/{trace_id}", headers=_auth())
        assert response.status_code == 404, trace_id
        assert response.json() == NOT_FOUND, trace_id
        assert response.headers["cache-control"] == "no-store", trace_id


def test_no_store_and_auth_required(monkeypatch):
    _configure(monkeypatch)
    client = TestClient(api.app)
    assert client.get(f"/v1/evidence/trace/{uuid.uuid4()}").status_code == 401
    answer = client.post("/v1/evidence/query", headers=_auth(),
                         json={"question": "What evidence exists about treatment X?", "user_mode": "researcher"})
    assert answer.status_code == 200
    trace_id = answer.json()["trace"]["trace_id"]
    assert client.get(f"/v1/evidence/trace/{trace_id}").status_code == 401
    response = client.get(f"/v1/evidence/trace/{trace_id}", headers=_auth())
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert set(body) == set(TraceRecordView.model_fields)
    assert body["trace_id"] == trace_id
    assert body["final_status"] == answer.json()["status"]


def test_payload_contains_no_question_text(monkeypatch):
    _configure(monkeypatch)
    client = TestClient(api.app)
    answer = client.post("/v1/evidence/query", headers=_auth(), json={"question": SENTINEL, "user_mode": "clinician"})
    assert answer.status_code == 200
    response = client.get(f"/v1/evidence/trace/{answer.json()['trace']['trace_id']}", headers=_auth())
    assert response.status_code == 200
    text = response.text.lower()
    for word in ("sentinelquestionword", "treatment x"):
        assert word not in text, word
