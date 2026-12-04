"""Start the API as the Docker image does: apply the database migrations, then serve on all interfaces.

    python backend/scripts/start_api.py          (PORT=8000 by default)

A class database restored without Alembic (only with sqlcmd) has the class tables but no migration record: it
is recorded as revision 0001 first, so the upgrade adds the application tables instead of recreating the
class tables. If the migrations cannot be applied, most often because the class database has not been
restored yet, it says how to fix it and starts the API anyway: /health then reports the database as unreachable, and every
endpoint answers 503 until the database is ready (no restart needed after restoring it).

One uvicorn process on purpose: the optimization runs are queued in it (app/optim/runs.py), and each process
would mark the runs of the others as interrupted when it starts.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def alembic(*args: str) -> bool:
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND).returncode == 0


def stamp_restored_class_database() -> None:
    """Records revision 0001 on a class database that has its tables but no migration record yet."""
    from sqlalchemy import inspect
    from sqlalchemy.exc import SQLAlchemyError

    from app.db.session import get_engine

    try:
        tables = set(inspect(get_engine()).get_table_names())
    except SQLAlchemyError:
        return  # unreachable or not restored: the upgrade below reports it
    if "Clientes" in tables and "alembic_version" not in tables:
        print("BDIADelivery has the class tables but no migration record: recording revision 0001", flush=True)
        alembic("stamp", "0001_class_baseline")


def main() -> None:
    stamp_restored_class_database()
    migrated = alembic("upgrade", "head")
    if not migrated:
        print(
            "\nThe database migrations could not be applied. If BDIADelivery has not been restored yet, put\n"
            "BDIADelivery_SQLServer.bak in database/backups/ and run, from the repository root on the host:\n"
            "    python backend/scripts/restore_class_db.py\n"
            "It restores the class database and applies the migrations. The API starts anyway.\n",
            file=sys.stderr,
            flush=True,
        )
    port = os.environ.get("PORT", "8000")
    os.chdir(BACKEND)
    os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", port])


if __name__ == "__main__":
    main()
