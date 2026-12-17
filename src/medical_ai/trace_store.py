from __future__ import annotations

import json
import os
import sqlite3
import stat
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from .schemas import ExecutionTrace


class TraceStoreUnavailable(RuntimeError):
    """The trace database cannot be opened safely. Messages never contain a path."""


def _effective_uid() -> int | None:
    """The process identity the database file must belong to (None where it has no meaning)."""

    if sys.platform == "win32":
        return None
    return os.geteuid()


def _open_database_file(path: Path) -> None:
    """Create or open the database file without following a final-component symlink.

    A file this process owns is tightened to owner-only. A symlink, a non-regular file
    or a file owned by another user is refused and left exactly as it was.
    """

    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o600)
    except OSError as exc:
        raise TraceStoreUnavailable("Trace store unavailable") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise TraceStoreUnavailable("Trace store is not a regular file")
        uid = _effective_uid()
        if uid is not None and info.st_uid != uid:
            raise TraceStoreUnavailable("Trace store is owned by another user")
        if stat.S_IMODE(info.st_mode) & 0o077:
            os.fchmod(fd, 0o600)
    except OSError as exc:
        raise TraceStoreUnavailable("Trace store unavailable") from exc
    finally:
        os.close(fd)


def _is_older(recorded_at: object, cutoff_utc: datetime) -> bool:
    """True only for a parseable timestamp strictly before the cutoff (compared as instants)."""

    if not isinstance(recorded_at, str):
        return False
    try:
        recorded = datetime.fromisoformat(recorded_at)
    except ValueError:
        return False
    if recorded.tzinfo is None:
        recorded = recorded.replace(tzinfo=timezone.utc)
    return recorded < cutoff_utc


class SQLiteTraceStore:
    """Minimal local audit store that deliberately excludes raw user queries and source text."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        _open_database_file(self.path)
        try:
            with closing(self._connect()) as db, db:
                db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS execution_traces (
                        trace_id TEXT PRIMARY KEY,
                        timestamp TEXT NOT NULL,
                        final_status TEXT NOT NULL,
                        query_digest TEXT,
                        payload_json TEXT NOT NULL
                    )
                    """
                )
        except sqlite3.Error as exc:
            raise TraceStoreUnavailable("Trace store unavailable") from exc

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def save(self, trace: ExecutionTrace) -> None:
        # Persist only non-content audit fields. Do not persist retrieval_questions,
        # known_user_facts, unknown_material_facts, source passages, or user text.
        plan = trace.query_plan
        payload = {
            "trace_id": trace.trace_id,
            "timestamp": trace.timestamp.isoformat(),
            "intent": plan.intent,
            "user_mode": plan.user_mode,
            "patient_specific": plan.patient_specific,
            "jurisdiction": plan.jurisdiction,
            "jurisdiction_material": plan.jurisdiction_material,
            "temporal_sensitivity": plan.temporal_sensitivity,
            "consequence_level": plan.consequence_level.value,
            "required_source_classes": plan.required_source_classes,
            "required_second_pass": plan.required_second_pass,
            "retrieval_query_digests": trace.retrieval_query_digests,
            "connectors_used": trace.connectors_used,
            "source_ids": trace.source_ids,
            "evidence_ids": trace.evidence_ids,
            "candidate_claim_ids": trace.candidate_claim_ids,
            "verification_results": trace.verification_results,
            "safety_flags": trace.safety_flags,
            "component_versions": trace.component_versions,
            "final_status": trace.final_status.value,
            "authorization_decision_ids": trace.authorization_decision_ids,
        }
        query_digest = trace.retrieval_query_digests[0] if trace.retrieval_query_digests else None
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO execution_traces(trace_id,timestamp,final_status,query_digest,payload_json) VALUES(?,?,?,?,?)",
                (trace.trace_id, trace.timestamp.isoformat(), trace.final_status.value, query_digest, json.dumps(payload, sort_keys=True)),
            )

    def get(self, trace_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT payload_json FROM execution_traces WHERE trace_id = ?", (trace_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def delete_older_than(self, cutoff: datetime) -> int:
        """Delete traces recorded before ``cutoff`` and return how many were deleted.

        Timestamps are compared as instants, not as text, so a stored UTC offset cannot
        move a row across the cutoff. A row whose timestamp cannot be read is kept.
        """

        if cutoff.tzinfo is None or cutoff.utcoffset() is None:
            raise ValueError("cutoff must be timezone-aware")
        cutoff_utc = cutoff.astimezone(timezone.utc)
        with closing(self._connect()) as db, db:
            rows = db.execute("SELECT trace_id, timestamp FROM execution_traces").fetchall()
            expired = [(row[0],) for row in rows if _is_older(row[1], cutoff_utc)]
            db.executemany("DELETE FROM execution_traces WHERE trace_id = ?", expired)
        return len(expired)
