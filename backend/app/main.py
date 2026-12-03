"""SynapLogix REST API (FastAPI).

Run from the backend folder:  uvicorn app.main:app --reload
The endpoints of the API contract (frontend/README.md) are added here one by one.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.catalog import router as catalog_router
from app.api.fleet import router as fleet_router
from app.api.optimize import router as optimize_router
from app.api.scenarios import router as scenarios_router
from app.core.config import get_settings
from app.db.models import APP_TABLES, CLASS_TABLES
from app.db.session import get_session
from app.optim.runs import fail_interrupted_runs



@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Runs left queued or running by a previous process never finish: mark them as failed."""
    try:
        fail_interrupted_runs()
    except SQLAlchemyError:
        pass  # without a database the API still starts; /health reports it
    yield


app = FastAPI(
    lifespan=lifespan,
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
app.include_router(scenarios_router)
app.include_router(fleet_router)
app.include_router(optimize_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    """Invalid input answers 422 in the shape of the contract (section 5.6): {"detail": {"message", "field"}},
    naming the first invalid field, so the frontend can show the message under it."""
    first = error.errors()[0]
    location = [str(part) for part in first.get("loc", ()) if part not in ("body", "query", "path")]
    field = ".".join(location) or None
    message = first.get("msg", "Invalid value")
    return JSONResponse(
        status_code=422,
        content={"detail": {"message": f"{field}: {message}" if field else message, "field": field}},
    )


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
            "tables": {table: counts.get(table) for table in CLASS_TABLES + APP_TABLES},
        },
    }
