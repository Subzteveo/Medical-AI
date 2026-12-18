"""Documentation truth checks (chunk C16).

Static checks over the operator and tester documents. They read files and the code's own
registries (routes, connectors, admin commands). They prove the documents name things that
exist and do not use claim words the evidence does not support; they do not prove that any
procedure in the documents works on a host.
"""

from __future__ import annotations

import re
from pathlib import Path

from medical_ai import admin_cli
from medical_ai.api import app, build_connectors

ROOT = Path(__file__).resolve().parents[1]
ARCHITECTURE = ROOT / "project_docs" / "ARCHITECTURE_AND_CONTRACTS.md"
RUNBOOK = ROOT / "project_docs" / "RUNBOOK.md"
INVENTORY = ROOT / "docs" / "PILOT_DATA_INVENTORY.md"
GUIDE = ROOT / "docs" / "TESTER_GUIDE.md"
PRIVACY = ROOT / "docs" / "PRIVACY_ARCHITECTURE.md"
LIMITATIONS = ROOT / "docs" / "KNOWN_LIMITATIONS.md"
SOURCE_MAP = ROOT / "docs" / "SOURCE_MAP.md"
ENV_EXAMPLE = ROOT / "deploy" / "medical-ai.env.example"
ENV_FILE_FLAG = "--env-file /etc/medical-ai/medical-ai.env"

NEW_DOCS = (RUNBOOK, INVENTORY, GUIDE)
OVERCLAIM = re.compile(r"verified|validated|approved for clinical|\bsafe\b", re.IGNORECASE)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _flat(path: Path) -> str:
    """Lower-cased text with line wraps collapsed, so a wrapped phrase still matches."""
    return " ".join(_text(path).split()).lower()


def test_every_api_route_is_documented():
    document = _text(ARCHITECTURE)
    schema_routes = 0
    for route in app.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if path is None or not methods:
            continue
        if getattr(route, "include_in_schema", False):
            schema_routes += 1
        for method in sorted(set(methods) - {"HEAD", "OPTIONS"}):
            assert f"`{method} {path}`" in document, f"{method} {path} is not in ARCHITECTURE_AND_CONTRACTS.md"
    assert schema_routes >= 4, "the route registry looks empty; the check proved nothing"


def test_new_docs_avoid_overclaiming():
    for path in NEW_DOCS:
        hits = [match.group(0) for match in OVERCLAIM.finditer(_text(path))]
        assert not hits, f"{path.name} uses claim words the evidence does not support: {hits}"


def test_new_docs_state_that_nothing_was_run_on_a_host():
    for path in (RUNBOOK, INVENTORY):
        text = _text(path).lower()
        assert "proposed" in text and "unproven" in text, path.name
        assert "not authorised" in text, path.name


def test_tester_guide_warns_against_patient_details_and_explains_withheld_answers():
    text = _text(GUIDE).lower()
    assert "research and learning only" in text
    assert "do not enter" in text and "patient" in text
    assert "withheld" in text and "common" in text
    assert "download" in text
    assert "contact named in your invitation" in text


def test_tester_guide_invents_no_contact_details_or_links():
    text = _text(GUIDE)
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text), "the guide must not name an email address"
    assert not re.search(r"https?://", text), "the guide must not link anywhere"
    assert not re.search(r"\+?\d[\d\s()-]{7,}\d", text), "the guide must not name a phone number"


def test_egress_inventory_matches_configured_connectors():
    text = _text(PRIVACY)
    for connector in build_connectors().values():
        assert connector.name in text, f"{connector.name} is not in the egress inventory"
    section = text.split("## Network egress inventory", 1)[1].split("\n## ", 1)[0]
    for host in ("eutils.ncbi.nlm.nih.gov", "clinicaltrials.gov"):
        assert host in section, host
    for planned in ("pbs.gov.au", "tga.gov.au"):
        assert planned not in section.lower(), f"{planned} is not an egress path until the authority kernel exists"


