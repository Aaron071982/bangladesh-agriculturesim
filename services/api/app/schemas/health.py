from typing import Literal

from app.schemas.base import ApiModel

CheckStatus = Literal["ok", "error", "not_configured"]


class LivenessOut(ApiModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str


class DependencyCheck(ApiModel):
    name: str
    status: CheckStatus
    latency_ms: float | None = None
    detail: str | None = None


class ReadinessOut(ApiModel):
    status: Literal["ready", "not_ready"]
    checks: list[DependencyCheck]
