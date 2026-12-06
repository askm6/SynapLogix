"""SynapLogix REST API (FastAPI).

Run from the backend folder:  uvicorn app.main:app --reload
It implements every endpoint of the API contract (frontend/README.md, "API contract"). Every error answers in
the contract's format (section 5.6), {"detail": {"message": ..., "field": ...}}: invalid input 422, unknown
identifiers 404, conflicts 409, the database unreachable 503 and anything unexpected 500.
"""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError

from app.api.catalog import router as catalog_router
from app.api.fleet import router as fleet_router
from app.api.fuel import router as fuel_router
from app.api.optimize import router as optimize_router
from app.api.scenarios import router as scenarios_router
from app.core.config import get_settings
from app.db.models import APP_TABLES, CLASS_TABLES
from app.db.session import SessionDep
from app.optim.runs import fail_interrupted_runs

log = logging.getLogger("synaplogix")


def error(status: int, message: str, field: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": {"message": message, "field": field}})


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Runs left queued or running by a previous process never finish: mark them as failed."""
    if get_settings().database_configured:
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


@app.middleware("http")
async def unexpected_errors(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """An unexpected error answers 500 in the contract's format. This middleware sits inside CORS, so the
    answer carries the CORS headers and the interface can read it (FastAPI's own 500 page would not)."""
    try:
        return await call_next(request)
    except Exception as exc:  # noqa: BLE001 - the last resort for errors no handler expected
        log.exception("Unexpected error on %s %s", request.method, request.url.path)
        return error(500, f"Unexpected error ({type(exc).__name__}); see the API log")


app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(catalog_router)
app.include_router(scenarios_router)
app.include_router(fleet_router)
app.include_router(fuel_router)
app.include_router(optimize_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Invalid input answers 422 in the shape of the contract (section 5.6): {"detail": {"message", "field"}},
    naming the first invalid field, so the frontend can show the message under it."""
    first = exc.errors()[0]
    location = [str(part) for part in first.get("loc", ()) if part not in ("body", "query", "path")]
    field = ".".join(location) or None
    message = first.get("msg", "Invalid value")
    return error(422, f"{field}: {message}" if field else message, field)


# ODBC states of a server that cannot be reached or refuses the login, and SQL Server errors 4060 (cannot
# open the database: not restored yet) and 18456 (login failed), which pyodbc reports as ProgrammingError.
UNAVAILABLE_STATES = {"08001", "08004", "08S01", "HYT00", "HYT01", "28000"}
UNAVAILABLE_ERRORS = ("(4060)", "(18456)")


def database_unavailable(exc: SQLAlchemyError) -> bool:
    if isinstance(exc, (OperationalError, InterfaceError)):
        return True
    args: tuple[object, ...] = getattr(getattr(exc, "orig", None), "args", ())
    details = " ".join(str(arg) for arg in args)
    return bool(args) and (str(args[0]) in UNAVAILABLE_STATES or any(code in details for code in UNAVAILABLE_ERRORS))


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """The database unreachable or not restored answers 503 (the interface shows its "backend unavailable"
    notice with Retry); any other database error 500. Both are logged with the request."""
    log.error("Database error on %s %s: %s", request.method, request.url.path, exc)
    if database_unavailable(exc):
        return error(503, "The database is not available: check that SQL Server is running and BDIADelivery "
                          "is restored")
    return error(500, f"Database error ({type(exc).__name__}); see the API log")


@app.get("/", include_in_schema=False)
def root(request: Request) -> RedirectResponse:
    """The API's address opens its interactive documentation."""
    return RedirectResponse(f"{request.scope.get('root_path', '')}/docs")


@app.get("/live", tags=["system"])
def live() -> dict[str, str]:
    """Report that the API process is serving requests."""
    return {"status": "ok"}


@app.get("/health", tags=["system"])
def health(session: SessionDep) -> dict[str, object]:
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
