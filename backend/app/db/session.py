"""Database engine and sessions (SQL Server, class database BDIADelivery)."""
from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    # pool_pre_ping drops connections the server closed (container restarts). Inserts of many rows go through
    # pyodbc's fast_executemany instead of SQLAlchemy's "insertmanyvalues" batches, which were slower here.
    return create_engine(
        get_settings().sqlalchemy_url, pool_pre_ping=True, fast_executemany=True, use_insertmanyvalues=False
    )


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    if not get_settings().database_configured:
        raise HTTPException(
            status_code=503,
            detail={"message": "SQL Server is not configured", "field": None},
        )
    session = _session_factory()()
    try:
        yield session
    finally:
        session.close()


SessionDep = Annotated[Session, Depends(get_session)]
"""A request's session, as the endpoints declare it."""
