"""C11a: every answer state has plain-language copy that does not overstate what the
tool established, and the catalogue matches the wording the page already uses."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

import medical_ai.api as api
from medical_ai.answer_states import answer_state_catalogue
from medical_ai.schemas import AnswerStatus

PAGE = Path(__file__).resolve().parents[1] / "src/medical_ai/static/index.html"
TOKEN = "states-test-token-" + ("E" * 40)
SECRET = "states-session-secret-" + ("S" * 40)
OVERCLAIMING = re.compile(r"verified|validated|approved for clinical|\bsafe\b", re.IGNORECASE)
SUPPORTED = {AnswerStatus.ANSWER_SUPPORTED, AnswerStatus.ANSWER_SUPPORTED_WITH_QUALIFICATIONS}


def _page_object(name: str) -> dict[str, str]:
    html = PAGE.read_text(encoding="utf-8")
    body = re.search(rf"const {name} = \{{(.*?)\n\s*\}};", html, flags=re.DOTALL)
    assert body, name
    return dict(re.findall(r"([A-Z_]+): '([^']*)'", body.group(1)))


def test_every_status_has_entry_and_no_overclaiming_words():
    catalogue = answer_state_catalogue()
    statuses = [entry.status for entry in catalogue.entries]
    assert sorted(statuses) == sorted(AnswerStatus) and len(statuses) == len(set(statuses))
    for entry in catalogue.entries:
        for text in (entry.headline, entry.explanation, entry.next_action):
            assert text.strip(), entry.status
            assert OVERCLAIMING.search(text) is None, (entry.status, text)


def test_supported_flag_matches_supported_states():
    for entry in answer_state_catalogue().entries:
        assert entry.supported is (entry.status in SUPPORTED)


def test_headlines_match_ui_status_titles():
    titles = _page_object("statusTitles")
    assert {entry.status.value: entry.headline for entry in answer_state_catalogue().entries} == titles


def test_unsupported_explanations_match_ui_descriptions():
    descriptions = _page_object("descriptions")
    for entry in answer_state_catalogue().entries:
        if not entry.supported:
            assert entry.explanation == descriptions[entry.status.value], entry.status


def _configure(monkeypatch):
    monkeypatch.setenv(
        "MEDICAL_AI_PILOT_ACCESS_JSON",
        json.dumps({"participants": [{
            "participant_id": "states-user",
            "credential_id": "states-credential",
            "token_sha256": hashlib.sha256(TOKEN.encode("utf-8")).hexdigest(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "revoked": False,
        }]}),
    )
    monkeypatch.setenv("MEDICAL_AI_PILOT_SESSION_SECRET", SECRET)


def test_answer_states_requires_auth(monkeypatch):
    _configure(monkeypatch)
    assert TestClient(api.app).get("/v1/answer-states").status_code == 401


def test_answer_states_endpoint(monkeypatch):
    _configure(monkeypatch)
    response = TestClient(api.app).get("/v1/answer-states", headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body == answer_state_catalogue().model_dump(mode="json")
    assert len(body["entries"]) == len(AnswerStatus)


def _page_strings(name: str) -> dict[str, str]:
    html = PAGE.read_text(encoding="utf-8")
    body = re.search(rf"const {name} = \{{(.*?)\n\s*\}};", html, flags=re.DOTALL)
    assert body, name
    return dict(re.findall(r"([a-z]+): '([^']*)'", body.group(1)))


def test_source_safety_hold_copy_matches_page_and_does_not_blame_the_question():
    # A benign question is held when a retrieved source holds a statement classified as
    # high consequence. The status and the whole-answer hold stay; only the words differ.
    from medical_ai.answer_states import SOURCE_SAFETY_HOLD

    assert _page_strings("sourceSafetyHold") == SOURCE_SAFETY_HOLD
    assert set(SOURCE_SAFETY_HOLD) == {"headline", "explanation", "limit", "detail", "next"}
    question_level = {e.status: e for e in answer_state_catalogue().entries}[AnswerStatus.HIGH_CONSEQUENCE_VERIFICATION_FAILED]
    assert SOURCE_SAFETY_HOLD["headline"] != question_level.headline
    for text in SOURCE_SAFETY_HOLD.values():
        assert text.strip() and OVERCLAIMING.search(text) is None, text
        assert "safety-related question" not in text and "\u2014" not in text, text
