from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.session import get_db, get_write_db
from app.domain import PublicationAudience
from app.services.auth import (
    AUDIT_READ_ROLES,
    SCENARIO_WRITE_ROLES,
    Actor,
    require_roles,
    resolve_actor,
    verify_internal_access,
)


def get_audience(request: Request) -> PublicationAudience:
    """Deployment audience, plus Bearer verification when an internal token is configured."""
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    return verify_internal_access(request, settings)


def get_scenario_actor(request: Request) -> Actor:
    """Resolve and enforce RBAC for scenario write operations (SEC-07/08)."""
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    return require_roles(resolve_actor(request, settings), SCENARIO_WRITE_ROLES)


def get_audit_actor(request: Request) -> Actor:
    """Resolve and enforce RBAC for audit log inspection."""
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    return require_roles(resolve_actor(request, settings), AUDIT_READ_ROLES)


DbSession = Annotated[Session, Depends(get_db)]
WriteDbSession = Annotated[Session, Depends(get_write_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
Audience = Annotated[PublicationAudience, Depends(get_audience)]
ScenarioActor = Annotated[Actor, Depends(get_scenario_actor)]
AuditActor = Annotated[Actor, Depends(get_audit_actor)]

MAX_PAGE_SIZE = 500

Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE, description="Page size")]
Offset = Annotated[int, Query(ge=0, description="Number of records to skip")]
