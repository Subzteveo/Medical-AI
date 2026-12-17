from __future__ import annotations

import logging
import os
import re
import threading
import time
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .access import (
    SESSION_COOKIE_NAME,
    AccessConfigurationError,
    PilotParticipant,
    authenticate_invite_token,
    create_session_token,
    revoke_session_token,
    load_access_config,
    optional_pilot_participant,
    require_pilot_participant,
)
from .connectors.base import EvidenceConnector
from .connectors.pubmed import PubMedConnector
from .connectors.clinical_trials import ClinicalTrialsConnector
from .engine import EvidenceEngine
from .influence import InfluenceController
from .answer_states import answer_state_catalogue
from .api_models import AnswerStateCatalogue, SourceDirectory, TraceRecordView
from .authority_resolver import AuthorityResolver, mapped_source_classes
from .trace_store import SQLiteTraceStore, trace_owner_digest
from .session_store import SessionStoreUnavailable
from .source_directory import build_source_directory
from .schemas import EvidenceAnswer
from .ratelimit import RateLimitPolicy, TokenBucketLimiter, client_ip_key, participant_key
from .readiness import readiness_checks
from .security_headers import (
    app_content_security_policy,
    baseline_headers,
    docs_content_security_policy,
)
from .settings import RateLimitSettings, SettingsError, load_settings, trace_db_path

VERSION = "0.1.0-alpha2.1-remediation"
STATIC_DIR = Path(__file__).parent / "static"
# Resolved once at import and never raises; tests and operators may override it.
TRACE_DB = str(trace_db_path(os.environ))

