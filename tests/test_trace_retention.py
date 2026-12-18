"""Trace database hardening, retention, backup and restore (chunk C14).

These tests use synthetic trace rows only. They prove file permissions, the
refusal of unsafe database files, the retention purge and the operator
backup/restore commands. They do not run the purge timer or touch any host.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from conftest import FakePubMedConnector, FakeTrialConnector
from fastapi.testclient import TestClient

from medical_ai import admin_cli, api, trace_store
from medical_ai.readiness import readiness_checks
from medical_ai.trace_store import SQLiteTraceStore, TraceStoreUnavailable

NOW = datetime(2026, 12, 17, 3, 0, tzinfo=timezone.utc)


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def _put(path: Path, trace_id: str, when: datetime | str) -> None:
    stamp = when if isinstance(when, str) else when.isoformat()
    payload = json.dumps({"trace_id": trace_id, "timestamp": stamp})
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT INTO execution_traces(trace_id,timestamp,final_status,query_digest,payload_json)"
            " VALUES(?,?,?,?,?)",
            (trace_id, stamp, "SUPPORTED", None, payload),
        )


def _ids(path: Path) -> list[str]:
    with closing(sqlite3.connect(path)) as db:
        return [row[0] for row in db.execute("SELECT trace_id FROM execution_traces ORDER BY trace_id")]


def _tables(path: Path) -> list[str]:
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
    return [row[0] for row in rows]


# --- file safety -------------------------------------------------------------


def test_new_trace_db_is_created_0600(tmp_path: Path):
    path = tmp_path / "state" / "traces.sqlite3"
    SQLiteTraceStore(path)
    assert _mode(path) == 0o600


def test_new_trace_db_parent_is_created_0700(tmp_path: Path):
    path = tmp_path / "fresh-state" / "traces.sqlite3"
    SQLiteTraceStore(path)
    assert _mode(path.parent) == 0o700


def test_existing_group_readable_db_is_tightened_to_0600(tmp_path: Path):
    path = tmp_path / "traces.sqlite3"
    SQLiteTraceStore(path)
    _put(path, "kept", NOW)
    path.chmod(0o644)
    SQLiteTraceStore(path)
    assert _mode(path) == 0o600
    assert _ids(path) == ["kept"]


def test_trace_store_refuses_symlinked_db(tmp_path: Path):
    real = tmp_path / "real.sqlite3"
    real.write_bytes(b"outside file, not a trace database")
    real.chmod(0o644)
    link = tmp_path / "traces.sqlite3"
    link.symlink_to(real)
    with pytest.raises(TraceStoreUnavailable):
        SQLiteTraceStore(link)
    assert real.read_bytes() == b"outside file, not a trace database"
    assert _mode(real) == 0o644


def test_trace_store_refuses_a_directory_in_place_of_the_db(tmp_path: Path):
    path = tmp_path / "traces.sqlite3"
    path.mkdir()
    with pytest.raises(TraceStoreUnavailable):
        SQLiteTraceStore(path)


def test_trace_store_refuses_db_owned_by_another_user(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # The suite runs as root, so a foreign owner is simulated by the process identity.
    path = tmp_path / "traces.sqlite3"
    SQLiteTraceStore(path)
    path.chmod(0o644)
    monkeypatch.setattr(trace_store, "_effective_uid", lambda: path.stat().st_uid + 1)
    with pytest.raises(TraceStoreUnavailable):
        SQLiteTraceStore(path)
    assert _mode(path) == 0o644  # a file we do not own is never modified


def test_readiness_false_for_unsafe_trace_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MEDICAL_AI_PILOT_SESSION_DB", str(tmp_path / "sessions.sqlite3"))
    safe = tmp_path / "safe.sqlite3"
    monkeypatch.setenv("MEDICAL_AI_TRACE_DB", str(safe))
    assert readiness_checks()["trace_store"] is True  # control: the same setup passes when safe

    real = tmp_path / "real.sqlite3"
    real.write_bytes(b"x")
    link = tmp_path / "linked.sqlite3"
    link.symlink_to(real)
    monkeypatch.setenv("MEDICAL_AI_TRACE_DB", str(link))
    assert readiness_checks()["trace_store"] is False


def test_routes_fail_closed_when_the_trace_db_is_a_symlink(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    token = "retention-test-token-" + ("R" * 40)
    monkeypatch.setenv(
        "MEDICAL_AI_PILOT_ACCESS_JSON",
        json.dumps({"participants": [{
            "participant_id": "retention-user",
            "credential_id": "retention-credential",
            "token_sha256": hashlib.sha256(token.encode("utf-8")).hexdigest(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "revoked": False,
        }]}),
    )
    monkeypatch.setenv("MEDICAL_AI_PILOT_SESSION_SECRET", "retention-session-secret-" + ("S" * 40))
    monkeypatch.setattr(api, "build_connectors", lambda: {
        "biomedical_literature": FakePubMedConnector(),
        "clinical_trial_registry": FakeTrialConnector(),
    })
    real = tmp_path / "real.sqlite3"
    SQLiteTraceStore(real)  # a valid trace database: only the symlink makes it unsafe
    before = real.read_bytes()
    link = tmp_path / "linked.sqlite3"
    link.symlink_to(real)
    monkeypatch.setattr(api, "TRACE_DB", str(link))

    client = TestClient(api.app, raise_server_exceptions=False)
    headers = {"Authorization": f"Bearer {token}"}
    searched = client.post(
        "/v1/evidence/query", headers=headers,
        json={"question": "What evidence exists about treatment X?", "user_mode": "researcher"},
    )
    looked_up = client.get("/v1/evidence/trace/6f1c2a4e-8b3d-4c5e-9a7f-0d1e2f3a4b5c", headers=headers)
    assert searched.status_code == 500 and "answer" not in searched.text.lower()
    assert looked_up.status_code == 500
    assert real.read_bytes() == before


# --- retention ---------------------------------------------------------------


def _seeded(tmp_path: Path) -> Path:
    path = tmp_path / "traces.sqlite3"
    SQLiteTraceStore(path)
    _put(path, "old-100", NOW - timedelta(days=100))
    _put(path, "old-91", NOW - timedelta(days=91))
    _put(path, "recent-1", NOW - timedelta(days=1))
    return path


def test_delete_older_than_removes_only_older_rows(tmp_path: Path):
    path = _seeded(tmp_path)
    deleted = SQLiteTraceStore(path).delete_older_than(NOW - timedelta(days=90))
    assert deleted == 2
    assert _ids(path) == ["recent-1"]


def test_delete_older_than_compares_instants_not_text(tmp_path: Path):
    # 2026-09-18T03:00:00+10:00 is 2026-09-17T17:00:00Z: older than a UTC cutoff of 17:30Z
    # even though its text sorts after "2026-09-17T17:30:00+00:00" character by character.
    path = tmp_path / "traces.sqlite3"
    SQLiteTraceStore(path)
    _put(path, "offset-row", "2026-09-18T03:00:00+10:00")
    _put(path, "after-cutoff", "2026-09-17T18:00:00+00:00")
    cutoff = datetime(2026, 9, 17, 17, 30, tzinfo=timezone.utc)
    assert SQLiteTraceStore(path).delete_older_than(cutoff) == 1
    assert _ids(path) == ["after-cutoff"]


def test_delete_older_than_keeps_unparseable_rows(tmp_path: Path):
    path = tmp_path / "traces.sqlite3"
    SQLiteTraceStore(path)
    _put(path, "garbled", "not-a-timestamp")
    _put(path, "old", NOW - timedelta(days=200))
    assert SQLiteTraceStore(path).delete_older_than(NOW - timedelta(days=90)) == 1
    assert _ids(path) == ["garbled"]


def test_delete_older_than_requires_aware_cutoff(tmp_path: Path):
    path = _seeded(tmp_path)
    with pytest.raises(ValueError):
        SQLiteTraceStore(path).delete_older_than(datetime(2026, 9, 1))
    assert len(_ids(path)) == 3


# --- admin commands: purge ---------------------------------------------------


@pytest.mark.parametrize("days", ["0", "-3", "abc", "1.5", "36501"])
def test_cli_purge_rejects_non_positive_days(days: str, tmp_path: Path):
    path = _seeded(tmp_path)
    code = admin_cli.main(["purge-traces", "--trace-db", str(path), "--older-than-days", days])
    assert code == 2
    assert len(_ids(path)) == 3


def test_cli_purge_reports_count(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = tmp_path / "traces.sqlite3"
    SQLiteTraceStore(path)
    _put(path, "old", datetime.now(timezone.utc) - timedelta(days=120))
    _put(path, "recent", datetime.now(timezone.utc) - timedelta(days=2))
    code = admin_cli.main(["purge-traces", "--trace-db", str(path), "--older-than-days", "90"])
    out = capsys.readouterr().out
    assert code == 0
    assert json.loads(out) == {"deleted": 1}
    assert _ids(path) == ["recent"]


def test_cli_purge_refuses_a_missing_db_without_creating_it(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = tmp_path / "absent" / "traces.sqlite3"
    code = admin_cli.main(["purge-traces", "--trace-db", str(path), "--older-than-days", "90"])
    assert code == 1
    assert not path.exists()
    assert not path.parent.exists()
    assert "medical-ai-admin" in capsys.readouterr().err


# --- admin commands: backup and restore --------------------------------------


def test_cli_backup_creates_0600_copy_and_refuses_existing_out(tmp_path: Path):
    path = _seeded(tmp_path)
    out = tmp_path / "backup.sqlite3"
    assert admin_cli.main(["backup", "--trace-db", str(path), "--out", str(out)]) == 0
    assert _mode(out) == 0o600
    assert _ids(out) == _ids(path)

    out.write_bytes(b"precious")
    assert admin_cli.main(["backup", "--trace-db", str(path), "--out", str(out)]) == 1
    assert out.read_bytes() == b"precious"


def test_cli_backup_refuses_a_missing_trace_db_without_creating_it(tmp_path: Path):
    path = tmp_path / "absent.sqlite3"
    out = tmp_path / "backup.sqlite3"
    assert admin_cli.main(["backup", "--trace-db", str(path), "--out", str(out)]) == 1
    assert not path.exists()
    assert not out.exists()


def test_backup_contains_only_trace_table(tmp_path: Path):
    path = _seeded(tmp_path)
    out = tmp_path / "backup.sqlite3"
    assert admin_cli.main(["backup", "--trace-db", str(path), "--out", str(out)]) == 0
    assert _tables(out) == ["execution_traces"]


def _add_session_table(path: Path) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE pilot_sessions (session_id_digest TEXT PRIMARY KEY, participant_id TEXT NOT NULL)")
        db.execute("INSERT INTO pilot_sessions VALUES ('digest-1', 'participant-in-the-clear')")


def test_backup_refuses_a_database_that_also_holds_session_data(tmp_path: Path):
    # A misconfigured install that points the session store at the trace file must not put
    # participant ids or live sessions into a backup (they could be restored later).
    path = _seeded(tmp_path)
    _add_session_table(path)
    out = tmp_path / "backup.sqlite3"
    assert admin_cli.main(["backup", "--trace-db", str(path), "--out", str(out)]) == 1
    assert not out.exists()


def test_restore_refuses_a_backup_that_also_holds_session_data(tmp_path: Path):
    backup = _seeded(tmp_path)
    _add_session_table(backup)
    target = tmp_path / "restored" / "traces.sqlite3"
    assert admin_cli.main(["restore", "--backup", str(backup), "--trace-db", str(target)]) == 1
    assert not target.exists()


def _wrong_columns_db(path: Path) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE execution_traces (unrelated TEXT)")


def test_backup_refuses_a_trace_table_without_the_trace_columns(tmp_path: Path):
    path = tmp_path / "wrong.sqlite3"
    _wrong_columns_db(path)
    out = tmp_path / "backup.sqlite3"
    assert admin_cli.main(["backup", "--trace-db", str(path), "--out", str(out)]) == 1
    assert not out.exists()


def test_restore_refuses_a_backup_whose_trace_table_lacks_the_trace_columns(tmp_path: Path):
    # It would otherwise "succeed" and then fail every lookup with "no such column: payload_json".
    backup = tmp_path / "wrong.sqlite3"
    _wrong_columns_db(backup)
    target = tmp_path / "restored" / "traces.sqlite3"
    assert admin_cli.main(["restore", "--backup", str(backup), "--trace-db", str(target)]) == 1
    assert not target.exists()


def test_a_database_from_before_owner_scoping_can_still_be_backed_up_and_restored(tmp_path: Path):
    # owner_digest is added by migration, so a database without it is still a valid trace database.
    path = tmp_path / "old-build.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE execution_traces (trace_id TEXT PRIMARY KEY, timestamp TEXT NOT NULL,"
            " final_status TEXT NOT NULL, query_digest TEXT, payload_json TEXT NOT NULL)"
        )
        db.execute(
            "INSERT INTO execution_traces VALUES ('trace-old', ?, 'SUPPORTED', NULL, '{\"trace_id\": \"trace-old\"}')",
            (NOW.isoformat(),),
        )
    backup = tmp_path / "backup.sqlite3"
    restored = tmp_path / "new-host" / "traces.sqlite3"
    assert admin_cli.main(["backup", "--trace-db", str(path), "--out", str(backup)]) == 0
    assert admin_cli.main(["restore", "--backup", str(backup), "--trace-db", str(restored)]) == 0
    record = SQLiteTraceStore(restored).get("trace-old")
    assert record is not None and record["trace_id"] == "trace-old"


def test_required_trace_columns_match_the_columns_the_store_creates(tmp_path: Path):
    path = tmp_path / "traces.sqlite3"
    SQLiteTraceStore(path)
    with closing(sqlite3.connect(path)) as db:
        created = {row[1] for row in db.execute("PRAGMA table_info(execution_traces)")}
    assert created - {"owner_digest"} == set(trace_store.REQUIRED_TRACE_COLUMNS)


# --- admin commands: the path the running app uses -----------------------------


def _configured_and_stale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """An overridden trace path holding the live records, and a stale file at the image default."""
    home = tmp_path / "home"
    stale = home / ".medical_ai" / "medical_ai_traces.sqlite3"
    stale.parent.mkdir(parents=True)
    SQLiteTraceStore(stale)
    _put(stale, "stale-old", datetime.now(timezone.utc) - timedelta(days=300))
    configured = tmp_path / "override" / "traces.sqlite3"
    configured.parent.mkdir()
    SQLiteTraceStore(configured)
    _put(configured, "live-old", datetime.now(timezone.utc) - timedelta(days=120))
    _put(configured, "live-recent", datetime.now(timezone.utc) - timedelta(days=2))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("MEDICAL_AI_TRACE_DB", str(configured))
    return configured, stale


def test_cli_purge_without_trace_db_uses_the_configured_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # The purge unit passes no path: the container resolves it, as the app does, so an
    # overridden MEDICAL_AI_TRACE_DB is purged and a stale file elsewhere is left alone.
    configured, stale = _configured_and_stale(tmp_path, monkeypatch)
    assert admin_cli.main(["purge-traces", "--older-than-days", "90"]) == 0
    assert json.loads(capsys.readouterr().out) == {"deleted": 1}
    assert _ids(configured) == ["live-recent"]
    assert _ids(stale) == ["stale-old"]


def test_cli_purge_without_trace_db_refuses_a_missing_configured_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    missing = tmp_path / "absent" / "traces.sqlite3"
    monkeypatch.setenv("MEDICAL_AI_TRACE_DB", str(missing))
    assert admin_cli.main(["purge-traces", "--older-than-days", "90"]) == 1
    assert not missing.parent.exists()


def test_cli_backup_without_trace_db_uses_the_configured_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    configured, _stale = _configured_and_stale(tmp_path, monkeypatch)
    out = tmp_path / "backup.sqlite3"
    assert admin_cli.main(["backup", "--out", str(out)]) == 0
    assert _ids(out) == _ids(configured)


def test_cli_trace_db_flag_still_wins_over_the_configured_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _configured, stale = _configured_and_stale(tmp_path, monkeypatch)
    assert admin_cli.main(["purge-traces", "--trace-db", str(stale), "--older-than-days", "90"]) == 0
    assert _ids(stale) == []


def test_restore_refuses_existing_target(tmp_path: Path):
    path = _seeded(tmp_path)
    backup = tmp_path / "backup.sqlite3"
    assert admin_cli.main(["backup", "--trace-db", str(path), "--out", str(backup)]) == 0
    before = path.read_bytes()
    assert admin_cli.main(["restore", "--backup", str(backup), "--trace-db", str(path)]) == 1
    assert path.read_bytes() == before


def test_restore_refuses_corrupt_backup(tmp_path: Path):
    backup = tmp_path / "backup.sqlite3"
    backup.write_bytes(b"this is not a sqlite database " * 200)
    target = tmp_path / "restored" / "traces.sqlite3"
    assert admin_cli.main(["restore", "--backup", str(backup), "--trace-db", str(target)]) == 1
    assert not target.exists()


def test_restore_refuses_a_database_without_the_trace_table(tmp_path: Path):
    backup = tmp_path / "other.sqlite3"
    with closing(sqlite3.connect(backup)) as db, db:
        db.execute("CREATE TABLE unrelated (x TEXT)")
    target = tmp_path / "traces.sqlite3"
    assert admin_cli.main(["restore", "--backup", str(backup), "--trace-db", str(target)]) == 1
    assert not target.exists()


def test_restore_refuses_a_missing_backup(tmp_path: Path):
    target = tmp_path / "traces.sqlite3"
    code = admin_cli.main(["restore", "--backup", str(tmp_path / "gone.sqlite3"), "--trace-db", str(target)])
    assert code == 1
    assert not target.exists()


def test_backup_restore_round_trip_keeps_trace_lookup(tmp_path: Path):
    path = tmp_path / "traces.sqlite3"
    SQLiteTraceStore(path)
    _put(path, "trace-abc", NOW)
    backup = tmp_path / "backup.sqlite3"
    restored = tmp_path / "new-host" / "traces.sqlite3"
    assert admin_cli.main(["backup", "--trace-db", str(path), "--out", str(backup)]) == 0
    assert admin_cli.main(["restore", "--backup", str(backup), "--trace-db", str(restored)]) == 0
    assert _mode(restored) == 0o600
    record = SQLiteTraceStore(restored).get("trace-abc")
    assert record is not None and record["trace_id"] == "trace-abc"
    assert os.path.exists(path)  # the source is never consumed by either command
