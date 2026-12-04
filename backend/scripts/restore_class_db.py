"""Restore the class backup into the SQL Server container, mark the Alembic baseline and apply the migrations.

    python backend/scripts/restore_class_db.py            restore if BDIADelivery does not exist yet
    python backend/scripts/restore_class_db.py --replace  overwrite an existing BDIADelivery (its data is lost)

Needs `docker compose up -d db` first and database/backups/BDIADelivery_SQLServer.bak (see database/README.md).
The password is read from .env and passed to sqlcmd through an environment variable, never on the command line.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.config import REPO_ROOT, get_settings  # noqa: E402

CONTAINER = "synaplogix-db"
BACKUP_NAME = "BDIADelivery_SQLServer.bak"
SQLCMD = "/opt/mssql-tools18/bin/sqlcmd"


def sqlcmd(query: str, database: str = "master") -> str:
    """Run a query in the container as sa and return its output (no headers, '|' between columns)."""
    env = {**os.environ, "SQLCMDPASSWORD": get_settings().mssql_sa_password}
    result = subprocess.run(
        ["docker", "exec", "-e", "SQLCMDPASSWORD", CONTAINER, SQLCMD, "-S", "localhost", "-U", "sa", "-C",
         "-d", database, "-b", "-h", "-1", "-W", "-s", "|", "-Q", "SET NOCOUNT ON; " + query],
        capture_output=True, text=True, env=env, check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"sqlcmd failed:\n{result.stdout}{result.stderr}")
    return result.stdout.strip()


def wait_for_server(timeout_s: int = 120) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Health.Status}}", CONTAINER], capture_output=True, text=True
        ).stdout.strip()
        if state == "healthy":
            return
        if not state:
            raise SystemExit(f"Container {CONTAINER} is not running. Start it with: docker compose up -d db")
        time.sleep(3)
    raise SystemExit(f"SQL Server did not become healthy in {timeout_s} s (docker compose logs db).")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--replace", action="store_true", help="overwrite an existing database")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.mssql_sa_password:
        raise SystemExit("MSSQL_SA_PASSWORD is empty. Copy .env.example to .env and set it.")
    if not (REPO_ROOT / "database" / "backups" / BACKUP_NAME).exists():
        raise SystemExit(f"Missing database/backups/{BACKUP_NAME} (see database/README.md).")

    wait_for_server()
    name = settings.db_name
    exists = sqlcmd(f"SELECT COUNT(*) FROM sys.databases WHERE name = N'{name}'") == "1"
    restored = not exists or args.replace
    if not restored:
        print(f"{name} already exists; nothing restored (use --replace to overwrite it).")
    else:
        backup = f"/var/opt/mssql/backup/{BACKUP_NAME}"
        files = [line.split("|") for line in sqlcmd(f"RESTORE FILELISTONLY FROM DISK = N'{backup}'").splitlines()]
        moves = ", ".join(
            f"MOVE N'{f[0]}' TO N'/var/opt/mssql/data/{name}{'_log.ldf' if f[2] == 'L' else ('.mdf' if i == 0 else f'_{i}.ndf')}'"
            for i, f in enumerate(files)
        )
        print(f"Restoring {BACKUP_NAME} as {name} ({len(files)} files)")
        sqlcmd(f"RESTORE DATABASE [{name}] FROM DISK = N'{backup}' WITH {moves}, REPLACE, RECOVERY, STATS = 25")

    # A freshly restored schema is revision 0001: record it, then apply the application migrations on top
    # (ConfiguracionesFlota, runs, scenarios, ...). An existing database keeps its revision and is upgraded.
    try:
        if restored:
            subprocess.run([sys.executable, "-m", "alembic", "stamp", "0001_class_baseline"], cwd=BACKEND, check=True)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)
    except subprocess.CalledProcessError:
        # Most often: no ODBC driver on this machine. The API container (docker compose up -d api) records the
        # baseline and applies the migrations itself when it starts.
        print(
            "\nThe migrations could not be applied from this machine (it needs the ODBC Driver 18 for SQL Server).\n"
            "Start or restart the API container instead, which applies them: docker compose up -d api "
            "(or docker compose restart api).\n",
            file=sys.stderr,
        )

    counts = sqlcmd(
        "SELECT t.name, SUM(p.rows) FROM sys.tables t JOIN sys.partitions p ON p.object_id = t.object_id "
        "AND p.index_id IN (0, 1) GROUP BY t.name ORDER BY t.name",
        database=name,
    )
    print("Rows per table:")
    for line in counts.splitlines():
        table, rows = line.split("|")
        print(f"  {table:<16} {int(rows):>10,}")


if __name__ == "__main__":
    main()
