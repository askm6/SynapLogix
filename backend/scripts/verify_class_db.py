"""Check that the SQL Server database is the complete and correct class database BDIADelivery.

    python backend/scripts/verify_class_db.py
    python backend/scripts/verify_class_db.py --mysql-dump <path>/BDIADelivery_MySQL.sql

Checks the rows per table, the schema (keys, foreign keys and checks, all enabled and trusted), the absence of
orphan rows, that every destination's geography point matches its latitude and longitude, and DBCC CHECKDB.
With --mysql-dump it also compares every row with the class MySQL dump, value by value.
Exits with status 1 if anything differs.
"""
from __future__ import annotations

import argparse
import re
import sys
from decimal import Decimal
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import text  # noqa: E402

from app.db.session import get_engine  # noqa: E402

# The class database as distributed (.bak and MySQL dump): rows per table.
EXPECTED_ROWS = {
    "Provincias": 47,
    "Clientes": 500,
    "Destinos": 1500,
    "Productos": 10000,
    "Pedidos": 133,
    "LineasPedido": 17689,
}
EXPECTED_CONSTRAINTS = {"PRIMARY_KEY_CONSTRAINT": 6, "UNIQUE_CONSTRAINT": 1, "FOREIGN_KEY_CONSTRAINT": 5, "CHECK_CONSTRAINT": 3}

QUERIES = {
    "Provincias": "SELECT IdProvincia, Nombre FROM Provincias",
    "Clientes": "SELECT IdCliente, Nombre, CIF, Telefono, Email FROM Clientes",
    "Destinos": "SELECT IdDestino, Direccion, Ciudad, IdProvincia, Pais, CodigoPostal, Latitud, Longitud FROM Destinos",
    "Productos": "SELECT IdProducto, Nombre, PrecioVenta, TiempoFabricacionMedioDias, CaducidadDias FROM Productos",
    "Pedidos": "SELECT IdPedido, CONVERT(varchar(19), FechaPedido, 120), IdCliente, IdDestino FROM Pedidos",
    "LineasPedido": "SELECT IdPedido, NumeroLinea, IdProducto, Cantidad FROM LineasPedido",
}

failures: list[str] = []


def check(ok: bool, message: str) -> None:
    print(("  ok    " if ok else "  FAIL  ") + message)
    if not ok:
        failures.append(message)


def parse_mysql_dump(path: Path) -> dict[str, list[list[object]]]:
    """Rows of every INSERT of the dump. Strings stay strings, numbers become Decimal, NULL becomes None;
    the Coordenadas point is dropped (it is checked against Latitud/Longitud in SQL Server instead)."""
    source = path.read_text(encoding="utf-8")
    tables: dict[str, list[list[object]]] = {}
    for match in re.finditer(r"INSERT INTO\s+`?(\w+)`?\s*\([^)]*\)\s*VALUES", source):
        rows = tables.setdefault(match.group(1), [])
        i = match.end()
        while True:
            while source[i] in " \r\n\t,":
                i += 1
            if source[i] == ";":
                break
            i += 1  # "("
            row: list[object] = []
            value: list[str] = []
            depth, in_string, quoted = 0, False, False
            while True:
                c = source[i]
                if in_string:
                    if c == "\\":
                        value.append(source[i + 1]); i += 2; continue
                    if c == "'":
                        if source[i + 1] == "'":
                            value.append("'"); i += 2; continue
                        in_string = False
                    else:
                        value.append(c)
                    i += 1
                    continue
                if c == "'" and depth == 0:
                    in_string, quoted = True, True
                elif c == "(":
                    depth += 1; value.append(c)
                elif c == ")" and depth > 0:
                    depth -= 1; value.append(c)
                elif c in ",)" and depth == 0:
                    raw = "".join(value)
                    if quoted:
                        row.append(raw)
                    elif raw.strip().upper() == "NULL":
                        row.append(None)
                    elif raw.strip().startswith("ST_GeomFromText"):
                        pass
                    else:
                        row.append(Decimal(raw.strip()))
                    value, quoted = [], False
                    if c == ")":
                        i += 1
                        break
                else:
                    value.append(c)
                i += 1
            rows.append(row)
    return tables


