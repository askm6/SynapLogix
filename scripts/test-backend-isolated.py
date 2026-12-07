"""Run backend tests against the class backup on a disposable SQL Server."""

import argparse
import os
import secrets
import subprocess
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATABASE = "SynapLogixTests"
BACKUP = "/tmp/class-backup.bak"
SQL_IMAGE = "mcr.microsoft.com/mssql/server:2022-latest"


def docker(*args: str, **options) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args], cwd=ROOT, text=True, check=True, **options
    )


def sql(container: str, query: str, **options) -> subprocess.CompletedProcess[str]:
    return docker(
        "exec", container, "sh", "-c",
        'export SQLCMDPASSWORD="$MSSQL_SA_PASSWORD"; '
        'exec /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -C -b -l 4 '
        '-h -1 -W -w 65535 -s "|" -Q "$1"',
        "sqlcmd", "SET NOCOUNT ON; " + query, **options,
    )


def restore(container: str) -> None:
    deadline = time.monotonic() + 120
    while True:
        try:
            sql(container, "SELECT 1", capture_output=True)
            break
        except subprocess.CalledProcessError:
            if time.monotonic() >= deadline:
                raise RuntimeError("The disposable SQL Server did not start.") from None
            time.sleep(2)

    files = sql(
        container, f"RESTORE FILELISTONLY FROM DISK = N'{BACKUP}'",
        capture_output=True,
    ).stdout
    moves = []
    for row in files.splitlines():
        logical, _, kind, *_ = row.split("|")
        logical = logical.replace("'", "''")
        extension = "ldf" if kind == "L" else "mdf"
        target = f"/var/opt/mssql/data/{DATABASE}-{len(moves)}.{extension}"
        moves.append(f"MOVE N'{logical}' TO N'{target}'")
    if not moves:
        raise RuntimeError("The backup contains no database files.")
    sql(
        container,
        f"RESTORE DATABASE [{DATABASE}] FROM DISK = N'{BACKUP}' WITH "
        + ", ".join(moves),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--backup", type=Path,
        default=ROOT / "database" / "backups" / "BDIADelivery_SQLServer.bak",
    )
    args = parser.parse_args()
    backup = args.backup.resolve()
    if not backup.is_file():
        parser.error(f"Class backup not found: {backup}")

    suffix = secrets.token_hex(5)
    network = f"synaplogix-test-net-{suffix}"
    container = f"synaplogix-test-sql-{suffix}"
    image = f"synaplogix-test-api:{suffix}"
    env = {**os.environ, "MSSQL_SA_PASSWORD": "SqlTest1!" + secrets.token_hex(24)}
    docker("image", "inspect", SQL_IMAGE, capture_output=True)
    docker("build", "--target", "api", "-f", "backend/Dockerfile", "-t", image, ".")
    try:
        docker("network", "create", "--internal", network, capture_output=True)
        try:
            docker(
                "run", "--pull", "never", "--rm", "-d", "--name", container,
                "--network", network, "--network-alias", "validation-db",
                "--mount", f"type=bind,source={backup},target={BACKUP},readonly",
                "-e", "ACCEPT_EULA=Y", "-e", "MSSQL_PID=Developer",
                "-e", "MSSQL_SA_PASSWORD", SQL_IMAGE, env=env,
                capture_output=True,
            )
            try:
                restore(container)
                docker(
                    "run", "--pull", "never", "--rm", "--network", network,
                    "-e", "DB_HOST=validation-db", "-e", f"DB_NAME={DATABASE}",
                    "-e", "DATABASE_URL=", "-e", "MSSQL_SA_PASSWORD",
                    "-e", "SYNAPLOGIX_TEST_SQL=1", image, "sh", "-ec",
                    "python -m alembic stamp 0001_class_baseline && "
                    "python -m alembic upgrade head && "
                    "python -m pytest -q -rs -p no:cacheprovider",
                    env=env,
                )
            finally:
                docker("stop", container, capture_output=True)
        finally:
            docker("network", "rm", network, capture_output=True)
    finally:
        docker("image", "rm", image, capture_output=True)


if __name__ == "__main__":
    main()
