"""Static checks on the container and deployment assets (chunk C3).

These tests read files only. They prove the shipped assets keep their security
shape; they do not build or run an image. Image build and the running-container
smoke are exercised by the ``container-smoke`` CI job.
"""

from __future__ import annotations

import importlib.util
import json
import re
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "Dockerfile"
DOCKERIGNORE = ROOT / ".dockerignore"
COMPOSE = ROOT / "deploy" / "docker-compose.yml"
LOCK = ROOT / "deploy" / "requirements.lock.txt"
ENV_EXAMPLE = ROOT / "deploy" / "medical-ai.env.example"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
GITIGNORE = ROOT / ".gitignore"
DEVCONTAINER = ROOT / ".devcontainer" / "devcontainer.json"
README = ROOT / "README.md"
CODESPACES_LINK = "https://codespaces.new/Subzteveo/Medical-AI?quickstart=1"

PIN = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)==(?P<version>[0-9][A-Za-z0-9._+!-]*)$")


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _dockerfile_instructions() -> list[str]:
    """Logical Dockerfile instructions with continuations joined and comments dropped."""
    logical: list[str] = []
    pending = ""
    for raw in DOCKERFILE.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if not pending and (not line.strip() or line.lstrip().startswith("#")):
            continue
        if line.endswith("\\"):
            pending += line[:-1] + " "
            continue
        logical.append((pending + line).strip())
        pending = ""
    return logical


def _compose_app() -> dict:
    document = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    app = document["services"]["app"]
    assert isinstance(app, dict)
    return app


# ---------------------------------------------------------------- Dockerfile


def test_dockerfile_runs_as_pinned_non_root_user():
    instructions = _dockerfile_instructions()
    users = [line.split(None, 1)[1] for line in instructions if line.upper().startswith("USER ")]
    assert users, "Dockerfile must set a USER"
    assert users[-1].split(":")[0] == "10001"


def test_dockerfile_base_image_is_digest_pinned():
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert re.search(r"python:3\.12-slim-bookworm@sha256:[0-9a-f]{64}", text)
    for instruction in _dockerfile_instructions():
        if instruction.upper().startswith("FROM "):
            image = instruction.split()[1]
            assert image.startswith("${") or "@sha256:" in image or image in {"build", "runtime"}, (
                f"unpinned base image: {image}"
            )


def test_dockerfile_has_healthcheck_entrypoint_and_state_volume():
    instructions = _dockerfile_instructions()
    upper = [line.upper() for line in instructions]
    assert any(line.startswith("HEALTHCHECK ") for line in upper)
    assert 'ENTRYPOINT ["medical-ai-serve"]' in instructions
    assert any(line.startswith("VOLUME ") and "/var/lib/medical-ai" in line for line in instructions)
    assert any("/health" in line for line in instructions if line.upper().startswith("HEALTHCHECK "))


def test_dockerfile_never_uses_add_or_remote_install_shortcuts():
    for instruction in _dockerfile_instructions():
        verb = instruction.split(None, 1)[0].upper()
        assert verb != "ADD", instruction
        assert "curl " not in instruction and "wget " not in instruction, instruction
        assert "| sh" not in instruction and "| bash" not in instruction, instruction


def test_dockerfile_installs_locked_dependencies_then_package_without_dependencies():
    runs = [line for line in _dockerfile_instructions() if line.upper().startswith("RUN ")]
    joined = "\n".join(runs)
    assert "-r deploy/requirements.lock.txt" in joined
    assert "pip install --no-deps ." in joined
    assert joined.index("-r deploy/requirements.lock.txt") < joined.index("pip install --no-deps .")


def test_dockerfile_sets_state_locations_and_listens_on_all_interfaces_inside_container_only():
    envs = " ".join(line for line in _dockerfile_instructions() if line.upper().startswith("ENV "))
    assert "MEDICAL_AI_HOST=0.0.0.0" in envs
    assert "MEDICAL_AI_PORT=8000" in envs
    assert "MEDICAL_AI_TRACE_DB=/var/lib/medical-ai/medical_ai_traces.sqlite3" in envs
    assert "MEDICAL_AI_PILOT_SESSION_DB=/var/lib/medical-ai/pilot_sessions.sqlite3" in envs
    # No secret may be baked into an image layer.
    for name in ("HMAC_KEY", "SESSION_SECRET", "API_KEY", "ACCESS_JSON", "TOKEN"):
        assert name not in envs


