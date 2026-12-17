from contextlib import closing
from pathlib import Path
import hashlib
import hmac
import json
import sqlite3
import pytest
from medical_ai import engine as engine_module
from medical_ai import trace_store
from medical_ai.engine import EvidenceEngine
from medical_ai.trace_store import SQLiteTraceStore
from conftest import FakePubMedConnector


@pytest.mark.asyncio
async def test_trace_store_does_not_persist_raw_question(tmp_path: Path):
    db_path = tmp_path / "traces.sqlite3"
    store = SQLiteTraceStore(db_path)
    question = "What evidence shows treatment X reduces symptom scores?"
    out = await EvidenceEngine(FakePubMedConnector(), trace_store=store).answer(question)
    stored = store.get(out.trace.trace_id)
    assert stored is not None
    assert question not in json.dumps(stored)
    assert stored["retrieval_query_digests"][0].startswith("hmac-sha256:")
    assert stored["authorization_decision_ids"] == out.trace.authorization_decision_ids
    assert stored["authorization_decision_ids"]
    with sqlite3.connect(db_path) as db:
        raw = db.execute("select payload_json from execution_traces").fetchone()[0]
    assert question not in raw


def _row(path: Path, trace_id: str) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT INTO execution_traces(trace_id,timestamp,final_status,query_digest,payload_json) VALUES(?,?,?,?,?)",
            (trace_id, "2026-12-17T00:00:00+00:00", "SUPPORTED", None, json.dumps({"trace_id": trace_id})),
        )


def test_get_for_owner_returns_only_a_matching_owners_record(tmp_path: Path):
    path = tmp_path / "traces.sqlite3"
    store = SQLiteTraceStore(path)
    _row(path, "mine")
    _row(path, "unowned")
    store.assign_owner("mine", "hmac-sha256:alice")
    assert store.get_for_owner("mine", owner_digest="hmac-sha256:alice") == {"trace_id": "mine"}
    assert store.get_for_owner("mine", owner_digest="hmac-sha256:bob") is None
    assert store.get_for_owner("unowned", owner_digest="hmac-sha256:alice") is None  # NULL owner: nobody
    assert store.get_for_owner("unowned", owner_digest="") is None
    assert store.get_for_owner("absent", owner_digest="hmac-sha256:alice") is None


def test_assign_owner_never_overwrites(tmp_path: Path):
    path = tmp_path / "traces.sqlite3"
    store = SQLiteTraceStore(path)
    _row(path, "t1")
    store.assign_owner("t1", "hmac-sha256:first")
    store.assign_owner("t1", "hmac-sha256:second")
    assert store.get_for_owner("t1", owner_digest="hmac-sha256:first") is not None
    assert store.get_for_owner("t1", owner_digest="hmac-sha256:second") is None
    store.assign_owner("missing", "hmac-sha256:first")  # no such trace: nothing happens, nothing raises


def test_owner_column_is_added_to_a_legacy_database_and_keeps_its_rows(tmp_path: Path):
    path = tmp_path / "legacy.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE execution_traces (trace_id TEXT PRIMARY KEY, timestamp TEXT NOT NULL, "
                   "final_status TEXT NOT NULL, query_digest TEXT, payload_json TEXT NOT NULL)")
        db.execute("INSERT INTO execution_traces VALUES ('old','2026-01-01T00:00:00+00:00','SUPPORTED',NULL,'{\"trace_id\": \"old\"}')")
    SQLiteTraceStore(path)
    store = SQLiteTraceStore(path)  # opening again must not fail on the existing column
    with closing(sqlite3.connect(path)) as db:
        columns = [row[1] for row in db.execute("PRAGMA table_info(execution_traces)")]
    assert columns.count("owner_digest") == 1
    assert store.get("old") == {"trace_id": "old"}
    assert store.get_for_owner("old", owner_digest="hmac-sha256:anyone") is None


def test_owner_digest_differs_from_query_digest_of_same_text(monkeypatch: pytest.MonkeyPatch):
    key = b"k" * 40
    monkeypatch.setenv("MEDICAL_AI_TRACE_HMAC_KEY", key.decode())
    monkeypatch.setattr(engine_module, "_TRACE_HMAC_KEY", key)
    text = "participant-001"
    owner = trace_store.trace_owner_digest(text)
    assert owner != engine_module._digest_query(text)
    expected = "hmac-sha256:" + hmac.new(key, b"trace-owner:" + text.encode(), hashlib.sha256).hexdigest()
    assert owner == expected
    assert text not in owner


def test_owner_digest_follows_the_server_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MEDICAL_AI_TRACE_HMAC_KEY", "a" * 40)
    first = trace_store.trace_owner_digest("participant-001")
    assert first == trace_store.trace_owner_digest("participant-001")
    assert first != trace_store.trace_owner_digest("participant-002")
    monkeypatch.setenv("MEDICAL_AI_TRACE_HMAC_KEY", "b" * 40)
    assert trace_store.trace_owner_digest("participant-001") != first  # a new key orphans old records
    monkeypatch.delenv("MEDICAL_AI_TRACE_HMAC_KEY")
    fallback = trace_store.trace_owner_digest("participant-001")
    assert fallback == trace_store.trace_owner_digest("participant-001")  # stable within one process
