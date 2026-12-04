"""Check that the SQL Server database BDIADelivery comes, exactly, from the class sources.

    python backend/scripts/verify_class_sources.py --scripts <path>/Scripts --dump-folder <path>/BDIADelivery_MySQL

The two folders the class supplied:
- Scripts/SQLServer.txt and Scripts/MySQLWorkbench.txt: the scripts that create the schema and fill it with
  random data;
- BDIADelivery_MySQL/BDIADelivery_SQLServer.bak and BDIADelivery_MySQL.sql: the class database, as a SQL
  Server backup and as a MySQL dump.

Checks, in order:
1. Files: the backup the repository restores is byte for byte the class backup (SHA-256); the repository's copy
   of the SQL Server script is the class script; the dump defines the tables exactly as the MySQL script.
2. Backup: its header names BDIADelivery; a fresh restore of it, side by side, holds exactly the same rows
   (every column, geography points included) and the same schema as the database the application uses.
3. Schema: the DDL of SQLServer.txt, run in a scratch database, builds the same six tables (columns, types,
   nullability, identities, defaults, keys, foreign keys and checks) as the database.
4. Data rules: every row follows the rules of the scripts that do not depend on chance (province names and
   order, customer and destination patterns, each destination inside its province's area, product names and
   shelf lives, value ranges, products 1 to 1,000 on the lines, one order date).
5. MySQL dump: every row of the six tables, and every point, is identical in the dump and in the database.

The scratch databases are dropped at the end. Exits with status 1 if anything differs.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from sqlalchemy import text  # noqa: E402

from app.db.session import get_engine  # noqa: E402
from restore_class_db import BACKUP_NAME, sqlcmd  # noqa: E402
from verify_class_db import QUERIES, normalize, parse_mysql_dump  # noqa: E402

DATABASE = "BDIADelivery"
RESTORED = "BDIADelivery_verify_backup"
FROM_SCRIPT = "BDIADelivery_verify_script"
TABLES = ["Provincias", "Clientes", "Destinos", "Productos", "Pedidos", "LineasPedido"]
REPO_BACKUP = REPO / "database" / "backups" / BACKUP_NAME
REPO_SCRIPT = REPO / "database" / "class" / "BDIADelivery_SQLServer.sql"

failures: list[str] = []


def check(ok: bool, message: str) -> None:
    print(("  ok    " if ok else "  FAIL  ") + message)
    if not ok:
        failures.append(message)


def match(pattern: str, source: str) -> str:
    """The first group of a pattern that the class script must contain."""
    found = re.search(pattern, source)
    if found is None:
        raise SystemExit(f"The class script does not contain {pattern!r}: is it the original SQLServer.txt?")
    return found.group(1)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def create_tables(source: str) -> list[str]:
    """The CREATE TABLE statements of a script, with spacing normalized."""
    return [" ".join(m.split()) for m in re.findall(r"CREATE TABLE.*?\)\s*(?:ENGINE=InnoDB)?\s*;?\s*(?=\n\s*\n|\nGO)",
                                                     source, flags=re.S)]


# ------------------------------------------------------------------------------------------ 1. files
def check_files(scripts: Path, dump_folder: Path) -> None:
    print("1. Files")
    backup = dump_folder / BACKUP_NAME
    same = sha256(backup) == sha256(REPO_BACKUP)
    check(same, f"database/backups/{BACKUP_NAME} is byte for byte the class backup (SHA-256 {sha256(backup)[:16]}...)")

    class_script = (scripts / "SQLServer.txt").read_text(encoding="utf-8").replace("\r\n", "\n")
    repo_script = REPO_SCRIPT.read_text(encoding="utf-8").replace("\r\n", "\n")
    body = "\n".join(line for line in repo_script.split("\n")[3:]).lstrip("\n")  # without the 3-line header
    check(body.strip() == class_script.strip(), "database/class/BDIADelivery_SQLServer.sql is Scripts/SQLServer.txt "
          "plus a 3-line header")

    mysql_script = (scripts / "MySQLWorkbench.txt").read_text(encoding="utf-8").replace("\r\n", "\n")
    dump = (dump_folder / "BDIADelivery_MySQL.sql").read_text(encoding="utf-8").replace("\r\n", "\n")
    script_tables, dump_tables = create_tables(mysql_script), create_tables(dump)
    check(len(script_tables) == 6 and script_tables == dump_tables,
          f"the dump defines the {len(dump_tables)} tables exactly as Scripts/MySQLWorkbench.txt")


# ------------------------------------------------------------------------------------------ 2 and 3. schema
SCHEMA_QUERY = """
SELECT 'column', t.name, c.column_id, c.name, ty.name, c.max_length, c.precision, c.scale, c.is_nullable,
       c.is_identity, ISNULL(dc.definition, ''), ''