def normalize(value: object) -> object:
    if value is None or isinstance(value, str):
        return value
    return Decimal(str(value))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mysql-dump", type=Path, help="class MySQL dump to compare every row with")
    args = parser.parse_args()

    with get_engine().connect() as db:
        print("Rows per table")
        for table, expected in EXPECTED_ROWS.items():
            count = db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
            check(count == expected, f"{table}: {count:,} rows (expected {expected:,})")

        print("Schema of the class tables")
        found: dict[str, int] = dict(
            db.execute(
                text(
                    "SELECT type_desc, COUNT(*) FROM sys.objects WHERE type IN ('PK','UQ','F','C') "
                    f"AND OBJECT_NAME(parent_object_id) IN ({', '.join(repr(t) for t in EXPECTED_ROWS)}) GROUP BY type_desc"
                )
            ).all()
        )
        for kind, expected in EXPECTED_CONSTRAINTS.items():
            check(found.get(kind, 0) == expected, f"{kind.replace('_', ' ').lower()}: {found.get(kind, 0)} (expected {expected})")
        untrusted = db.execute(
            text(
                "SELECT (SELECT COUNT(*) FROM sys.foreign_keys WHERE is_disabled = 1 OR is_not_trusted = 1) + "
                "(SELECT COUNT(*) FROM sys.check_constraints WHERE is_disabled = 1 OR is_not_trusted = 1)"
            )
        ).scalar_one()
        check(untrusted == 0, "every foreign key and check is enabled and trusted")

        print("Integrity")
        orphans = db.execute(
            text(
                """SELECT
                (SELECT COUNT(*) FROM LineasPedido l WHERE NOT EXISTS (SELECT 1 FROM Pedidos p WHERE p.IdPedido = l.IdPedido))
              + (SELECT COUNT(*) FROM LineasPedido l WHERE NOT EXISTS (SELECT 1 FROM Productos p WHERE p.IdProducto = l.IdProducto))
              + (SELECT COUNT(*) FROM Pedidos p WHERE NOT EXISTS (SELECT 1 FROM Clientes c WHERE c.IdCliente = p.IdCliente))
              + (SELECT COUNT(*) FROM Pedidos p WHERE NOT EXISTS (SELECT 1 FROM Destinos d WHERE d.IdDestino = p.IdDestino))
              + (SELECT COUNT(*) FROM Destinos d WHERE NOT EXISTS (SELECT 1 FROM Provincias v WHERE v.IdProvincia = d.IdProvincia))"""
            )
        ).scalar_one()
        check(orphans == 0, "no orphan rows")
        points = db.execute(
            text(
                "SELECT COUNT(*) FROM Destinos WHERE Coordenadas.STSrid <> 4326 "
                "OR ROUND(Coordenadas.Lat, 7) <> Latitud OR ROUND(Coordenadas.Long, 7) <> Longitud"
            )
        ).scalar_one()
        check(points == 0, "every Coordenadas point (SRID 4326) equals Latitud/Longitud")
        outside = db.execute(
            text("SELECT COUNT(*) FROM Destinos WHERE Latitud NOT BETWEEN 35.9 AND 43.9 OR Longitud NOT BETWEEN -9.4 AND 3.4")
        ).scalar_one()
        check(outside == 0, "every destination is inside mainland Spain")
    # DBCC needs its own connection outside a transaction.
    with get_engine().connect().execution_options(isolation_level="AUTOCOMMIT") as db:
        try:
            db.execute(text("DBCC CHECKDB(0) WITH NO_INFOMSGS"))
            check(True, "DBCC CHECKDB reports no errors")
        except Exception as error:  # noqa: BLE001 - any error means corruption or a failed check
            check(False, f"DBCC CHECKDB: {error}")

    if args.mysql_dump:
        print(f"Row-by-row comparison with {args.mysql_dump.name}")
        dump = parse_mysql_dump(args.mysql_dump)
        with get_engine().connect() as db:
            for table, query in QUERIES.items():
                key = (lambda r: (r[0], r[1])) if table == "LineasPedido" else (lambda r: r[0])
                ours = {key(r): r for r in ([normalize(v) for v in row] for row in db.execute(text(query)))}
                theirs = {key(r): r for r in dump.get(table, [])}
                different = sum(1 for k in ours.keys() & theirs.keys() if ours[k] != theirs[k])
                missing, extra = len(theirs.keys() - ours.keys()), len(ours.keys() - theirs.keys())
                check(
                    different == missing == extra == 0,
                    f"{table}: {len(ours):,} rows, {missing} missing, {extra} extra, {different} different",
                )

    print("\nBDIADelivery is complete and correct." if not failures else f"\n{len(failures)} check(s) failed.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
