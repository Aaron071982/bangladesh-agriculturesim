from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.session import get_db
from app.domain import PublicationAudience
from app.services.auth import verify_internal_access


def get_audience(request: Request) -> PublicationAudience:
    """Deployment audience, plus Bearer verification when an internal token is configured."""
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    return verify_internal_access(request, settings)


DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
Audience = Annotated[PublicationAudience, Depends(get_audience)]

MAX_PAGE_SIZE = 500

Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE, description="Page size")]
Offset = Annotated[int, Query(ge=0, description="Number of records to skip")]
