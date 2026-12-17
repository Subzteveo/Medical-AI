"""Browser hardening headers (chunk C5).

The workbench and access pages keep their script and style inline, so the content
security policy allows exactly those blocks by SHA-256 hash, computed from the
documents themselves when the API module loads. Editing a page therefore changes its
hash and the policy together; nothing has to be kept in step by hand, and no inline
code outside those blocks can run. The Swagger page at ``/docs`` loads third-party
assets and gets its own, separate policy.
"""

from __future__ import annotations

import base64
import hashlib
import re
from typing import Literal

HSTS_VALUE = "max-age=31536000; includeSubDomains"
SWAGGER_ASSET_ORIGIN = "https://cdn.jsdelivr.net"
SWAGGER_FAVICON_ORIGIN = "https://fastapi.tiangolo.com"


def inline_block_hashes(document: str, tag: Literal["script", "style"]) -> tuple[str, ...]:
    """CSP source expressions for each inline ``<tag>`` block, in document order."""

    blocks = re.findall(rf"<{tag}>(.*?)</{tag}>", document, flags=re.DOTALL)
    return tuple(
        "'sha256-" + base64.b64encode(hashlib.sha256(block.encode("utf-8")).digest()).decode("ascii") + "'"
        for block in blocks
    )


def _unique(values: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def app_content_security_policy(*documents: str) -> str:
    """The policy for every application response: only the given inline blocks run."""

    scripts = _unique(tuple(h for document in documents for h in inline_block_hashes(document, "script")))
    styles = _unique(tuple(h for document in documents for h in inline_block_hashes(document, "style")))
    if not scripts or not styles:
        raise ValueError("Each served page must keep its script and style in inline blocks")
    return "; ".join(
        (
            "default-src 'none'",
            "script-src " + " ".join(scripts),
            "style-src " + " ".join(styles),
            "connect-src 'self'",
            "img-src 'self'",
            "base-uri 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        )
    )


def docs_content_security_policy(swagger_document: str) -> str:
    """Relaxed policy for the authenticated Swagger page, which loads CDN assets.

    Swagger UI sets inline styles at run time, so styles need ``'unsafe-inline'``;
    its bootstrap script is still pinned by hash.
    """

    scripts = inline_block_hashes(swagger_document, "script")
    return "; ".join(
        (
            "default-src 'none'",
            "script-src " + " ".join((SWAGGER_ASSET_ORIGIN, *scripts)),
            f"style-src {SWAGGER_ASSET_ORIGIN} 'unsafe-inline'",
            f"img-src 'self' data: {SWAGGER_ASSET_ORIGIN} {SWAGGER_FAVICON_ORIGIN}",
            "connect-src 'self'",
            "base-uri 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        )
    )


def baseline_headers(*, hsts: bool) -> dict[str, str]:
    """Headers sent on every response; HSTS only behind a TLS-terminating proxy."""

    headers = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    }
    if hsts:
        headers["Strict-Transport-Security"] = HSTS_VALUE
    return headers
