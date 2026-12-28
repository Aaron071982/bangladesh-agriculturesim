from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, future=True)


@lru_cache
def get_engine() -> Engine:
    return make_engine(str(get_settings().database_url))


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@lru_cache
def get_ingest_engine() -> Engine:
    settings = get_settings()
    url = settings.ingest_database_url or settings.database_url
    return make_engine(str(url))


@lru_cache
def get_ingest_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_ingest_engine(), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a request-scoped read-only session (bdtwin_api)."""
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()


def get_write_db() -> Iterator[Session]:
    """FastAPI dependency yielding a DML-scoped session (bdtwin_ingest) for scenarios & audit."""
    session = get_ingest_sessionmaker()()
    try:
        yield session
    finally:
        session.close()
