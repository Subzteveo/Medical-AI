"""Console entry point: ``medical-ai-try``.

Starts the app on this computer for one person, in one command. It makes a private
state folder, a one-person invitation valid for seven days, a fresh session secret and
trace key, then starts the normal server bound to loopback only. The invitation code
is printed once, on its own line and never inside a URL; the generated secrets are
never printed. Anyone else must use ``medical-ai-serve`` behind TLS instead.
"""

from __future__ import annotations

import argparse
import os
import secrets
import socket
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .access import PilotParticipant, token_digest
from .admin_cli import write_allowlist

PROG = "medical-ai-try"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
INVITE_DAYS = 7
REFUSAL = "medical-ai-try serves this computer only; use medical-ai-serve behind TLS for anyone else"
BUSY = (
    "port {port} is already in use, so no invitation was made. If Medical AI is already running, "
    "use the code it showed when it started, or stop it and run medical-ai-try again; --port picks another port"
)


@dataclass(frozen=True)
class LocalTrial:
    invite_code: str
    url: str
    environ: dict[str, str]


def _url(host: str, port: int) -> str:
    shown = "127.0.0.1" if host == "localhost" else host
    if ":" in shown:
        shown = f"[{shown}]"
    return f"http://{shown}:{port}/"


def _port_in_use(host: str, port: int) -> bool:
    """True when something already listens on ``host:port``, so a new trial could not start."""

    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as probe:
        # Bind the way the server does, so a port closed moments ago is not reported busy.
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return True
    return False


def prepare_local_trial(state_dir: Path, host: str, port: int) -> LocalTrial:
    """Create the private state for one local trial; nothing is served yet."""

    if host not in LOOPBACK_HOSTS:
        print(f"{PROG}: {REFUSAL}", file=sys.stderr)
        raise SystemExit(2)
    if not 1 <= port <= 65535:
        print(f"{PROG}: --port must be between 1 and 65535", file=sys.stderr)
        raise SystemExit(2)

    if state_dir.exists():
        if not state_dir.is_dir() or state_dir.is_symlink() or state_dir.stat().st_mode & 0o077:
            print(f"{PROG}: --state-dir must be a private folder (only you can open it), or a new path", file=sys.stderr)
            raise SystemExit(2)
    else:
        state_dir.mkdir(mode=0o700, parents=True)
    allowlist = state_dir / "pilot-access.json"
    invite_code = secrets.token_urlsafe(32)
    participant = PilotParticipant(
        participant_id="local-trial",
        credential_id="local-trial-" + secrets.token_hex(4),
        token_sha256=token_digest(invite_code),
        expires_at=datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS),
        revoked=False,
    )
    write_allowlist(str(allowlist), [participant])
    environ = {
        "MEDICAL_AI_HOST": host,
        "MEDICAL_AI_PORT": str(port),
        "MEDICAL_AI_PILOT_ACCESS_FILE": str(allowlist),
        "MEDICAL_AI_PILOT_SESSION_SECRET": secrets.token_urlsafe(48),
        "MEDICAL_AI_TRACE_HMAC_KEY": secrets.token_urlsafe(48),
        # Plain http on loopback: a Secure cookie would never be sent back.
        "MEDICAL_AI_PILOT_COOKIE_SECURE": "false",
        "MEDICAL_AI_PILOT_SESSION_DB": str(state_dir / "pilot_sessions.sqlite3"),
        "MEDICAL_AI_TRACE_DB": str(state_dir / "medical_ai_traces.sqlite3"),
    }
    return LocalTrial(invite_code=invite_code, url=_url(host, port), environ=environ)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROG, description="Try the Medical AI app on this computer.")
    parser.add_argument("--port", type=int, default=8000, help="port on this computer (default 8000)")
    parser.add_argument("--host", default="127.0.0.1", help="loopback address only: 127.0.0.1, ::1 or localhost")
    parser.add_argument("--state-dir", type=Path, default=None, help="private folder for this trial (default: a new temporary folder)")
    parser.add_argument("--check", action="store_true", help="prepare and check everything, then exit without serving")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    host: str = args.host
    port: int = args.port
    state_arg: Path | None = args.state_dir
    # Check before any state or invitation exists: a code printed for a server that
    # cannot bind would be rejected by whatever already holds the port.
    if host in LOOPBACK_HOSTS and 1 <= port <= 65535 and _port_in_use(host, port):
        print(f"{PROG}: {BUSY.format(port=port)}", file=sys.stderr)
        raise SystemExit(2)
    state_dir = state_arg if state_arg is not None else Path(tempfile.mkdtemp(prefix="medical-ai-try-"))
    trial = prepare_local_trial(state_dir, host, port)

    # The server, engine and access gate read these when imported or started, so they
    # must be in place before the server module is imported.
    os.environ.pop("MEDICAL_AI_PILOT_ACCESS_JSON", None)
    os.environ.update(trial.environ)
    from . import server

    report = server.check_config()
    if not report.ready:
        print(f"{PROG}: start-up checks failed: {', '.join(report.failed_checks()) or report.error}", file=sys.stderr)
        return 1

    print("Medical AI is ready on this computer only. Open:")
    print(trial.url)
    print(f"Invitation code (shown once): {trial.invite_code}")
    print(f"The code works for {INVITE_DAYS} days. Paste it into the sign-in page; do not share it in a link.")
    print("For research and learning only. Do not enter personal or patient details. Press Ctrl+C to stop.")
    sys.stdout.flush()
    if args.check:
        return 0
    return server.main([])


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
