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
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import AuditEvent
from app.domain import PublicationAudience, UserRole
from app.errors import ForbiddenError, UnauthorizedError

AUTH_CHALLENGE = {"WWW-Authenticate": "Bearer"}
GENERIC_UNAUTHORIZED = "Authentication is required to access this resource."

SCENARIO_WRITE_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.POLICY_ANALYST, UserRole.DATA_STEWARD, UserRole.SYSTEM_ADMIN}
)
AUDIT_READ_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.POLICY_ANALYST, UserRole.DATA_STEWARD, UserRole.SYSTEM_ADMIN}
)


@dataclass(frozen=True)
class Actor:
    actor_id: str
    role: UserRole
    authenticated: bool


def configured_internal_token(settings: Settings) -> str | None:
    token = (settings.internal_access_token or "").strip()
    return token or None


def configured_scenario_token(settings: Settings) -> str | None:
    token = (settings.scenario_auth_token or settings.internal_access_token or "").strip()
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


def resolve_actor(request: Request, settings: Settings | None = None) -> Actor:
    """Resolve authenticated persona & role for RBAC-protected routes (SEC-07/08).

    In staging/production or when `SCENARIO_AUTH_REQUIRED=true`, a valid Bearer token is
    mandatory. On localhost development/test without a token configured, an explicit
    localhost analyst identity is used unless the caller supplies `X-Actor-Role`.
    """
    resolved = settings or getattr(request.app.state, "settings", None) or get_settings()
    expected = configured_scenario_token(resolved)
    require_token = resolved.scenario_auth_required or not resolved.is_local

    provided = bearer_token(request.headers.get("authorization"))
    authenticated = False
    if expected is not None:
        if provided and tokens_match(provided, expected):
            authenticated = True
        elif require_token or provided:
            raise UnauthorizedError(GENERIC_UNAUTHORIZED, headers=AUTH_CHALLENGE)
    elif require_token:
        raise UnauthorizedError(GENERIC_UNAUTHORIZED, headers=AUTH_CHALLENGE)

    raw_role = (request.headers.get("x-actor-role") or "").strip().lower()
    if raw_role:
        try:
            role = UserRole(raw_role)
        except ValueError as exc:
            raise ForbiddenError(f"Unknown actor role '{raw_role}'.") from exc
    else:
        role = (
            UserRole.POLICY_ANALYST
            if (authenticated or resolved.is_local)
            else UserRole.PUBLIC_VIEWER
        )

    actor_id = (request.headers.get("x-actor-id") or "").strip()[:150] or (
        "authenticated-analyst" if authenticated else "localhost-policy-analyst"
    )
    return Actor(actor_id=actor_id, role=role, authenticated=authenticated)


def require_roles(actor: Actor, allowed: frozenset[UserRole]) -> Actor:
    if actor.role not in allowed:
        raise ForbiddenError(f"Role '{actor.role.value}' is not permitted to perform this action.")
    return actor


def record_audit_event(
    session: Session,
    *,
    actor: Actor,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    request_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append an immutable audit record to `audit_events` (AUD-01)."""
    ev = AuditEvent(
        actor_id=actor.actor_id,
        actor_role=actor.role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        request_id=request_id,
        details=details,
    )
    session.add(ev)
    session.flush()
    return ev
