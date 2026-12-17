"""C10: the source directory reports each source's status from configuration and the
trusted resolver mapping; it never asserts a status of its own."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

import medical_ai.api as api
from medical_ai.authority_policy import compile_aggregation_policy, compile_authority_policy
from medical_ai.authority_resolver import mapped_source_classes
from medical_ai.source_directory import AUTHORITY_POLICY_FILES, AGGREGATION_POLICY_FILE, build_source_directory

TOKEN = "sources-test-token-" + ("D" * 40)
SECRET = "sources-session-secret-" + ("S" * 40)
OVERCLAIMING = re.compile(r"verified|validated|approved for clinical|\bsafe\b", re.IGNORECASE)


class FakeRegulatorConnector:
    name = "fake-regulator-register"
    version = "fixture-1"
    source_class = "regulator_register"
    evidence_approved = True
    phi_approved = False

    async def search_and_fetch(self, query: str, limit: int = 5):
        return [], []


def _by_class(directory):
    return {entry.source_class: entry for entry in directory.entries}


def test_pubmed_and_trials_live(fake_registry):
    entries = _by_class(build_source_directory(fake_registry, mapped_source_classes()))
    for source_class in ("biomedical_literature", "clinical_trial_registry"):
        entry = entries[source_class]
        assert entry.status == "live"
        assert entry.configured and entry.authority_mapped and entry.evidence_approved
        assert entry.phi_approved is False and entry.plane == "EVIDENCE"
    assert entries["biomedical_literature"].display_name == "PubMed"
    assert entries["clinical_trial_registry"].display_name == "ClinicalTrials.gov"


def test_status_derives_from_resolver_mapping(fake_registry):
    registry = {**fake_registry, "regulator_register": FakeRegulatorConnector()}
    entries = _by_class(build_source_directory(registry, mapped_source_classes()))
    assert "regulator_register" not in mapped_source_classes()
    assert entries["regulator_register"].configured is True
    assert entries["regulator_register"].authority_mapped is False
    assert entries["regulator_register"].status == "configured_fail_closed"
    # Removing the mapping for a configured class removes its live status too.
    unmapped = _by_class(build_source_directory(fake_registry, frozenset({"clinical_trial_registry"})))
    assert unmapped["biomedical_literature"].status == "configured_fail_closed"
    assert unmapped["clinical_trial_registry"].status == "live"


def test_unapproved_or_mismatched_connector_not_live(fake_registry, fake_connector):
    fake_connector.evidence_approved = False
    entries = _by_class(build_source_directory(fake_registry, mapped_source_classes()))
    assert entries["biomedical_literature"].status == "configured_fail_closed"
    mismatched = {"clinical_trial_registry": fake_registry["biomedical_literature"]}
    fake_connector.evidence_approved = True
    entries = _by_class(build_source_directory(mismatched, mapped_source_classes()))
    assert entries["biomedical_literature"].status == "configured_fail_closed"


def test_known_source_missing_from_configuration_is_not_connected(fake_registry):
    only_pubmed = {"biomedical_literature": fake_registry["biomedical_literature"]}
    entries = _by_class(build_source_directory(only_pubmed, mapped_source_classes()))
    assert entries["clinical_trial_registry"].status == "not_connected"
    assert entries["clinical_trial_registry"].configured is False
    assert entries["clinical_trial_registry"].connector_name is None


def test_planned_sources_listed_and_never_live(fake_registry):
    directory = build_source_directory(fake_registry, mapped_source_classes())
    names = " ".join(item.name for item in directory.planned)
    assert "TGA" in names and "PBS" in names and "SNOMED CT-AU" in names
    assert {item.plane for item in directory.planned} <= {"EVIDENCE", "TERMINOLOGY"}


def test_digests_equal_compiled_policies(fake_registry):
    directory = build_source_directory(fake_registry, mapped_source_classes())
    expected = {name: compile_authority_policy(name).policy_digest for name in AUTHORITY_POLICY_FILES}
    expected[AGGREGATION_POLICY_FILE] = compile_aggregation_policy(AGGREGATION_POLICY_FILE).policy_digest
    assert directory.authority_policy_digests == expected
    assert len(expected) == 4


def test_no_overclaiming_words_in_directory_text(fake_registry):
    registry = {**fake_registry, "regulator_register": FakeRegulatorConnector()}
    text = build_source_directory(registry, mapped_source_classes()).model_dump_json()
    assert OVERCLAIMING.search(text) is None, OVERCLAIMING.search(text)


def _configure(monkeypatch, fake_registry):
    monkeypatch.setenv(
        "MEDICAL_AI_PILOT_ACCESS_JSON",
        json.dumps({"participants": [{
            "participant_id": "sources-user",
            "credential_id": "sources-credential",
            "token_sha256": hashlib.sha256(TOKEN.encode("utf-8")).hexdigest(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "revoked": False,
        }]}),
    )
    monkeypatch.setenv("MEDICAL_AI_PILOT_SESSION_SECRET", SECRET)
    monkeypatch.setattr(api, "build_connectors", lambda: fake_registry)


def test_sources_requires_auth(monkeypatch, fake_registry):
    _configure(monkeypatch, fake_registry)
    response = TestClient(api.app).get("/v1/sources")
    assert response.status_code == 401


def test_sources_endpoint_reports_configured_connectors(monkeypatch, fake_registry):
    _configure(monkeypatch, fake_registry)
    response = TestClient(api.app).get("/v1/sources", headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    statuses = {entry["source_class"]: entry["status"] for entry in body["entries"]}
    assert statuses == {"biomedical_literature": "live", "clinical_trial_registry": "live"}
    assert body["engine_version"] and body["influence_policy_version"]
