"""SynapLogix REST API (FastAPI).

Run from the backend folder:  uvicorn app.main:app --reload
The endpoints of the API contract (frontend/README.md) are added here one by one.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.catalog import router as catalog_router
from app.core.config import get_settings
from app.db.models import CLASS_TABLES
from app.db.session import get_session

app = FastAPI(
    title="SynapLogix API",
    version="0.1.0",
    description="Delivery planning for perishable goods from Mataró to all of mainland Spain.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(catalog_router)


@app.get("/health", tags=["system"])
def health(session: Annotated[Session, Depends(get_session)]) -> dict[str, object]:
    """API and database status, with the number of rows of each class table (from SQL Server metadata)."""
    try:
        database = session.execute(text("SELECT DB_NAME()")).scalar_one()
        rows = session.execute(
            text(
                "SELECT t.name, SUM(p.rows) FROM sys.tables t "
                "JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1) "
                "GROUP BY t.name"
            )
        ).all()
    except SQLAlchemyError as error:
        return {"status": "degraded", "database": {"status": "unreachable", "error": type(error).__name__}}
    counts = {name: int(count) for name, count in rows}
    return {
        "status": "ok",
        "database": {
            "status": "ok",
            "name": database,
            "tables": {table: counts.get(table) for table in CLASS_TABLES},
        },
    }
