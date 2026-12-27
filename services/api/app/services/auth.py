"""Optional server-side Bearer token for internal-audience deployments.

This is a local-development control, not federated identity (SEC-07). When
``INTERNAL_ACCESS_TOKEN`` is unset, the process relies on the Compose ``127.0.0.1``
bind. When it is set, protected routes require a matching ``Authorization`` header.
The comparison is constant-time. Failures return a generic 401 and never mention
geometry or whether a resource exists.
"""

from __future__ import annotations

import hashlib
import hmac

from fastapi import Request

from app.config import Settings, get_settings
from app.domain import PublicationAudience
from app.errors import UnauthorizedError

AUTH_CHALLENGE = {"WWW-Authenticate": "Bearer"}
GENERIC_UNAUTHORIZED = "Authentication is required to access this resource."


def configured_internal_token(settings: Settings) -> str | None:
    token = (settings.internal_access_token or "").strip()
    return token or None


def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def tokens_match(provided: str, expected: str) -> bool:
    """Equal-length digest compare so token length is not leaked by compare_digest."""
    return hmac.compare_digest(_digest(provided), _digest(expected))


def bearer_token(authorization: str | None) -> str:
    if not authorization:
        return ""
    scheme, _, remainder = authorization.partition(" ")
    if scheme.lower() != "bearer":
        return ""
    return remainder.strip()


def verify_internal_access(
    request: Request, settings: Settings | None = None
) -> PublicationAudience:
    resolved = settings or getattr(request.app.state, "settings", None) or get_settings()
    audience = resolved.spatial_audience
    expected = configured_internal_token(resolved)
    if audience is not PublicationAudience.INTERNAL or expected is None:
        return audience
    provided = bearer_token(request.headers.get("authorization"))
    if not provided or not tokens_match(provided, expected):
        raise UnauthorizedError(GENERIC_UNAUTHORIZED, headers=AUTH_CHALLENGE)
    return audience
