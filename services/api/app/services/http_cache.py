"""Cache headers that prevent internal publications leaking through a shared cache.

Internal-audience responses are never stored by intermediaries (`private, no-store`).
Public, versioned tiles of immutable publications may be cached. Audience is a deployment
setting, not a request header, so we do not rely on `Vary`.
"""

import hashlib

from pydantic import BaseModel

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


def data_etag(data: BaseModel) -> str:
    """Weak tag over the payload only: `meta` changes on every request."""
    return f'W/"{hashlib.sha256(data.model_dump_json().encode()).hexdigest()[:32]}"'


def revalidation_headers(audience: PublicationAudience, etag: str) -> dict[str, str]:
    """Browsers may keep a copy but must ask before using it; shared caches may not store it."""
    return {
        "Cache-Control": "private, no-cache",
        "ETag": etag,
        AUDIENCE_HEADER: audience.value,
    }


def etag_matches(if_none_match: str | None, etag: str) -> bool:
    if not if_none_match:
        return False
    tags = [tag.strip().removeprefix("W/") for tag in if_none_match.split(",")]
    return "*" in tags or etag.removeprefix("W/") in tags
