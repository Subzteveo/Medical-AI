"""C15: the live-source smoke reports connector health without ever emitting content.

Every test here uses fake connectors; nothing contacts a network. The CLI runs against
the real PubMed and ClinicalTrials.gov connectors only when an operator starts it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
import pytest
import yaml

from conftest import FakePubMedConnector, FakeTrialConnector
from medical_ai import api
from medical_ai.connectors.pubmed import PubMedConnector
from medical_ai.evals import live_source_smoke as smoke
from medical_ai.planner import is_patient_specific_or_identifying
from medical_ai.schemas import AnswerStatus, Passage

ROOT = Path(__file__).resolve().parents[1]
CASES_FILE = ROOT / "evals" / "live" / "smoke-cases-v0.1.json"
WORKFLOW = ROOT / ".github" / "workflows" / "live-source-smoke.yml"

QUERY_MARKER = "SYNTH-QUERY-4410"
PASSAGE_MARKER = "SYNTH-PASSAGE-7731"
KEY_MARKER = "SYNTH-KEY-9902"


class _Raises:
    name = "fake-raises"
    version = "fixture"
    source_class = "biomedical_literature"
    evidence_approved = True
    phi_approved = False

    def __init__(self, error: Exception):
        self.error = error

    async def search_and_fetch(self, query: str, limit: int = 5):
        raise self.error


def _status_error(code: int, text: str = "failed") -> httpx.HTTPStatusError:
    request = httpx.Request("GET", f"https://example.invalid/?term={QUERY_MARKER}")
    return httpx.HTTPStatusError(text, request=request, response=httpx.Response(code, request=request))


def _case(case_id: str = "lit-x", source_class: str = "biomedical_literature", query: str = QUERY_MARKER) -> dict[str, str]:
    return {"case_id": case_id, "source_class": source_class, "query": query}


def _write_cases(tmp_path: Path, cases: list[dict[str, str]], **overrides: object) -> Path:
    document: dict[str, object] = {"schema": "live-smoke-cases/1", "cases": cases}
    document.update(overrides)
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _use(monkeypatch: pytest.MonkeyPatch, connectors: dict[str, object]) -> None:
    monkeypatch.setattr(smoke, "build_connectors", lambda: connectors)
    monkeypatch.setattr(smoke, "PAUSE_SECONDS", 0.0)


def _run(tmp_path: Path, cases: list[dict[str, str]], *flags: str) -> tuple[int, dict[str, object], str]:
    out = tmp_path / "out.json"
    code = smoke.main(["--cases", str(_write_cases(tmp_path, cases)), "--json-out", str(out), *flags])
    text = out.read_text(encoding="utf-8") if out.exists() else ""
    return code, (json.loads(text) if text else {}), text


# ------------------------------------------------------------ never any content


def test_output_never_contains_query_or_passage_text(tmp_path, capsys, monkeypatch):
    passage = Passage(
        passage_id="p1", source_id="pubmed:123", section="RESULTS",
        text=f"{PASSAGE_MARKER} reduced symptom scores in the studied adult population.",
        locator="AbstractText[0]",
    )
    _use(monkeypatch, {
        "biomedical_literature": FakePubMedConnector(passages=[passage]),
        "clinical_trial_registry": FakeTrialConnector(),
    })
    code, data, text = _run(tmp_path, [_case()], "--through-engine")
    captured = capsys.readouterr()
    assert code == 0
    assert data["connectors"][0]["record_count"] == 1  # the run really happened
    everything = text + captured.out + captured.err
    assert QUERY_MARKER not in everything
    assert PASSAGE_MARKER not in everything


def test_error_text_never_reaches_output(tmp_path, capsys, monkeypatch):
    # httpx error messages carry the request URL, and therefore the search terms.
    _use(monkeypatch, {"biomedical_literature": _Raises(_status_error(503, f"Server error for term={QUERY_MARKER}"))})
    code, data, text = _run(tmp_path, [_case()])
    captured = capsys.readouterr()
    assert code == 1
    assert data["connectors"][0]["status"] == "error"
    assert QUERY_MARKER not in text + captured.out + captured.err


def test_api_key_never_in_output(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("NCBI_API_KEY", KEY_MARKER)
    monkeypatch.setattr(smoke, "PAUSE_SECONDS", 0.0)

    async def boom(self: PubMedConnector, query: str, limit: int = 5):
        raise httpx.ConnectError(f"cannot reach https://x.invalid/?api_key={self.api_key}&term={query}")

    monkeypatch.setattr(PubMedConnector, "search_and_fetch", boom)
    # Real build_connectors(): the key is configured on the connector, then leaks into the error text.
    code, data, text = _run(tmp_path, [_case()])
    captured = capsys.readouterr()
    assert code == 1
    assert data["connectors"][0]["http_status_class"] == "network"
    assert KEY_MARKER not in text + captured.out + captured.err


# ------------------------------------------------------------- result mapping


async def test_http_error_maps_to_status_class():
    case = smoke.SmokeCase("c1", "biomedical_literature", "an ordinary question")
    five = await smoke.probe_connector(case, _Raises(_status_error(503)))
    four = await smoke.probe_connector(case, _Raises(_status_error(404)))
    network = await smoke.probe_connector(case, _Raises(httpx.ConnectError("no route")))
    other = await smoke.probe_connector(case, _Raises(RuntimeError("unexpected")))
    assert (five.status, five.http_status_class, five.record_count) == ("error", "5xx", 0)
    assert (four.status, four.http_status_class) == ("error", "4xx")
    assert (network.status, network.http_status_class) == ("error", "network")
    assert (other.status, other.http_status_class) == ("error", "none")
    assert five.connector == "fake-raises" and five.case_id == "c1" and five.elapsed_ms >= 0


def test_a_connector_error_makes_the_run_fail(tmp_path, monkeypatch):
    _use(monkeypatch, {"biomedical_literature": _Raises(_status_error(503))})
    code, data, _ = _run(tmp_path, [_case()])
    assert code == 1
    assert data["connectors"][0]["http_status_class"] == "5xx"


def test_empty_result_is_empty_not_error(tmp_path, monkeypatch):
    _use(monkeypatch, {"biomedical_literature": FakePubMedConnector(sources=[], passages=[])})
    code, data, _ = _run(tmp_path, [_case()])
    result = data["connectors"][0]
    assert code == 0
    assert (result["status"], result["http_status_class"], result["record_count"]) == ("empty", "2xx", 0)


def test_unconfigured_source_class_is_reported_as_error(tmp_path, monkeypatch):
    _use(monkeypatch, {"biomedical_literature": FakePubMedConnector()})
    code, data, _ = _run(tmp_path, [_case("trial-x", "clinical_trial_registry")])
    assert code == 1
    assert data["connectors"][0]["status"] == "error"
    assert data["connectors"][0]["http_status_class"] == "none"


def test_cases_are_paced_to_respect_the_ncbi_rate_limit(tmp_path, monkeypatch):
    _use(monkeypatch, {"biomedical_literature": FakePubMedConnector()})
    monkeypatch.setattr(smoke, "PAUSE_SECONDS", 1.5)
    pauses: list[float] = []

    async def record(seconds: float) -> None:
        pauses.append(seconds)

    monkeypatch.setattr(smoke.asyncio, "sleep", record)
    _run(tmp_path, [_case("a"), _case("b"), _case("c")])
    assert pauses == [1.5, 1.5]


# ------------------------------------------------------------------ the engine


def test_through_engine_reports_status_without_text(tmp_path, monkeypatch):
    _use(monkeypatch, {
        "biomedical_literature": FakePubMedConnector(),
        "clinical_trial_registry": FakeTrialConnector(),
    })
    code, data, _ = _run(tmp_path, [_case("lit-x"), _case("trial-x", "clinical_trial_registry", "trial question")], "--through-engine")
    assert code == 0
    assert data["schema"] == "live-source-smoke/1"
    allowed = {status.value for status in AnswerStatus}
    assert [row["case_id"] for row in data["engine"]] == ["lit-x", "trial-x"]
    for row in data["engine"]:
        assert row["final_status"] in allowed
        assert set(row) == {"case_id", "final_status", "claim_count", "source_count", "connectors_used", "elapsed_ms"}
    assert data["engine"][0]["connectors_used"] == ["fake-pubmed"]


def test_engine_is_not_run_unless_asked(tmp_path, monkeypatch):
    _use(monkeypatch, {"biomedical_literature": FakePubMedConnector()})
    _, data, _ = _run(tmp_path, [_case()])
    assert data["engine"] == []


def test_engine_never_opens_configured_trace_db(tmp_path, monkeypatch):
    sentinel = tmp_path / "configured" / "traces.sqlite3"
    monkeypatch.setenv("MEDICAL_AI_TRACE_DB", str(sentinel))
    monkeypatch.setattr(api, "TRACE_DB", str(sentinel))
    _use(monkeypatch, {"biomedical_literature": FakePubMedConnector()})
    code, data, _ = _run(tmp_path, [_case()], "--through-engine")
    assert code == 0 and data["engine"]  # the engine really ran
    assert not sentinel.exists() and not sentinel.parent.exists()


# ------------------------------------------------------------------ cases file


def test_cases_file_is_synthetic_and_valid():
    cases = smoke.load_cases(CASES_FILE)
    ids = [case.case_id for case in cases]
    assert len(ids) == len(set(ids))
    assert ids == ["lit-01", "lit-02", "lit-03", "lit-04", "trial-01", "trial-02"]
    for source_class in ("biomedical_literature", "clinical_trial_registry"):
        assert sum(case.source_class == source_class for case in cases) >= 2
    assert not any(is_patient_specific_or_identifying(case.query) for case in cases)


@pytest.mark.parametrize(
    "document",
    [
        {"schema": "live-smoke-cases/1", "cases": [_case("a"), _case("a")]},
        {"schema": "live-smoke-cases/1", "cases": [{**_case("a"), "extra": "x"}]},
        {"schema": "live-smoke-cases/1", "cases": [_case("a")], "extra": "x"},
        {"schema": "live-smoke-cases/1", "cases": [_case("a", query="   ")]},
        {"schema": "live-smoke-cases/2", "cases": [_case("a")]},
        {"schema": "live-smoke-cases/1", "cases": [_case("a", source_class="regulator")]},
        {"schema": "live-smoke-cases/1", "cases": []},
        {"schema": "live-smoke-cases/1", "cases": [_case("a", query="Patient John Smith DOB 01/02/1980 has chest pain")]},
    ],
    ids=["duplicate-ids", "unknown-case-key", "unknown-top-key", "empty-query", "wrong-schema",
         "unknown-source-class", "no-cases", "identifying-text"],
)
def test_load_cases_rejects_bad_files(tmp_path, document):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        smoke.load_cases(path)
    # The refusal names the case, never the query text it refused.
    assert "John Smith" not in str(caught.value)


def test_main_reports_an_invalid_cases_file_without_running(tmp_path, capsys, monkeypatch):
    _use(monkeypatch, {"biomedical_literature": FakePubMedConnector()})
    path = tmp_path / "cases.json"
    path.write_text("{not json", encoding="utf-8")
    assert smoke.main(["--cases", str(path)]) == 2
    assert "not json" not in capsys.readouterr().out


# -------------------------------------------------------------------- workflow


def test_live_smoke_workflow_is_manual_only():
    text = WORKFLOW.read_text(encoding="utf-8")
    workflow = yaml.safe_load(text)
    # PyYAML reads the bare `on:` key as the boolean True.
    triggers = workflow[True]
    assert set(triggers) == {"workflow_dispatch"}
    inputs = triggers["workflow_dispatch"]["inputs"]
    assert inputs["through_engine"]["type"] == "boolean" and inputs["through_engine"]["default"] is True
    assert workflow["permissions"] == {"contents": "read"}
    assert "actions/upload-artifact" in text and "retention-days: 30" in text
    assert "secrets.NCBI_EMAIL" in text and "secrets.NCBI_API_KEY" in text
    # Secrets only ever arrive by reference, never as a literal value.
    for name in ("NCBI_EMAIL", "NCBI_API_KEY"):
        for match in re.finditer(rf"{name}:\s*(.+)", text):
            assert match.group(1).strip() == "${{ secrets." + name + " }}", match.group(0)