FROM sys.tables t JOIN sys.columns c ON c.object_id = t.object_id JOIN sys.types ty ON ty.user_type_id = c.user_type_id
LEFT JOIN sys.default_constraints dc ON dc.object_id = c.default_object_id
WHERE t.name IN ({tables})
UNION ALL
SELECT 'check', OBJECT_NAME(parent_object_id), 0, '', '', 0, 0, 0, 0, 0, definition, ''
FROM sys.check_constraints WHERE OBJECT_NAME(parent_object_id) IN ({tables})
UNION ALL
SELECT 'foreign key', OBJECT_NAME(fk.parent_object_id), 0, fk.name, OBJECT_NAME(fk.referenced_object_id), 0, 0, 0, 0, 0,
       COL_NAME(fkc.parent_object_id, fkc.parent_column_id), COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id)
FROM sys.foreign_keys fk JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
WHERE OBJECT_NAME(fk.parent_object_id) IN ({tables})
UNION ALL
SELECT CASE WHEN i.is_primary_key = 1 THEN 'primary key' ELSE 'unique' END, OBJECT_NAME(i.object_id), ic.key_ordinal,
       COL_NAME(ic.object_id, ic.column_id), '', 0, 0, 0, 0, 0, '', ''
FROM sys.indexes i JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
WHERE (i.is_primary_key = 1 OR i.is_unique_constraint = 1) AND OBJECT_NAME(i.object_id) IN ({tables})
"""


def schema(database: str) -> set[str]:
    """Columns, defaults, checks, foreign keys and keys of the six class tables (names of unnamed keys and
    checks are generated by SQL Server, so they are left out)."""
    rows = sqlcmd(SCHEMA_QUERY.format(tables=", ".join(f"'{t}'" for t in TABLES)), database=database)
    return set(rows.splitlines())


def restore_side_by_side() -> None:
    print("2. Backup restored side by side")
    backup = f"/var/opt/mssql/backup/{BACKUP_NAME}"
    header = sqlcmd(f"RESTORE HEADERONLY FROM DISK = N'{backup}'").splitlines()[0].split("|")
    collation = next((field for field in header if re.fullmatch(r"\w+_C[IS]_A[IS]\w*", field)), "?")
    check(header[9] == DATABASE, f"the backup holds database {header[9]}, backed up {header[18][:19]} on SQL Server "
                                 f"{header[25]}.{header[26]}.{header[27]}, collation {collation}")
    files = [line.split("|") for line in sqlcmd(f"RESTORE FILELISTONLY FROM DISK = N'{backup}'").splitlines()]
    moves = ", ".join(f"MOVE N'{f[0]}' TO N'/var/opt/mssql/data/{RESTORED}_{i}.{'ldf' if f[2] == 'L' else 'mdf'}'"
                      for i, f in enumerate(files))
    sqlcmd(f"IF DB_ID('{RESTORED}') IS NOT NULL DROP DATABASE [{RESTORED}]; "
           f"RESTORE DATABASE [{RESTORED}] FROM DISK = N'{backup}' WITH {moves}, RECOVERY")
    try:
        # Read from inside each database: with AUTO_CLOSE on (as in the class backup), sys.databases shows no
        # collation for a database that is closed at that moment.
        collations = [sqlcmd("SELECT CONVERT(sysname, DATABASEPROPERTYEX(DB_NAME(), 'Collation'))", database=name)
                      for name in (RESTORED, DATABASE)]
        check(collations[0] == collations[1] == collation,
              f"collation: backup {collation}, restored copy {collations[0]}, database {collations[1]}")
        options = sqlcmd(f"SELECT name, compatibility_level, recovery_model_desc, is_auto_close_on, is_read_only "
                         f"FROM sys.databases WHERE name IN ('{RESTORED}', '{DATABASE}') ORDER BY name").splitlines()
        settings = [line.split("|", 1)[1] for line in options]
        check(len(settings) == 2 and settings[0] == settings[1],
              f"database options as in the backup (compatibility level, recovery model, auto-close, read-only: "
              f"{settings[0].replace('|', ', ')})")
        for table in TABLES:
            columns = sqlcmd(f"SELECT STRING_AGG(CASE WHEN TYPE_NAME(system_type_id) IS NULL "
                             f"THEN QUOTENAME(name) + '.STAsBinary() AS ' + QUOTENAME(name) ELSE QUOTENAME(name) END, ', ') "
                             f"WITHIN GROUP (ORDER BY column_id) FROM sys.columns WHERE object_id = OBJECT_ID('{table}')",
                             database=RESTORED)
            counts = sqlcmd(
                f"SELECT (SELECT COUNT(*) FROM [{RESTORED}].dbo.{table}), "
                f"(SELECT COUNT(*) FROM (SELECT {columns} FROM [{RESTORED}].dbo.{table} EXCEPT "
                f"SELECT {columns} FROM [{DATABASE}].dbo.{table}) x), "
                f"(SELECT COUNT(*) FROM (SELECT {columns} FROM [{DATABASE}].dbo.{table} EXCEPT "
                f"SELECT {columns} FROM [{RESTORED}].dbo.{table}) x)"
            ).split("|")
            check(counts[1] == counts[2] == "0",
                  f"{table}: the {int(counts[0]):,} rows of the backup are in the database, every column "
                  f"identical ({counts[1]} missing, {counts[2]} extra)")
        ours, theirs = schema(DATABASE), schema(RESTORED)
        check(ours == theirs, f"the six tables have the backup's schema ({len(theirs)} columns, keys, foreign keys, "
                              f"checks and defaults; {len(theirs ^ ours)} differences)")
    finally:
        sqlcmd(f"DROP DATABASE [{RESTORED}]")


def schema_from_script(scripts: Path) -> None:
    print("3. Schema of Scripts/SQLServer.txt")
    source = (scripts / "SQLServer.txt").read_text(encoding="utf-8")
    ddl = source[: source.index("INSERT INTO Provincias")]
    statements = [s.strip() for s in re.split(r"^\s*GO\s*$", ddl, flags=re.M) if s.strip()]
    statements = [s for s in statements if not s.startswith(("CREATE DATABASE", "USE "))]
    sqlcmd(f"IF DB_ID('{FROM_SCRIPT}') IS NOT NULL DROP DATABASE [{FROM_SCRIPT}]; "
           f"CREATE DATABASE [{FROM_SCRIPT}] COLLATE Modern_Spanish_CI_AS")
    try:
        for statement in statements:
            sqlcmd(statement, database=FROM_SCRIPT)
        check(len(statements) == 6, f"the script's DDL creates {len(statements)} tables")
        ours, scripted = schema(DATABASE), schema(FROM_SCRIPT)
        for line in sorted(scripted ^ ours):
            print(f"        {'only in the script' if line in scripted else 'only in the database'}: {line}")
        check(ours == scripted, f"the database's six tables are exactly the script's ({len(scripted)} columns, keys, "
                                f"foreign keys, checks and defaults)")
    finally:
        sqlcmd(f"DROP DATABASE [{FROM_SCRIPT}]")


# ------------------------------------------------------------------------------------------ 4. data rules
def check_rules(scripts: Path) -> None:
    print("4. Rules of the scripts that do not depend on chance")
    source = (scripts / "SQLServer.txt").read_text(encoding="utf-8")
    provinces_block = source[source.index("INSERT INTO Provincias"):source.index("/* CLIENTES */")]
    provinces = re.findall(r"\('([^']+)'\)", provinces_block)
    centres = {name: (Decimal(lat), Decimal(lon), Decimal(radius))
               for name, lat, lon, radius in re.findall(r"\('([^']+)',\s*([-\d.]+),\s*([-\d.]+),\s*([\d.]+)\)", source)}
    names = dict(re.findall(r"WHEN (\d) THEN '([^']+)'", source[source.index("/* PRODUCTOS */"):]))
    names["9"] = match(r"ELSE '([^']+)'", source[source.index("/* PRODUCTOS */"):])
    shelf = {k: int(v) for k, v in re.findall(r"WHEN (\d) THEN (\d+)", source[source.index("CaducidadDias") :])
             if k in "0123456789"}
    shelf["9"] = int(match(r"ELSE (\d+)\s*END\s*FROM Numeros;\s*GO\s*/\* PEDIDOS", source))

    with get_engine().connect() as db:
        rows = db.execute(text("SELECT IdProvincia, Nombre FROM Provincias ORDER BY IdProvincia")).all()
        check([r.Nombre for r in rows] == provinces and [r.IdProvincia for r in rows] == list(range(1, 48)),
              f"Provincias: the {len(provinces)} provinces of the script, in its order, numbered 1 to 47")
        province_name = {r.IdProvincia: r.Nombre for r in rows}

        bad = [r for r in db.execute(text("SELECT IdCliente, Nombre, CIF, Telefono, Email FROM Clientes")).all()
               if r.Nombre != f"Distribuciones Alimentarias {r.IdCliente}" or r.CIF != f"B{r.IdCliente:08d}"
               or not re.fullmatch(r"6\d{8}", r.Telefono or "") or r.Email != f"cliente{r.IdCliente}@empresa.com"]
        check(not bad, f"Clientes: name, CIF and email follow the row number and phones are 6 + 8 digits "
                       f"({len(bad)} rows off)")

        destinations = db.execute(text(
            "SELECT IdDestino, Direccion, Ciudad, IdProvincia, Pais, CodigoPostal, Latitud, Longitud FROM Destinos"
        )).all()
        bad = []
        for d in destinations:
            lat, lon, radius = centres[province_name[d.IdProvincia]]
            if (d.Direccion != f"Calle {d.IdDestino}" or d.Ciudad != f"Ciudad {d.IdDestino}"
                    or d.IdProvincia != (d.IdDestino - 1) % 47 + 1 or d.Pais != "España"
                    or not re.fullmatch(r"\d{5}", d.CodigoPostal or "") or int(d.CodigoPostal) > 99998
                    or abs(d.Latitud - lat) > radius or abs(d.Longitud - lon) > radius):
                bad.append(d.IdDestino)
        check(not bad, f"Destinos: street, town and province follow the row number, country España, 5-digit "
                       f"postcode, and each point within its province's centre ± radius ({len(bad)} rows off)")

        bad = [p.IdProducto for p in db.execute(text(
            "SELECT IdProducto, Nombre, PrecioVenta, TiempoFabricacionMedioDias, CaducidadDias FROM Productos")).all()
            if p.Nombre != f"{names[str(p.IdProducto % 10)]}{p.IdProducto}"
            or p.CaducidadDias != shelf[str(p.IdProducto % 10)]
            or not Decimal("1.00") <= p.PrecioVenta <= Decimal("20.99") or not 1 <= p.TiempoFabricacionMedioDias <= 15]
        check(not bad, f"Productos: name and shelf life follow the row number, price 1.00 to 20.99, manufacturing "
                       f"1 to 15 days ({len(bad)} rows off)")

        dates, clients, places = db.execute(text(
            "SELECT COUNT(DISTINCT FechaPedido), SUM(CASE WHEN IdCliente BETWEEN 1 AND 500 THEN 0 ELSE 1 END), "
            "SUM(CASE WHEN IdDestino BETWEEN 1 AND 1500 THEN 0 ELSE 1 END) FROM Pedidos")).one()
        check(dates == 1 and clients == places == 0,
              "Pedidos: one order date (one GETDATE for the whole insert), customers 1 to 500, destinations 1 to 1,500")

        lines = defaultdict(list)
        for order, number in db.execute(text("SELECT IdPedido, NumeroLinea FROM LineasPedido ORDER BY 1, 2")):
            lines[order].append(number)
        sizes = {len(v) for v in lines.values()}
        consecutive = all(v == list(range(1, len(v) + 1)) for v in lines.values())
        products, quantities = db.execute(text(
            "SELECT SUM(CASE WHEN IdProducto BETWEEN 1 AND 1000 THEN 0 ELSE 1 END), "
            "SUM(CASE WHEN Cantidad BETWEEN 1 AND 500 THEN 0 ELSE 1 END) FROM LineasPedido")).one()
        check(consecutive and len(sizes) == 1 and products == quantities == 0,
              f"LineasPedido: every order has the same lines numbered 1 to {sizes.pop() if len(sizes) == 1 else '?'}, "
              f"products 1 to 1,000 (the script's % 1000), quantities 1 to 500")

        counts = {t: db.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar_one() for t in TABLES}
    print(f"        volumes: the script asks for 500 customers, 1,500 destinations, 10,000 products, 5,000 orders and "
          f"200 lines per order; the backup has {counts['Clientes']:,}, {counts['Destinos']:,}, "
          f"{counts['Productos']:,}, {counts['Pedidos']:,} and {counts['LineasPedido'] // max(counts['Pedidos'], 1)}")


# ------------------------------------------------------------------------------------------ 5. MySQL dump
def check_dump(dump_folder: Path) -> None:
    print("5. Row-by-row comparison with BDIADelivery_MySQL.sql")
    path = dump_folder / "BDIADelivery_MySQL.sql"
    dump = parse_mysql_dump(path)
    with get_engine().connect() as db:
        for table, query in QUERIES.items():
            key = (lambda r: (r[0], r[1])) if table == "LineasPedido" else (lambda r: r[0])
            ours = {key(r): r for r in ([normalize(v) for v in row] for row in db.execute(text(query)))}
            theirs = {key(r): r for r in dump.get(table, [])}
            different = sum(1 for k in ours.keys() & theirs.keys() if ours[k] != theirs[k])
            missing, extra = len(theirs.keys() - ours.keys()), len(ours.keys() - theirs.keys())
            check(different == missing == extra == 0,
                  f"{table}: {len(theirs):,} rows in the dump, {missing} missing, {extra} extra, {different} different")
        points = [(Decimal(lat), Decimal(lon)) for lon, lat in
                  re.findall(r"ST_GeomFromText\('POINT\(([-\d.]+) ([-\d.]+)\)'", path.read_text(encoding="utf-8"))]
        ids = [int(str(row[0])) for row in dump["Destinos"]]
        stored = {int(r[0]): (Decimal(str(r[1])), Decimal(str(r[2]))) for r in db.execute(text(
            "SELECT IdDestino, ROUND(Coordenadas.Lat, 7), ROUND(Coordenadas.Long, 7) FROM Destinos"))}
        different = sum(1 for id_, point in zip(ids, points) if stored.get(id_) != point)
        check(len(points) == len(ids) == len(stored) and different == 0,
              f"Destinos: the {len(points):,} geography points equal the dump's POINT values ({different} different)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scripts", type=Path, required=True, help="folder with SQLServer.txt and MySQLWorkbench.txt")
    parser.add_argument("--dump-folder", type=Path, required=True,
                        help="folder with BDIADelivery_SQLServer.bak and BDIADelivery_MySQL.sql")
    args = parser.parse_args()
    check_files(args.scripts, args.dump_folder)
    restore_side_by_side()
    schema_from_script(args.scripts)
    check_rules(args.scripts)
    check_dump(args.dump_folder)
    print(f"\nBDIADelivery comes exactly from the class sources." if not failures
          else f"\n{len(failures)} check(s) failed.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
