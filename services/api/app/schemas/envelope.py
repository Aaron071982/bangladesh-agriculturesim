"""Consistent response envelopes shared by every endpoint.

Success:  {"data": <payload>, "meta": {...}}
Error:    {"error": {"code", "message", "details", "request_id"}}
"""

from datetime import UTC, datetime
from typing import Any

from pydantic import Field

from app.logging_config import request_id_var
from app.schemas.base import ApiModel

API_VERSION = "v1"


def _now() -> datetime:
    return datetime.now(UTC)


def _request_id() -> str | None:
    return request_id_var.get()


class ResponseMeta(ApiModel):
    request_id: str | None = Field(default_factory=_request_id)
    api_version: str = API_VERSION
    generated_at: datetime = Field(default_factory=_now)


class PageMeta(ResponseMeta):
    total: int = Field(ge=0, description="Total number of records matching the query")
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class Envelope[T](ApiModel):
    data: T
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


class PageEnvelope[T](ApiModel):
    data: list[T]
    meta: PageMeta


class ErrorDetail(ApiModel):
    field: str | None = Field(default=None, description="Dotted location of the invalid input")
    message: str
    type: str | None = None


class ErrorBody(ApiModel):
    code: str = Field(description="Stable machine-readable error code")
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)
    request_id: str | None = None


class ErrorResponse(ApiModel):
    error: ErrorBody


def error_payload(
    code: str, message: str, details: list[ErrorDetail] | None = None
) -> dict[str, Any]:
    return ErrorResponse(
        error=ErrorBody(
            code=code, message=message, details=details or [], request_id=request_id_var.get()
        )
    ).model_dump(mode="json")