def test_dockerfile_never_copies_tests_docs_or_secrets_into_the_image():
    copies = [line for line in _dockerfile_instructions() if line.upper().startswith("COPY ")]
    for line in copies:
        assert not re.search(r"\b(tests|project_docs|docs|\.git|\.env)\b", line), line
    ignore = DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
    assert "**" in ignore or "*" in ignore, ".dockerignore must default-deny the build context"
    for allowed in ("!src", "!pyproject.toml", "!README.md", "!deploy/requirements.lock.txt"):
        assert allowed in ignore


# ------------------------------------------------------------------- compose


def test_compose_app_has_no_published_host_port():
    app = _compose_app()
    assert "ports" not in app


def test_compose_app_is_hardened():
    app = _compose_app()
    assert app["read_only"] is True
    assert "/tmp" in app["tmpfs"]
    assert app["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in app["security_opt"]
    assert str(app["user"]) == "10001:10001"
    assert app.get("privileged") is not True
    assert "cap_add" not in app
    assert app.get("network_mode") != "host"


def test_compose_app_reads_secrets_from_an_out_of_repository_env_file_and_mounts_state():
    app = _compose_app()
    assert app["env_file"] == "/etc/medical-ai/medical-ai.env" or app["env_file"] == [
        "/etc/medical-ai/medical-ai.env"
    ]
    assert any(str(volume).endswith(":/var/lib/medical-ai") for volume in app["volumes"])
    for volume in app["volumes"]:
        assert "docker.sock" not in str(volume)
    text = COMPOSE.read_text(encoding="utf-8")
    for secret_name in ("HMAC_KEY", "SESSION_SECRET", "API_KEY"):
        assert not re.search(rf"{secret_name}\s*[:=]\s*\S", text), secret_name


# ----------------------------------------------------------------- lock file


def _lock_pins() -> dict[str, str]:
    pins: dict[str, str] = {}
    for number, raw in enumerate(LOCK.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = PIN.fullmatch(line)
        assert match, f"lock line {number} is not an exact name==version pin: {line!r}"
        name = _normalise(match["name"])
        assert name not in pins, f"duplicate lock entry: {name}"
        pins[name] = match["version"]
    return pins


def test_lock_file_is_exact_pins_only_and_covers_direct_dependencies():
    pins = _lock_pins()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    for requirement in project["dependencies"]:
        match = PIN.fullmatch(requirement)
        assert match, f"direct dependency is not exact-pinned: {requirement}"
        assert pins[_normalise(match["name"])] == match["version"], requirement
    # Transitive pins are what make the image reproducible.
    for transitive in ("starlette", "pydantic-core", "anyio", "h11", "click"):
        assert transitive in pins


def test_lock_file_excludes_development_and_project_packages():
    pins = _lock_pins()
    for name in ("pytest", "pytest-asyncio", "pyright", "medical-ai-evidence-workbench"):
        assert name not in pins


# --------------------------------------------------------------- env example


def _env_example_assignments() -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, _, value = line.partition("=")
        values[name.strip()] = value.strip()
    return values


def test_env_example_has_the_expected_name_and_no_secret_values():
    assert ENV_EXAMPLE.name == "medical-ai.env.example"
    assert not (ROOT / "deploy" / ".env.example").exists()
    values = _env_example_assignments()
    for secret_name in (
        "MEDICAL_AI_TRACE_HMAC_KEY",
        "MEDICAL_AI_PILOT_SESSION_SECRET",
    ):
        assert values[secret_name] == "", f"{secret_name} must be empty in the example"
    for optional_secret in ("NCBI_API_KEY", "NCBI_EMAIL"):
        assert values.get(optional_secret, "") == ""
    assert "MEDICAL_AI_PILOT_ACCESS_JSON" not in values, "invitations belong in the allowlist file"


def test_env_example_names_are_all_known_settings():
    from medical_ai import access, settings

    known = {
        value
        for module in (settings, access)
        for name, value in vars(module).items()
        if name.endswith("_ENV") and isinstance(value, str)
    }
    known |= {"NCBI_EMAIL", "NCBI_API_KEY"}
    # Read by docker compose for the Caddy edge, not by the application.
    known |= {"MEDICAL_AI_DOMAIN", "MEDICAL_AI_ACME_EMAIL"}
    unknown = set(_env_example_assignments()) - known
    assert not unknown, f"env example names not read by the application: {sorted(unknown)}"


def test_env_example_points_state_and_allowlist_at_the_container_volume():
    values = _env_example_assignments()
    assert values["MEDICAL_AI_PILOT_ACCESS_FILE"].startswith("/var/lib/medical-ai/")
    assert values["MEDICAL_AI_WORKERS"] == "1"
    assert values["MEDICAL_AI_PILOT_COOKIE_SECURE"] == "true"


# ------------------------------------------------------------------- hygiene


def _load_hygiene_module():
    spec = importlib.util.spec_from_file_location(
        "check_repo_hygiene", ROOT / "scripts" / "check_repo_hygiene.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("name", ["deploy/medical-ai.env", "deploy/prod.env", "secrets/x.env"])
def test_hygiene_rejects_tracked_env_files(name, monkeypatch, capsys):
    hygiene = _load_hygiene_module()
    monkeypatch.setattr(hygiene, "tracked_paths", lambda: [name])
    assert hygiene.main() == 1
    assert "Forbidden tracked artifact" in capsys.readouterr().err


def test_hygiene_accepts_the_env_example_name(monkeypatch, capsys):
    hygiene = _load_hygiene_module()
    monkeypatch.setattr(hygiene, "tracked_paths", lambda: ["deploy/medical-ai.env.example"])
    assert hygiene.main() == 0


def test_gitignore_blocks_deploy_env_files_but_not_the_example():
    lines = GITIGNORE.read_text(encoding="utf-8").splitlines()
    assert "deploy/*.env" in lines


# ------------------------------------------------------------------------ CI


def test_ci_has_a_container_smoke_job_that_is_independent_of_the_main_job():
    workflow = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    assert "source-and-tests" in jobs
    smoke = jobs["container-smoke"]
    assert "needs" not in smoke
    text = CI_WORKFLOW.read_text(encoding="utf-8")
    # Synthetic secrets are generated at run time and never written into the workflow.
    assert "openssl rand" in text
    assert "docker compose" in text


# ------------------------------------------------------------ TLS edge (C7)

CADDYFILE = ROOT / "deploy" / "Caddyfile"
SYSTEMD_UNIT = ROOT / "deploy" / "medical-ai.service"
DEPLOY_README = ROOT / "deploy" / "README.md"
COMPOSE_ONLY_NAMES = {"MEDICAL_AI_DOMAIN", "MEDICAL_AI_ACME_EMAIL"}


def _caddy_lines() -> list[str]:
    return [line.strip() for line in CADDYFILE.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")]


def test_caddyfile_overwrites_forwarded_for_and_sets_request_id():
    lines = _caddy_lines()
    assert "reverse_proxy app:8000 {" in lines
    assert "header_up X-Forwarded-For {http.request.remote.host}" in lines
    assert "header_up X-Request-ID {http.request.uuid}" in lines
    # Caddy is the outermost hop: it must not trust forwarded headers from clients.
    assert not any(line.startswith("trusted_proxies") for line in lines)


def test_caddyfile_deletes_cookie_and_authorization_headers():
    lines = [line.lower() for line in _caddy_lines()]
    assert "format filter {" in lines
    for header in ("cookie", "authorization", "x-request-id"):
        assert f"request>headers>{header} delete" in lines, header
    assert "request>headers>proxy-authorization delete" in lines
    # The session cookie being issued must not reach the log either, whatever Caddy's default.
    assert "resp_headers>set-cookie delete" in lines


def test_caddyfile_limits_body_and_sets_hsts_and_hides_server():
    lines = _caddy_lines()
    assert "max_size 64KB" in lines
    assert 'Strict-Transport-Security "max-age=31536000; includeSubDomains"' in lines
    assert "-Server" in lines
    assert "-Via" in lines, "Via: 1.1 Caddy would name the server that -Server hides"
    assert "{$MEDICAL_AI_DOMAIN} {" in lines
    assert "email {$MEDICAL_AI_ACME_EMAIL}" in lines


def test_compose_caddy_pinned_and_only_service_with_ports():
    document = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    services = document["services"]
    caddy = services["caddy"]
    assert re.fullmatch(r"caddy:2\.\d+\.\d+-alpine(@sha256:[0-9a-f]{64})?", caddy["image"]), caddy["image"]
    assert sorted(caddy["ports"]) == sorted(["80:80", "443:443", "443:443/udp"])
    assert [name for name, service in services.items() if "ports" in service] == ["caddy"]
    assert "./Caddyfile:/etc/caddy/Caddyfile:ro" in caddy["volumes"]
    assert "caddy_data:/data" in caddy["volumes"] and "caddy_config:/config" in caddy["volumes"]
    assert set(document["volumes"]) >= {"caddy_data", "caddy_config"}
    environment = caddy["environment"]
    assert environment["MEDICAL_AI_DOMAIN"].startswith("${MEDICAL_AI_DOMAIN:?")
    assert environment["MEDICAL_AI_ACME_EMAIL"].startswith("${MEDICAL_AI_ACME_EMAIL:?")
    assert caddy["depends_on"] == ["app"] or "app" in caddy["depends_on"]
    assert caddy["cap_drop"] == ["ALL"] and caddy["cap_add"] == ["NET_BIND_SERVICE"]
    assert "no-new-privileges:true" in caddy["security_opt"]
    assert "env_file" not in caddy, "the edge must not receive the application's secrets"


def test_systemd_unit_invariants():
    lines = [line.strip() for line in SYSTEMD_UNIT.read_text(encoding="utf-8").splitlines()]
    for expected in (
        "Type=oneshot",
        "RemainAfterExit=yes",
        "EnvironmentFile=/etc/medical-ai/medical-ai.env",
        "ExecStartPre=/usr/bin/install -d -o 10001 -g 10001 -m 0700 /var/lib/medical-ai",
        "After=docker.service network-online.target",
        "Requires=docker.service",
        "Wants=network-online.target",
    ):
        assert expected in lines, expected
    start = [line for line in lines if line.startswith("ExecStart=")]
    stop = [line for line in lines if line.startswith("ExecStop=")]
    assert len(start) == 1 and "docker compose" in start[0] and start[0].endswith("up -d --remove-orphans")
    assert len(stop) == 1 and "docker compose" in stop[0] and stop[0].endswith(" down")
    assert all("-f /opt/medical-ai/deploy/docker-compose.yml" in line for line in start + stop)


def test_deploy_readme_states_not_authorised():
    text = DEPLOY_README.read_text(encoding="utf-8")
    assert "not authorised" in text.lower()
    for topic in ("root:root", "0600", "medical-ai-admin", "journalctl", "MEDICAL_AI_TRUSTED_PROXY_COUNT=1"):
        assert topic in text, topic
    assert not re.search(r"(HMAC_KEY|SESSION_SECRET)=\S", text)


def test_env_example_documents_compose_only_edge_names():
    values = _env_example_assignments()
    assert COMPOSE_ONLY_NAMES <= set(values)
    assert all(values[name] == "" for name in COMPOSE_ONLY_NAMES)
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "MEDICAL_AI_TRUSTED_PROXY_COUNT=1" in text


# ------------------------------------------- compose interpolation inputs (C7)

ENV_FILE_FLAG = "--env-file /etc/medical-ai/medical-ai.env"


def _required_compose_settings() -> set[str]:
    return set(re.findall(r"\$\{([A-Z0-9_]+):\?", COMPOSE.read_text(encoding="utf-8")))


def test_compose_requires_exactly_the_documented_compose_only_settings():
    assert _required_compose_settings() == COMPOSE_ONLY_NAMES


def test_ci_container_smoke_supplies_every_required_compose_setting():
    # Compose interpolates every service for every command, so a smoke job that omits a
    # required edge setting cannot even run `config` or `up app`.
    smoke = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))["jobs"]["container-smoke"]
    script = "\n".join(step.get("run", "") for step in smoke["steps"])
    compose_lines = [line for line in script.splitlines() if line.strip().startswith("COMPOSE=")]
    assert compose_lines and all(ENV_FILE_FLAG in line for line in compose_lines), compose_lines
    for name in sorted(_required_compose_settings()):
        assert f'echo "{name}=' in script, name


def test_operator_guide_compose_commands_read_the_environment_file():
    # An invocation is `docker compose` followed by a flag; prose mentions are not commands.
    commands = [line for line in DEPLOY_README.read_text(encoding="utf-8").splitlines()
                if re.search(r"docker compose -", line)]
    assert len(commands) >= 4, commands  # config, build, exec (invite) and logs
    for line in commands:
        assert ENV_FILE_FLAG in line, line


PURGE_SERVICE = ROOT / "deploy" / "medical-ai-purge.service"
PURGE_TIMER = ROOT / "deploy" / "medical-ai-purge.timer"


def test_purge_units_run_daily_against_the_container_trace_path():
    envs = " ".join(line for line in _dockerfile_instructions() if line.upper().startswith("ENV "))
    match = re.search(r"MEDICAL_AI_TRACE_DB=(\S+)", envs)
    assert match, "Dockerfile no longer names the trace database"
    trace_db = match.group(1)

    service = [line.strip() for line in PURGE_SERVICE.read_text(encoding="utf-8").splitlines()]
    assert "Type=oneshot" in service
    start = [line for line in service if line.startswith("ExecStart=")]
    assert len(start) == 1
    command = start[0]
    assert "docker compose" in command and ENV_FILE_FLAG in command
    assert "-f /opt/medical-ai/deploy/docker-compose.yml" in command
    assert " exec -T app medical-ai-admin purge-traces" in command
    # No path in the unit. The container resolves it from its own environment, so an
    # overridden MEDICAL_AI_TRACE_DB in the env file is the file that gets purged.
    assert "--trace-db" not in command, trace_db
    assert command.endswith("purge-traces --older-than-days 90")
    assert "env_file: /etc/medical-ai/medical-ai.env" in COMPOSE.read_text(encoding="utf-8")

    timer = [line.strip() for line in PURGE_TIMER.read_text(encoding="utf-8").splitlines()]
    assert "OnCalendar=daily" in timer
    assert "Persistent=true" in timer
    assert "WantedBy=timers.target" in timer


def _devcontainer() -> dict[str, object]:
    loaded: object = json.loads(DEVCONTAINER.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded  # type: ignore[return-value]


def test_codespace_installs_the_app_and_starts_the_one_person_trial() -> None:
    config = _devcontainer()
    install = str(config["postCreateCommand"])
    assert "pip install" in install and install.rstrip().endswith("-e .")
    # The trial makes its own invitation and secrets at start; nothing is stored.
    assert str(config["postAttachCommand"]).split()[0] == "medical-ai-try"


def test_codespace_keeps_the_app_on_loopback_and_its_port_private() -> None:
    config = _devcontainer()
    text = DEVCONTAINER.read_text(encoding="utf-8")
    assert config["forwardPorts"] == [8000]
    ports = config["portsAttributes"]
    assert isinstance(ports, dict)
    port = ports["8000"]
    assert isinstance(port, dict)
    assert port["onAutoForward"] == "openBrowser"
    assert "visibility" not in port
    assert "medical-ai-serve" not in text
    assert "--host" not in text and "0.0.0.0" not in text


def test_codespace_carries_no_secrets_or_pilot_settings() -> None:
    config = _devcontainer()
    text = DEVCONTAINER.read_text(encoding="utf-8")
    assert "containerEnv" not in config and "remoteEnv" not in config
    assert "MEDICAL_AI_" not in text


def test_readme_opens_the_app_in_a_codespace_with_its_limits_stated() -> None:
    readme = README.read_text(encoding="utf-8")
    assert f"(https://github.com/codespaces/badge.svg)]({CODESPACES_LINK})" in readme
    section = readme.split("## Open the app in your browser", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split()).lower()  # README lines wrap mid-sentence
    assert "medical-ai-try" in flat
    assert "do not enter personal or patient details" in flat
    assert "leave the port private" in flat
    # Reopening a running codespace makes no new code; say how to get one.
    assert "already in use" in flat and "pkill -f medical-ai-try" in flat