app = FastAPI(
    title="Medical AI Evidence Workbench",
    version=VERSION,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{8,64}")
_request_log = logging.getLogger("medical_ai.request")


def _trusted_proxy_count() -> int:
    try:
        return load_settings().server.trusted_proxy_count
    except SettingsError:
        return 0


def _request_id_for(request: Request) -> str:
    # A caller-chosen id is honoured only behind a configured trusted proxy and
    # only when it is a short, header-safe token; otherwise a fresh uuid4 is used.
    inbound = request.headers.get(REQUEST_ID_HEADER, "")
    if _trusted_proxy_count() > 0 and _REQUEST_ID_PATTERN.fullmatch(inbound):
        return inbound
    return str(uuid.uuid4())


def _route_template(request: Request) -> str:
    # Log the matched route template, never the client-supplied path or query.
    # Route metadata is not trusted: a failing attribute must never break the
    # request, so any error is treated as an unmatched route.
    try:
        route_path = getattr(request.scope.get("route"), "path", None)
    except Exception:
        return "unmatched"
    return route_path if isinstance(route_path, str) else "unmatched"


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = _request_id_for(request)
    started = time.perf_counter()

    def record(status_code: int, *, failed: bool = False) -> None:
        _request_log.info(
            "request.completed",
            exc_info=failed,
            extra={
                "event": "request.completed",
                "request_id": request_id,
                "method": request.method,
                "path": _route_template(request),
                "status": status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )

    try:
        response = await call_next(request)
    except Exception:
        record(500, failed=True)
        raise
    response.headers[REQUEST_ID_HEADER] = request_id
    record(response.status_code)
    return response


@app.exception_handler(RequestValidationError)
async def sensitive_validation_error(request: Request, exc: RequestValidationError):
    # Default validation responses echo rejected input; this can include credentials
    # or patient-identifying text submitted despite the evidence-query prohibition.
    sensitive_paths = {
        "/access/session": "Invalid pilot credential request",
        "/v1/evidence/query": "Invalid evidence query request",
    }
    # ASGI's routing path is not reconstructed from the client-supplied Host.
    # Either independent routing signal may identify a sensitive endpoint;
    # neither an absent route nor malformed metadata permits input reflection.
    scope_path = request.scope.get("path")
    matched_route = request.scope.get("route")
    try:
        matched_path = getattr(matched_route, "path", None)
    except Exception:
        # A bad route object must not turn a validation error into a 500 or
        # allow a fallback that serialises rejected request values.
        matched_path = None

    detail = "Invalid request"
    for path in (scope_path, matched_path):
        if isinstance(path, str) and path in sensitive_paths:
            detail = sensitive_paths[path]
            break

    # Fail closed for unknown paths: never delegate to FastAPI's default
    # RequestValidationError formatter, which includes rejected input.
    return JSONResponse(
        status_code=422,
        content={"detail": detail},
        headers={"Cache-Control": "no-store"},
    )


ACCESS_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Medical AI | Invitation access</title>
<style>
:root{font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;color:#1b302a;background:#f5f7f1}
*{box-sizing:border-box}body{margin:0;padding:24px;min-height:100vh;display:grid;place-items:center}
main{width:min(100%,470px);padding:clamp(24px,5vw,40px);background:#fffefa;border:1px solid #cbd9cf;border-radius:18px;box-shadow:0 15px 45px rgba(11,60,48,.06)}
h1{font-size:clamp(28px,5vw,38px);line-height:1.2;color:#0b3c30;margin:0 0 12px}p{margin:0 0 16px}
form{display:grid;gap:10px;margin-top:22px}label{font-weight:750}
input{width:100%;font:inherit;padding:12px 14px;border:1px solid #9fbaac;border-radius:10px}
button{font:inherit;font-weight:750;background:#0b3c30;color:white;border:0;border-radius:10px;min-height:48px;padding:12px 20px;cursor:pointer}
:focus-visible{outline:3px solid #c2882d;outline-offset:3px}#access-status{min-height:1.6em;margin-top:16px}
</style>
</head>
<body>
<main>
  <h1>Welcome to Medical AI</h1>
  <p>This research tool is still in development and available only to invited reviewers. Enter the invitation code you received.</p>
  <p>Do not enter personal patient details. This tool is for research and learning, not patient care.</p>
  <form id="access-form">
    <label for="pilot-token">Invitation code</label>
    <input id="pilot-token" name="pilot-token" type="password" required minlength="20" autocomplete="off">
    <button type="submit">Continue</button>
  </form>
  <p id="access-status" role="status" aria-live="polite"></p>
</main>
<script>
const form = document.getElementById('access-form');
const statusEl = document.getElementById('access-status');
form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const token = document.getElementById('pilot-token').value;
  statusEl.textContent = 'Checking invitation…';
  try {
    const response = await fetch('/access/session', {
      method: 'POST',
      headers: {'content-type': 'application/json'},
      body: JSON.stringify({token})
    });
    if (!response.ok) {
      statusEl.textContent = response.status === 401 ? 'Invitation not accepted.'
        : response.status === 429 ? 'Too many attempts. Wait a minute, then try again.'
        : 'Access is unavailable right now.';
      return;
    }
    document.getElementById('pilot-token').value = '';
    window.location.replace('/');
  } catch (error) {
    statusEl.textContent = 'Unable to check invitation.';
  }
});
</script>
</body>
</html>
"""


def _swagger_page() -> HTMLResponse:
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title=f"{app.title} - API docs",
    )


# Computed from the served documents at import, so a page edit can never leave the
# policy pointing at a stale hash.
APP_CONTENT_SECURITY_POLICY = app_content_security_policy(
    (STATIC_DIR / "index.html").read_text(encoding="utf-8"), ACCESS_PAGE
)
DOCS_CONTENT_SECURITY_POLICY = docs_content_security_policy(bytes(_swagger_page().body).decode("utf-8"))


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(baseline_headers(hsts=_trusted_proxy_count() > 0))
    response.headers["Content-Security-Policy"] = (
        DOCS_CONTENT_SECURITY_POLICY if request.scope.get("path") == "/docs" else APP_CONTENT_SECURITY_POLICY
    )
    return response


class AccessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=512)


class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=3, max_length=4000)
    user_mode: str = Field(default="clinician", pattern="^(student|clinician|researcher)$")
    jurisdiction: Literal["AU", "US", "INTERNATIONAL"] = "AU"
    limit: int = Field(default=5, ge=1, le=20)


_rate_limiters: dict[tuple[str, int, float], TokenBucketLimiter] = {}
_rate_limiters_lock = threading.Lock()
# Short sign-in bursts are allowed; queries refill at the configured per-minute rate
# with a burst of at most ten.
_QUERY_BURST = 10


def _rate_limit_settings() -> RateLimitSettings:
    try:
        return load_settings().rate_limits
    except SettingsError:
        # A malformed setting must not switch limiting off: use the safe defaults.
        return RateLimitSettings()


def _limiter(name: str, capacity: int, per_minute: int) -> TokenBucketLimiter:
    key = (name, capacity, per_minute / 60.0)
    with _rate_limiters_lock:
        limiter = _rate_limiters.get(key)
        if limiter is None:
            limiter = TokenBucketLimiter(RateLimitPolicy(capacity=capacity, refill_per_second=per_minute / 60.0))
            _rate_limiters[key] = limiter
        return limiter


def reset_rate_limiters() -> None:
    """Forget all rate-limit state (tests, and operators after a configuration change)."""
    with _rate_limiters_lock:
        _rate_limiters.clear()


def _enforce(limiter: TokenBucketLimiter, key: str) -> None:
    decision = limiter.acquire(key)
    if not decision.allowed:
        # Constant body: never echo the caller's address, credential or question.
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests",
            headers={"Retry-After": str(decision.retry_after_seconds), "Cache-Control": "no-store"},
        )


def limit_access_attempts(request: Request) -> None:
    limits = _rate_limit_settings()
    if limits.enabled:
        limiter = _limiter("access", limits.access_per_minute, limits.access_per_minute)
        _enforce(limiter, client_ip_key(request, _trusted_proxy_count()))


def rate_limited_participant(
    request: Request,
    participant: PilotParticipant = Depends(require_pilot_participant),
) -> PilotParticipant:
    # Runs only after authentication succeeds, so an anonymous caller always gets
    # 401 and can never drain an invited participant's allowance.
    limits = _rate_limit_settings()
    if limits.enabled:
        capacity = min(_QUERY_BURST, limits.query_per_minute)
        limiter = _limiter("query", capacity, limits.query_per_minute)
        _enforce(limiter, participant_key(request))
    return participant


@lru_cache(maxsize=1)
def _shared_influence_controller() -> InfluenceController:
    """Preserve revocation decisions across requests within one API process."""
    return InfluenceController()


def build_connectors() -> dict[str, EvidenceConnector]:
    """The evidence connectors this process is configured with, keyed by source class."""
    connector_settings = load_settings().connectors
    return {
        "biomedical_literature": PubMedConnector(
            email=connector_settings.ncbi_email,
            api_key=connector_settings.ncbi_api_key,
            timeout=connector_settings.http_timeout_seconds,
        ),
        "clinical_trial_registry": ClinicalTrialsConnector(
            timeout=connector_settings.http_timeout_seconds,
        ),
    }


def build_engine() -> EvidenceEngine:
    return EvidenceEngine(
        build_connectors(),
        trace_store=SQLiteTraceStore(TRACE_DB),
        influence_controller=_shared_influence_controller(),
        authority_resolver=AuthorityResolver(),
    )


@app.get("/", include_in_schema=False)
def index(request: Request):
    participant = optional_pilot_participant(request)
    if participant is None:
        return HTMLResponse(ACCESS_PAGE, headers={"Cache-Control": "no-store"})
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.post("/access/session", include_in_schema=False)
def create_access_session(req: AccessRequest, response: Response, request: Request):
    limit_access_attempts(request)
    try:
        config = load_access_config()
    except AccessConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pilot access is not configured",
        ) from exc
    participant = authenticate_invite_token(req.token, config)
    if participant is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive pilot credential",
        )
    try:
        session_token, max_age = create_session_token(participant, config)
    except SessionStoreUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pilot session state unavailable",
        ) from exc
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        max_age=max_age,
        httponly=True,
        secure=config.cookie_secure,
        samesite="strict",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return {
        "status": "ok",
        "participant_id": participant.participant_id,
        "expires_at": participant.expires_at.isoformat(),
    }


@app.post("/access/logout", include_in_schema=False)
def logout(request: Request, response: Response):
    # Single-session logout. A browser deletion alone cannot revoke a copy.
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if session_token:
        try:
            config = load_access_config()
            revoke_session_token(session_token, config)
        except (AccessConfigurationError, SessionStoreUnavailable) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Pilot session state unavailable",
            ) from exc
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.headers["Cache-Control"] = "no-store"
    return {"status": "signed_out"}


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "version": VERSION}


@app.get("/health/ready", include_in_schema=False)
def ready():
    # Public and content-free: booleans per dependency, no paths or participants.
    checks = readiness_checks()
    is_ready = all(checks.values())
    return JSONResponse(
        status_code=status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "ready" if is_ready else "not_ready", "checks": checks},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/openapi.json", include_in_schema=False)
def protected_openapi(_participant=Depends(require_pilot_participant)):
    return JSONResponse(app.openapi())


@app.get("/docs", include_in_schema=False)
def protected_docs(_participant=Depends(require_pilot_participant)):
    return _swagger_page()


@app.get("/v1/sources", response_model=SourceDirectory)
def sources(response: Response, _participant=Depends(require_pilot_participant)) -> SourceDirectory:
    response.headers["Cache-Control"] = "no-store"
    return build_source_directory(build_connectors(), mapped_source_classes())


@app.get("/v1/answer-states", response_model=AnswerStateCatalogue)
def answer_states(response: Response, _participant=Depends(require_pilot_participant)) -> AnswerStateCatalogue:
    response.headers["Cache-Control"] = "no-store"
    return answer_state_catalogue()


# Trace ids are server-made lowercase uuid4 strings; anything else is treated exactly
# like an unknown id, so the response never says whether an id exists in another form.
_TRACE_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")


@app.get("/v1/evidence/trace/{trace_id}", response_model=TraceRecordView)
def evidence_trace(
    trace_id: str,
    response: Response,
    participant: PilotParticipant = Depends(require_pilot_participant),
) -> TraceRecordView:
    # Owner decision D2: a record is readable only by the participant whose search made it. Another
    # participant's record, a record with no owner (made by an earlier build) and an unknown id all
    # answer the same 404.
    stored = (
        SQLiteTraceStore(TRACE_DB).get_for_owner(
            trace_id, owner_digest=trace_owner_digest(participant.participant_id)
        )
        if _TRACE_ID.fullmatch(trace_id)
        else None
    )
    if stored is None:
        raise HTTPException(status_code=404, detail="Trace not found", headers={"Cache-Control": "no-store"})
    response.headers["Cache-Control"] = "no-store"
    return TraceRecordView.model_validate(stored)


@app.post("/v1/evidence/query", response_model=EvidenceAnswer)
async def query(
    req: QueryRequest,
    response: Response,
    participant: PilotParticipant = Depends(rate_limited_participant),
):
    response.headers["Cache-Control"] = "no-store"
    engine = build_engine()
    answer = await engine.answer(req.question, user_mode=req.user_mode, jurisdiction=req.jurisdiction, limit=req.limit)
    # The trace was saved by the engine without an owner; tie it to this participant (never replaces one).
    store = SQLiteTraceStore(TRACE_DB)
    owner = trace_owner_digest(participant.participant_id)
    store.assign_owner(answer.trace.trace_id, owner)
    checked = engine.revalidate_output(answer)
    if checked.trace.trace_id != answer.trace.trace_id:
        # The fail-closed path saves a second trace under a new id, and that is the id the page shows.
        store.assign_owner(checked.trace.trace_id, owner)
    return checked
