"""medical-ai-try: one command that starts the app on this computer for one person.

It must never serve beyond loopback, must show the invitation code once and never in a
URL, and must keep every secret it generates out of its output."""
import os
import socket
import stat
from datetime import datetime, timezone
from pathlib import Path

import pytest

from medical_ai import local_trial
from medical_ai.access import authenticate_invite_token, load_access_config

SECRET_NAMES = ("MEDICAL_AI_PILOT_SESSION_SECRET", "MEDICAL_AI_TRACE_HMAC_KEY")


@pytest.fixture(autouse=True)
def restore_environ():
    """main() applies the trial environment to os.environ, as the real launcher must."""
    saved = dict(os.environ)
    yield
    os.environ.clear()
    os.environ.update(saved)


def _apply(monkeypatch, environ: dict[str, str]) -> None:
    for name, value in environ.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("MEDICAL_AI_PILOT_ACCESS_JSON", raising=False)


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.5", "::", "example.org"])
def test_refuses_non_loopback_host(tmp_path, capsys, host):
    with pytest.raises(SystemExit) as raised:
        local_trial.prepare_local_trial(tmp_path / "state", host, 8000)
    assert raised.value.code == 2
    assert "medical-ai-try serves this computer only; use medical-ai-serve behind TLS for anyone else" in capsys.readouterr().err
    assert not (tmp_path / "state").exists()


def test_invite_printed_once_and_never_in_url(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("MEDICAL_AI_PILOT_ACCESS_JSON", raising=False)
    assert local_trial.main(["--check", "--state-dir", str(tmp_path / "state"), "--port", "8765"]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert "http://127.0.0.1:8765/" in lines
    code_lines = [line for line in lines if line.startswith("Invitation code (shown once): ")]
    assert len(code_lines) == 1
    code = code_lines[0].removeprefix("Invitation code (shown once): ")
    assert len(code) >= 20
    assert out.count(code) == 1
    assert all(code not in line for line in lines if "http" in line)


def test_allowlist_file_mode_0600_and_authenticates(tmp_path, monkeypatch):
    trial = local_trial.prepare_local_trial(tmp_path / "state", "127.0.0.1", 8000)
    allowlist = Path(trial.environ["MEDICAL_AI_PILOT_ACCESS_FILE"])
    assert stat.S_IMODE(allowlist.stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "state").stat().st_mode) == 0o700
    assert trial.invite_code not in allowlist.read_text(encoding="utf-8")
    _apply(monkeypatch, trial.environ)
    config = load_access_config()
    participant = authenticate_invite_token(trial.invite_code, config)
    assert participant is not None
    assert authenticate_invite_token(trial.invite_code[:-1] + ("A" if trial.invite_code[-1] != "A" else "B"), config) is None
    remaining = participant.expires_at - datetime.now(timezone.utc)
    assert 6 < remaining.total_seconds() / 86400 <= 7
    assert trial.environ["MEDICAL_AI_PILOT_COOKIE_SECURE"] == "false"
    assert trial.url == "http://127.0.0.1:8000/"


def test_check_config_ready(tmp_path, monkeypatch):
    from medical_ai import server

    trial = local_trial.prepare_local_trial(tmp_path / "state", "localhost", 8123)
    _apply(monkeypatch, trial.environ)
    report = server.check_config()
    assert report.ready, report.to_json()
    assert report.details["port"] == 8123
    assert report.details["participants"] == 1
    for name in ("MEDICAL_AI_PILOT_SESSION_DB", "MEDICAL_AI_TRACE_DB"):
        assert Path(trial.environ[name]).parent == tmp_path / "state"


def test_secrets_not_printed(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("MEDICAL_AI_PILOT_ACCESS_JSON", raising=False)
    seen: dict[str, str] = {}
    real_prepare = local_trial.prepare_local_trial

    def recording_prepare(state_dir, host, port):
        trial = real_prepare(state_dir, host, port)
        seen.update(trial.environ)
        return trial

    monkeypatch.setattr(local_trial, "prepare_local_trial", recording_prepare)
    assert local_trial.main(["--check", "--state-dir", str(tmp_path / "state")]) == 0
    captured = capsys.readouterr()
    for name in SECRET_NAMES:
        assert len(seen[name]) >= 32
        assert seen[name] not in captured.out and seen[name] not in captured.err, name


def test_refuses_shared_existing_state_dir_without_changing_it(tmp_path, capsys):
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o755)
    shared.chmod(0o755)
    with pytest.raises(SystemExit) as raised:
        local_trial.prepare_local_trial(shared, "127.0.0.1", 8000)
    assert raised.value.code == 2
    assert "private folder" in capsys.readouterr().err
    assert stat.S_IMODE(shared.stat().st_mode) == 0o755
    assert list(shared.iterdir()) == []


def test_busy_port_is_refused_before_any_invitation_or_state_is_made(tmp_path, capsys, monkeypatch):
    # A second start (for example a codespace reopened while the app still runs) must
    # not print a code that the running instance would reject.
    monkeypatch.delenv("MEDICAL_AI_PILOT_ACCESS_JSON", raising=False)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as running:
        running.bind(("127.0.0.1", 0))
        running.listen()
        port = running.getsockname()[1]
        with pytest.raises(SystemExit) as raised:
            local_trial.main(["--check", "--state-dir", str(tmp_path / "state"), "--port", str(port)])
    assert raised.value.code == 2
    captured = capsys.readouterr()
    assert "Invitation code" not in captured.out
    assert f"port {port} is already in use, so no invitation was made" in captured.err
    assert not (tmp_path / "state").exists()


def test_a_free_port_is_not_reported_busy(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("MEDICAL_AI_PILOT_ACCESS_JSON", raising=False)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    assert local_trial.main(["--check", "--state-dir", str(tmp_path / "state"), "--port", str(port)]) == 0
    assert "Invitation code (shown once): " in capsys.readouterr().out