def test_runbook_names_only_real_commands_files_units_and_settings():
    text = _text(RUNBOOK)
    listed = re.search(r"\{([a-z,-]+)\}", admin_cli._parser().format_help())
    assert listed, "could not read the admin command list"
    commands = set(listed.group(1).split(","))
    # "--entrypoint medical-ai-admin app restore" puts the compose service name before the command.
    used = set(re.findall(r"medical-ai-admin (?:app )?([a-z][a-z-]*)", text))
    assert used, "the runbook names no admin command"
    assert used <= commands, f"unknown admin commands in the runbook: {sorted(used - commands)}"

    for relative in set(re.findall(r"\bdeploy/[A-Za-z0-9._-]+", text)):
        assert (ROOT / relative).exists(), f"{relative} does not exist"

    settings_sources = _text(ENV_EXAMPLE) + "\n".join(
        path.read_text(encoding="utf-8") for path in (ROOT / "src" / "medical_ai").glob("*.py")
    )
    for name in set(re.findall(r"\bMEDICAL_AI_[A-Z_]+\b", text)):
        assert name in settings_sources or name == "MEDICAL_AI_IMAGE_TAG", f"{name} is not a setting this code reads"

    compose_lines = [line for line in text.splitlines() if re.search(r"docker compose\s+-", line)]
    assert compose_lines, "the runbook shows no compose command"
    for line in compose_lines:
        assert ENV_FILE_FLAG in line, line


def test_runbook_covers_every_procedure_the_plan_requires():
    text = _text(RUNBOOK).lower()
    for heading in (
        "start and stop",
        "upgrade",
        "roll back",
        "rotate secrets",
        "invitation lifecycle",
        "incident handling",
        "accidental patient",
        "backup and restore drill",
        "allowlist copy",
    ):
        assert heading in text, heading
    assert "revoc" in text  # the allowlist-copy warning is about reviving revoked access


def test_pilot_data_inventory_covers_each_data_class():
    text = _text(INVENTORY).lower()
    for data_class in (
        "question",
        "trace record",
        "session",
        "allowlist",
        "invitation code",
        "environment file",
        "application log",
        "access log",
        "backup",
        "downloaded result",
        "certificate",
    ):
        assert data_class in text, data_class
    for column in ("purpose", "location", "access", "retention", "deletion"):
        assert column in text, column


def test_known_limitations_record_the_live_withholding_rate():
    text = _text(LIMITATIONS)
    assert "17 December 2026" in text
    assert re.search(r"\b\d+ of \d+\b", text), "the measured withholding rate is missing"
    assert "withheld" in text and "high-consequence" in text


def test_source_map_records_the_live_probe_without_adding_authorities():
    text = _text(SOURCE_MAP)
    assert "17 December 2026" in text
    # The planned Australian authorities stay "Not implemented".
    for planned in ("TGA", "PBS"):
        row = next(line for line in text.splitlines() if line.startswith(f"| {planned} "))
        assert "Not implemented" in row, row


def test_deploy_guide_does_not_say_a_restore_signs_people_out():
    text = " ".join(_text(ROOT / "deploy" / "README.md").split())
    assert "people sign in again" not in text, "sessions live in a separate file that a trace restore never touches"
    assert "does not sign anyone out" in text
    assert "MEDICAL_AI_PILOT_SESSION_SECRET" in text.split("does not sign anyone out", 1)[1][:200]


def test_runbook_warns_never_to_reuse_a_participant_id():
    text = _flat(RUNBOOK)
    # Trace ownership follows the participant id, so a reused id hands one person's records to another.
    assert "never reuse a participant id" in text
    assert "trace records" in text.split("never reuse a participant id", 1)[1][:400]


def test_runbook_accidental_patient_steps_use_only_tools_the_runbook_documents():
    text = _flat(RUNBOOK)
    # Trace records are owner-only, so an operator cannot "read the record's status" with any documented tool.
    assert "read the trace record" not in text
    assert "assume the wording was sent" in text


def test_tester_guide_does_not_overstate_record_privacy():
    text = _flat(GUIDE)
    assert "private to the person whose search made them" not in text
    assert "other testers cannot see your records" in text


def test_runbook_rollback_puts_the_known_good_image_back_under_the_local_name():
    # After a rollback medical-ai:local is still the failed build. If the override is simply
    # removed, the next upgrade copies that image over medical-ai:previous, the only good one.
    flat = _flat(RUNBOOK)
    section = flat[flat.index("## roll back"):flat.index("## rotate secrets")]
    retag = "docker tag medical-ai:previous medical-ai:local"
    clear = "delete the `medical_ai_image_tag` line"
    assert retag in section
    assert clear in section
    assert section.index(retag) < section.index(clear), "retag the good image before clearing the override"
