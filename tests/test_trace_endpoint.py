"""C12: a signed-in participant can look up the non-content audit record of a search by
its trace id. The record must hold exactly what the trace store saves, never the
question, and unknown or malformed ids must all look the same."""
import hashlib
import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone

from conftest import FakePubMedConnector, FakeTrialConnector
from fastapi.testclient import TestClient

import medical_ai.api as api
from medical_ai.api_models import TraceRecordView
from medical_ai.schemas import AnswerStatus, ConsequenceLevel, ExecutionTrace, QueryPlan
from medical_ai import trace_store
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


# --- D2 (owner decision, 17 December 2026): a trace is readable only by the participant whose search made it ---

OTHER_TOKEN = "trace-other-token-" + ("O" * 40)
QUESTION = "What evidence exists about treatment X?"


def _configure_pair(monkeypatch):
    _configure(monkeypatch)
    expires = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    monkeypatch.setenv(
        "MEDICAL_AI_PILOT_ACCESS_JSON",
        json.dumps({"participants": [
            {"participant_id": pid, "credential_id": cid, "revoked": False, "expires_at": expires,
             "token_sha256": hashlib.sha256(token.encode("utf-8")).hexdigest()}
            for pid, cid, token in (("trace-user", "trace-credential", TOKEN), ("trace-other", "other-credential", OTHER_TOKEN))
        ]}),
    )


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _search(client: TestClient, token: str) -> str:
    answer = client.post("/v1/evidence/query", headers=_headers(token), json={"question": QUESTION, "user_mode": "researcher"})
    assert answer.status_code == 200
    return answer.json()["trace"]["trace_id"]


def _comparable(response):
    volatile = {"x-request-id", "date"}
    return response.status_code, response.json(), {k: v for k, v in response.headers.items() if k not in volatile}


def test_owner_can_read_own_trace(monkeypatch):
    _configure_pair(monkeypatch)
    client = TestClient(api.app)
    trace_id = _search(client, TOKEN)
    response = client.get(f"/v1/evidence/trace/{trace_id}", headers=_headers(TOKEN))
    assert response.status_code == 200
    assert response.json()["trace_id"] == trace_id
    # The other invited participant ran no search, so owns nothing here.
    assert client.get(f"/v1/evidence/trace/{trace_id}", headers=_headers(OTHER_TOKEN)).status_code == 404


def test_trace_lookup_by_another_participant_is_404_identical_body(monkeypatch):
    _configure_pair(monkeypatch)
    client = TestClient(api.app)
    trace_id = _search(client, TOKEN)
    assert client.get(f"/v1/evidence/trace/{trace_id}", headers=_headers(TOKEN)).status_code == 200  # the id exists
    foreign = client.get(f"/v1/evidence/trace/{trace_id}", headers=_headers(OTHER_TOKEN))
    unknown = client.get(f"/v1/evidence/trace/{uuid.uuid4()}", headers=_headers(OTHER_TOKEN))
    assert foreign.status_code == 404 and foreign.json() == NOT_FOUND
    assert foreign.headers["cache-control"] == "no-store"
    foreign_view, unknown_view = _comparable(foreign), _comparable(unknown)
    assert foreign_view[:2] == unknown_view[:2]
    # content-length is part of the headers compared, so the two bodies are the same size too.
    assert foreign_view[2] == unknown_view[2]


def test_legacy_trace_without_owner_is_404(monkeypatch, tmp_path):
    _configure_pair(monkeypatch)
    trace = _synthetic_trace()
    donor = SQLiteTraceStore(tmp_path / "donor.sqlite3")
    donor.save(trace)
    payload = donor.get(trace.trace_id)
    assert payload is not None
    # A database written by an earlier build: no owner column at all.
    with closing(sqlite3.connect(api.TRACE_DB)) as db, db:
        db.execute("CREATE TABLE execution_traces (trace_id TEXT PRIMARY KEY, timestamp TEXT NOT NULL, "
                   "final_status TEXT NOT NULL, query_digest TEXT, payload_json TEXT NOT NULL)")
        db.execute("INSERT INTO execution_traces VALUES (?,?,?,?,?)",
                   (trace.trace_id, payload["timestamp"], payload["final_status"], None, json.dumps(payload)))
    client = TestClient(api.app)
    for token in (TOKEN, OTHER_TOKEN):
        response = client.get(f"/v1/evidence/trace/{trace.trace_id}", headers=_headers(token))
        assert response.status_code == 404 and response.json() == NOT_FOUND
    stored = SQLiteTraceStore(api.TRACE_DB).get(trace.trace_id)  # the unscoped read still finds it
    assert stored is not None and stored["trace_id"] == trace.trace_id


def test_trace_view_never_exposes_owner_digest(monkeypatch):
    _configure_pair(monkeypatch)
    client = TestClient(api.app)
    answer = client.post("/v1/evidence/query", headers=_headers(TOKEN), json={"question": QUESTION, "user_mode": "researcher"})
    trace_id = answer.json()["trace"]["trace_id"]
    lookup = client.get(f"/v1/evidence/trace/{trace_id}", headers=_headers(TOKEN))
    digest = trace_store.trace_owner_digest("trace-user")
    assert len(lookup.json()) == 21 and set(lookup.json()) == set(TraceRecordView.model_fields)
    for text in (lookup.text, answer.text):
        assert digest not in text
        assert "owner" not in text.lower()
        assert "trace-user" not in text


def test_trace_route_never_uses_the_unscoped_read(monkeypatch):
    _configure_pair(monkeypatch)
    client = TestClient(api.app)
    trace_id = _search(client, TOKEN)

    def forbidden(self, trace_id):
        raise AssertionError("the route must read through get_for_owner")

    monkeypatch.setattr(SQLiteTraceStore, "get", forbidden)
    assert client.get(f"/v1/evidence/trace/{trace_id}", headers=_headers(TOKEN)).status_code == 200
    assert client.get(f"/v1/evidence/trace/{trace_id}", headers=_headers(OTHER_TOKEN)).status_code == 404


def test_withheld_answer_trace_is_readable_by_its_owner(monkeypatch):
    """The fail-closed path saves a second trace with a new id; that is the id the page shows."""
    from medical_ai import engine as engine_module

    _configure_pair(monkeypatch)
    monkeypatch.setattr(
        engine_module.EvidenceEngine,
        "revalidate_output",
        lambda self, answer: self._withhold_output(
            answer.trace, AnswerStatus.PROVENANCE_INCOMPLETE, "OUTPUT_PROVENANCE_REJECTED"
        ),
    )
    client = TestClient(api.app)
    answer = client.post("/v1/evidence/query", headers=_headers(TOKEN), json={"question": QUESTION, "user_mode": "researcher"})
    assert answer.status_code == 200
    assert answer.json()["status"] == AnswerStatus.PROVENANCE_INCOMPLETE.value  # the withhold branch really ran
    shown_id = answer.json()["trace"]["trace_id"]
    mine = client.get(f"/v1/evidence/trace/{shown_id}", headers=_headers(TOKEN))
    assert mine.status_code == 200, "the record number shown on a withheld answer must open for its owner"
    assert mine.json()["final_status"] == AnswerStatus.PROVENANCE_INCOMPLETE.value
    assert client.get(f"/v1/evidence/trace/{shown_id}", headers=_headers(OTHER_TOKEN)).status_code == 404

