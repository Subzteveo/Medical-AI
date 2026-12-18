"""Static checks on the proposed Render sharing asset and its owner guide.

These tests read files only. They prove the Blueprint keeps the app's security shape
(secrets generated or pasted, never committed; secure cookies; one worker; rate limits on;
no automatic deploy on merge). They do not prove that Render builds or runs the image.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from medical_ai import access, settings

ROOT = Path(__file__).resolve().parents[1]
BLUEPRINT = ROOT / "render.yaml"
GUIDE = ROOT / "docs" / "SHARE_WITH_A_LINK.md"
README = ROOT / "README.md"


def _service() -> dict[str, object]:
    data = yaml.safe_load(BLUEPRINT.read_text(encoding="utf-8"))
    services = data["services"]
    assert len(services) == 1
    return services[0]


def _env() -> dict[str, dict[str, object]]:
    entries = _service()["envVars"]
    assert isinstance(entries, list)
    keyed = {entry["key"]: entry for entry in entries}
    assert len(keyed) == len(entries), "duplicate environment keys"
    return keyed


def test_blueprint_builds_the_pinned_dockerfile_and_checks_readiness():
    service = _service()
    assert service["type"] == "web"
    assert service["runtime"] == "docker"
    assert service["dockerfilePath"] == "./Dockerfile"
    assert service["healthCheckPath"] == "/health/ready"


def test_blueprint_disables_code_auto_deploy():
    assert _service()["autoDeployTrigger"] == "off"


def test_secrets_are_generated_or_pasted_never_committed():
    env = _env()
    for key in (settings.TRACE_HMAC_KEY_ENV, access.SESSION_SECRET_ENV):
        assert env[key] == {"key": key, "generateValue": True}
    assert env[settings.ACCESS_JSON_ENV] == {"key": settings.ACCESS_JSON_ENV, "sync": False}
    assert settings.ACCESS_FILE_ENV not in env, "the free plan keeps no files; use the JSON setting"
    assert "NCBI_API_KEY" not in env or "value" not in env["NCBI_API_KEY"]


def test_blueprint_keeps_the_shared_use_safeguards():
    env = _env()
    assert env["MEDICAL_AI_PILOT_COOKIE_SECURE"]["value"] == "true"
    assert env["MEDICAL_AI_WORKERS"]["value"] == "1"
    assert env["MEDICAL_AI_RATE_LIMIT_ENABLED"]["value"] == "true"
    assert env["MEDICAL_AI_TRUSTED_PROXY_COUNT"]["value"] == "1"
    assert int(str(env["MEDICAL_AI_RATE_LIMIT_ACCESS_PER_MINUTE"]["value"])) <= 10
    assert int(str(env["MEDICAL_AI_RATE_LIMIT_QUERY_PER_MINUTE"]["value"])) <= 30


def test_every_blueprint_setting_is_one_the_app_reads_or_render_uses():
    source = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "src" / "medical_ai").glob("*.py"))
    for key in _env():
        if key == "PORT":
            continue
        assert f'"{key}"' in source, f"{key} is not read by the app"


def test_guide_states_status_safeguards_and_the_owner_steps():
    text = " ".join(GUIDE.read_text(encoding="utf-8").split())
    assert "Status: proposed" in text
    assert "NO-GO" in text
    assert "research and learning only" in text
    assert "Never put a code inside the link" in text
    assert "medical-ai-admin invite --allowlist" in text
    assert "MEDICAL_AI_PILOT_ACCESS_JSON" in text
    assert "Not yet tried" in text


def test_guide_discloses_singapore_and_requires_hosting_privacy_decision():
    assert _service()["region"] == "singapore"
    text = " ".join(GUIDE.read_text(encoding="utf-8").split())
    assert "databases in Singapore" in text
    assert "Before creating or deploying it" in text
    assert "revised hosting and privacy decision" in text
    assert "does not change the NO-GO release status" in text


def test_guide_preserves_unresolved_medical_device_classification():
    text = " ".join(GUIDE.read_text(encoding="utf-8").split())
    assert "medical-device classification and any exemption remain unresolved" in text
    assert "is not a medical device" not in text


def test_guide_requires_disabling_blueprint_auto_sync():
    text = " ".join(GUIDE.read_text(encoding="utf-8").split())
    assert "Disable Blueprint Auto Sync" in text
    assert "Do not merge or sync Blueprint changes until Auto Sync is disabled" in text


def test_guide_requires_current_allowlist_before_every_edit():
    text = " ".join(GUIDE.read_text(encoding="utf-8").split())
    assert "Before every addition or removal" in text
    assert "copy the current `MEDICAL_AI_PILOT_ACCESS_JSON`" in text
    assert "replacing any local copy" in text
    assert "restore revoked credentials" in text


def test_readme_points_to_the_guide():
    assert "docs/SHARE_WITH_A_LINK.md" in README.read_text(encoding="utf-8")
