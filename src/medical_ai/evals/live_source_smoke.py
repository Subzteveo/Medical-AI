"""Live-source smoke: are the configured evidence connectors answering right now?

An operator runs this by hand (or through the manual-dispatch workflow) to see whether
PubMed and ClinicalTrials.gov respond to a small set of synthetic, non-identifying
questions. It reports counts, status classes and timings only. It never prints, stores
or uploads a question, a passage, an answer, an error message or a credential: httpx
error text carries the request URL, which carries the search terms and any API key.

A run is ``executed`` evidence that a source answered. It validates nothing about the
answers, and a withheld answer is the engine failing closed, not a smoke failure.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from medical_ai.api import build_connectors
from medical_ai.authority_resolver import AuthorityResolver
from medical_ai.connectors.base import EvidenceConnector
from medical_ai.engine import EvidenceEngine
from medical_ai.influence import InfluenceController
from medical_ai.planner import is_patient_specific_or_identifying
from medical_ai.trace_store import SQLiteTraceStore

CASES_SCHEMA = "live-smoke-cases/1"
OUTPUT_SCHEMA = "live-source-smoke/1"
# NCBI allows 3 requests per second without an API key; one case makes up to 2 requests.
PAUSE_SECONDS = 1.5
ENGINE_ERROR = "ERROR"

SourceClass = Literal["biomedical_literature", "clinical_trial_registry"]
Status = Literal["ok", "empty", "error"]
HttpStatusClass = Literal["2xx", "4xx", "5xx", "network", "none"]


@dataclass(frozen=True)
class SmokeCase:
    case_id: str
    source_class: SourceClass
    query: str


@dataclass(frozen=True)
class ConnectorResult:
    case_id: str
    connector: str
    status: Status
    http_status_class: HttpStatusClass
    record_count: int
    elapsed_ms: int


@dataclass(frozen=True)
class EngineResult:
    case_id: str
    final_status: str
    claim_count: int
    source_count: int
    connectors_used: list[str]
    elapsed_ms: int


class _CaseFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    case_id: str
    source_class: SourceClass
    query: str


class _CasesFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_id: str = Field(alias="schema")
    cases: list[_CaseFile]


def load_cases(path: Path) -> list[SmokeCase]:
    """Read and validate a cases file. Refusals name the problem, never the query text."""
    try:
        document = _CasesFile.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as error:
        # error.errors() would echo the offending input, which may be a query.
        problems = "; ".join(
            f"{'.'.join(str(part) for part in detail['loc'])}: {detail['type']}"
            for detail in error.errors(include_input=False, include_url=False)
        )
        raise ValueError(f"cases file does not match {CASES_SCHEMA}: {problems}") from None
    if document.schema_id != CASES_SCHEMA:
        raise ValueError(f"cases file schema must be {CASES_SCHEMA}")
    if not document.cases:
        raise ValueError("cases file has no cases")
    seen: set[str] = set()
    cases: list[SmokeCase] = []
    for case in document.cases:
        if not case.case_id.strip() or case.case_id in seen:
            raise ValueError("case ids must be non-empty and unique")
        seen.add(case.case_id)
        if not case.query.strip():
            raise ValueError(f"case {case.case_id}: query is empty")
        if is_patient_specific_or_identifying(case.query):
            raise ValueError(f"case {case.case_id}: query looks patient-specific or identifying")
        cases.append(SmokeCase(case.case_id, case.source_class, case.query))
    return cases


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _status_class(code: int) -> HttpStatusClass:
    if 400 <= code < 500:
        return "4xx"
    if 500 <= code < 600:
        return "5xx"
    return "none"


async def probe_connector(case: SmokeCase, connector: EvidenceConnector) -> ConnectorResult:
    """Ask one connector one question. The records and the error text are discarded."""
    started = time.monotonic()
    try:
        sources, _ = await connector.search_and_fetch(case.query)
    except httpx.HTTPStatusError as error:
        return ConnectorResult(case.case_id, connector.name, "error", _status_class(error.response.status_code), 0, _elapsed_ms(started))
    except httpx.TransportError:
        return ConnectorResult(case.case_id, connector.name, "error", "network", 0, _elapsed_ms(started))
    except Exception:
        return ConnectorResult(case.case_id, connector.name, "error", "none", 0, _elapsed_ms(started))
    status: Status = "ok" if sources else "empty"
    return ConnectorResult(case.case_id, connector.name, status, "2xx", len(sources), _elapsed_ms(started))


async def probe_engine(case: SmokeCase, engine: EvidenceEngine) -> EngineResult:
    """Send one question through the engine and keep only the outcome counts."""
    started = time.monotonic()
    try:
        answer = await engine.answer(case.query, user_mode="student")
    except Exception:
        return EngineResult(case.case_id, ENGINE_ERROR, 0, 0, [], _elapsed_ms(started))
    return EngineResult(
        case.case_id,
        answer.status.value,
        len(answer.claims),
        len(answer.sources),
        list(answer.trace.connectors_used),
        _elapsed_ms(started),
    )


async def _probe_all(cases: list[SmokeCase], through_engine: bool) -> tuple[list[ConnectorResult], list[EngineResult]]:
    connectors = build_connectors()
    connector_results: list[ConnectorResult] = []
    for index, case in enumerate(cases):
        if index:
            await asyncio.sleep(PAUSE_SECONDS)
        connector = connectors.get(case.source_class)
        if connector is None:
            connector_results.append(ConnectorResult(case.case_id, "unconfigured", "error", "none", 0, 0))
        else:
            connector_results.append(await probe_connector(case, connector))
    engine_results: list[EngineResult] = []
    if through_engine:
        # A throwaway trace store: the configured one is never opened by a smoke run.
        with tempfile.TemporaryDirectory(prefix="medical-ai-live-smoke-") as directory:
            engine = EvidenceEngine(
                connectors,
                trace_store=SQLiteTraceStore(Path(directory) / "traces.sqlite3"),
                influence_controller=InfluenceController(),
                authority_resolver=AuthorityResolver(),
            )
            for case in cases:
                await asyncio.sleep(PAUSE_SECONDS)
                engine_results.append(await probe_engine(case, engine))
    return connector_results, engine_results


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="medical-ai-live-smoke",
        description="Check that the configured evidence sources answer synthetic questions. Prints counts only.",
    )
    parser.add_argument("--cases", required=True, help="path to a live-smoke-cases/1 JSON file")
    parser.add_argument("--json-out", help="write the JSON report here (default: print it)")
    parser.add_argument("--through-engine", action="store_true", help="also send each question through the engine")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        cases = load_cases(Path(str(args.cases)))
    except (OSError, ValueError) as error:
        print(f"live-source-smoke: invalid cases file: {error}", file=sys.stderr)
        return 2
    connector_results, engine_results = asyncio.run(_probe_all(cases, bool(args.through_engine)))
    document: dict[str, object] = {
        "schema": OUTPUT_SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "connectors": [asdict(result) for result in connector_results],
        "engine": [asdict(result) for result in engine_results],
    }
    text = json.dumps(document, indent=2, sort_keys=True) + "\n"
    if args.json_out:
        Path(str(args.json_out)).write_text(text, encoding="utf-8")
        probes = Counter(result.status for result in connector_results)
        outcomes = Counter(result.final_status for result in engine_results)
        print(f"live-source-smoke: connector probes {dict(sorted(probes.items()))}; engine outcomes {dict(sorted(outcomes.items()))}")
    else:
        sys.stdout.write(text)
    failed = any(result.status == "error" for result in connector_results) or any(
        result.final_status == ENGINE_ERROR for result in engine_results
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
