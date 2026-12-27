"""Cache headers that prevent internal publications leaking through a shared cache.

Internal-audience responses are never stored by intermediaries (`private, no-store`).
Public, versioned tiles of immutable publications may be cached. Audience is a deployment
setting, not a request header, so we do not rely on `Vary`.
"""

from app.domain import PublicationAudience

AUDIENCE_HEADER = "x-spatial-audience"


def spatial_cache_headers(
    audience: PublicationAudience, *, immutable: bool = False
) -> dict[str, str]:
    if audience is PublicationAudience.INTERNAL:
        policy = "private, no-store"
    elif immutable:
        policy = "public, max-age=31536000, immutable"
    else:
        policy = "private, max-age=60"
    return {
        "Cache-Control": policy,
        AUDIENCE_HEADER: audience.value,
    }


def spatial_error_headers(audience: PublicationAudience) -> dict[str, str]:
    """Denial and validation errors are never stored; a cached 404 must not leak existence."""
    return {
        "Cache-Control": "private, no-store",
        AUDIENCE_HEADER: audience.value,
    }
