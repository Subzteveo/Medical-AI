"""Evidence Atlas static contract and safety invariants."""
from pathlib import Path

import yaml
from fastapi.testclient import TestClient
from medical_ai.api import app

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src/medical_ai/static/index.html"
VISUAL_WORKFLOW = ROOT / ".github/workflows/evidence-atlas-visual.yml"
A11Y_SCRIPT = ROOT / "scripts/evidence_atlas_a11y.cjs"
SERVER_HELPER = ROOT / "scripts/evidence_atlas_server.cjs"
E2E_SCRIPT = ROOT / "scripts/evidence_atlas_e2e.cjs"

def test_evidence_atlas_navigation_and_accessibility_structure():
    html = PAGE.read_text(encoding="utf-8")
    assert "Evidence Atlas" in html
    for key in ("view-search", "view-map", "view-directory", "tab-search", "tab-map", "tab-directory"):
        assert f'id="{key}"' in html
    assert 'role="tablist"' in html and 'role="tabpanel"' in html
    assert 'id="answer-heading" tabindex="-1"' in html
    assert 'aria-live="polite"' in html and 'label for="question"' in html
    assert "ArrowRight" in html and "ArrowLeft" in html
    assert ":focus-visible" in html and "@media(max-width:760px)" in html

def test_evidence_atlas_safe_claim_rendering_contract():
    html = PAGE.read_text(encoding="utf-8")
    assert "validateResponse(data)" in html
    assert "integrity && supportedStates.has(data.status) ? data.claims : []" in html
    assert "No supported finding could be shown" in html
    assert "descriptions[displayStatus]" in html
    assert "new URL(value)" in html and "url.protocol === 'https:'" in html
    assert "textContent" in html and "innerHTML" not in html
    assert "data.answer_markdown.replace" not in html

def test_evidence_atlas_preserves_pilot_access_and_authority_boundaries():
    html = PAGE.read_text(encoding="utf-8")
    assert "/v1/evidence/query" in html
    assert "Do not enter anyone\'s personal medical details." in html
    assert "Do not enter personal patient details" in html
    assert "Australian medicines information" in html and "Not available yet" in html
    assert "ClinicalTrials.gov" in html
    anon = TestClient(app).get("/")
    # Without pilot configuration the existing gate fails closed (503).
    # With configuration an anonymous visitor sees the access shell (200).
    assert anon.status_code in (200, 503)
    assert 'id="query-form"' not in anon.text
    if anon.status_code == 200:
        assert "Welcome to Medical AI" in anon.text

def test_plain_language_interface_keeps_existing_checks():
    html = PAGE.read_text(encoding="utf-8")
    assert "What would you like to research?" in html
    assert "Search research" in html
    assert "Read the supporting passage" in html
    assert "statusTitles[displayStatus]" in html
    assert "validateResponse(data)" in html
    assert "integrity && supportedStates.has(data.status) ? data.claims : []" in html
    for retired_label in ("Backend result state", "Evidence Passport", "Engineering alpha", "Admitted sources", "PHI approval"):
        assert retired_label not in html
    assert "Not for treatment decisions" in html
    assert "Study quality not assessed" in html


def test_visual_workflow_runs_the_accessibility_script():
    document = yaml.safe_load(VISUAL_WORKFLOW.read_text(encoding="utf-8"))
    triggers = document["on"] if "on" in document else document[True]  # PyYAML reads `on:` as True
    paths = triggers["pull_request"]["paths"]
    for script in ("scripts/evidence_atlas_a11y.cjs", "scripts/evidence_atlas_server.cjs"):
        assert script in paths, script
    steps = document["jobs"]["visual"]["steps"]
    commands = "\n".join(step.get("run", "") for step in steps)
    assert "axe-core@4.14.1" in commands, "axe-core must be installed at the pinned version"
    assert "node scripts/evidence_atlas_a11y.cjs" in commands
    upload = next(step for step in steps if str(step.get("uses", "")).startswith("actions/upload-artifact"))
    assert "/tmp/medical-ai-evidence-atlas-a11y/" in upload["with"]["path"]


def test_a11y_script_stops_its_server_when_the_browser_will_not_launch():
    # If chromium.launch() rejects outside the try/finally, the already started FastAPI child is
    # never stopped and its open pipes keep Node running instead of reporting the failure.
    source = A11Y_SCRIPT.read_text(encoding="utf-8")
    body = source[source.index("async function run()"):]
    assert body.index("chromium.launch(") > body.index("try {"), "launch must run inside the try"
    cleanup = body[body.index("} finally {"):]
    assert "server.stop()" in cleanup
    assert "if (browser)" in cleanup, "cleanup must cope with a browser that never started"


def test_browser_scripts_share_one_server_helper():
    assert "exports" in SERVER_HELPER.read_text(encoding="utf-8") and "startServer" in SERVER_HELPER.read_text(encoding="utf-8")
    for script in (E2E_SCRIPT, A11Y_SCRIPT):
        text = script.read_text(encoding="utf-8")
        assert "require('./evidence_atlas_server.cjs')" in text, script.name
        assert "spawn(" not in text, f"{script.name} must not start its own server"


def test_accessibility_script_makes_no_conformance_claim():
    header = A11Y_SCRIPT.read_text(encoding="utf-8").split("'use strict'")[0]
    assert "not a WCAG conformance claim" in header
    assert "real assistive technology" in header
    assert "CSP is unchanged" in header or "Content-Security-Policy is unchanged" in header
