"""Orders of a scenario, wherever they are stored; the scenario generator (RF-05) and imported scenarios (RF-03).

The class scenario BDIA reads the class tables Pedidos and LineasPedido (order identifiers "1" to "133").
Generated (GEN0001, ...) and imported (IMP0001, ...) scenarios read PedidosEscenario and LineasPedidoEscenario,
with text identifiers ("ORD0001", or the file's own). Both give the same rows, so the API and the optimizer
do not need to know where a scenario comes from.
"""
from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.clock import now_mataro
from app.db.models import Escenario, LineaPedido, LineaPedidoEscenario, Pedido, PedidoEscenario
from synaplogix.data import DEPOT, generate_orders
from synaplogix.models import Destination, OrderLine, Product

CLASS_SCENARIO_ID = "BDIA"
GENERATED_PREFIX = "GEN"
IMPORTED_PREFIX = "IMP"


@dataclass(frozen=True)
class OrderRow:
    order_id: str
    order_date: date
    customer_id: str
    destination_id: str


@dataclass(frozen=True)
class LineRow:
    order_id: str
    line_number: int
    product_id: str
    quantity: int


@dataclass(frozen=True)
class Totals:
    n_orders: int
    n_lines: int
    total_units: int


def get(session: Session, scenario_id: str) -> Escenario | None:
    return session.get(Escenario, scenario_id)


def orders(session: Session, scenario: Escenario) -> list[OrderRow]:
    if scenario.Origen == "class":
        class_rows = session.execute(
            select(Pedido.IdPedido, Pedido.FechaPedido, Pedido.IdCliente, Pedido.IdDestino).order_by(Pedido.IdPedido)
        )
        return [OrderRow(str(i), when.date(), str(c), str(d)) for i, when, c, d in class_rows]
    rows = session.execute(
        select(PedidoEscenario.IdPedido, PedidoEscenario.FechaPedido, PedidoEscenario.IdCliente,
               PedidoEscenario.IdDestino)
        .where(PedidoEscenario.IdEscenario == scenario.IdEscenario).order_by(PedidoEscenario.Orden)
    )
    return [OrderRow(i, when, c, d) for i, when, c, d in rows]


def lines(session: Session, scenario: Escenario) -> list[LineRow]:
    if scenario.Origen == "class":
        class_rows = session.execute(
            select(LineaPedido.IdPedido, LineaPedido.NumeroLinea, LineaPedido.IdProducto, LineaPedido.Cantidad)
            .order_by(LineaPedido.IdPedido, LineaPedido.NumeroLinea)
        )
        return [LineRow(str(o), n, str(p), q) for o, n, p, q in class_rows]
    rows = session.execute(
        select(LineaPedidoEscenario.IdPedido, LineaPedidoEscenario.NumeroLinea, LineaPedidoEscenario.IdProducto,
               LineaPedidoEscenario.Cantidad)
        .join(PedidoEscenario, (PedidoEscenario.IdEscenario == LineaPedidoEscenario.IdEscenario)
              & (PedidoEscenario.IdPedido == LineaPedidoEscenario.IdPedido))
        .where(LineaPedidoEscenario.IdEscenario == scenario.IdEscenario)
        .order_by(PedidoEscenario.Orden, LineaPedidoEscenario.NumeroLinea)
    )
    return [LineRow(o, n, p, q) for o, n, p, q in rows]


def class_totals(session: Session) -> Totals:
    """Orders, lines and units of the class scenario BDIA, counted from the class tables (small and fixed)."""
    n_orders = session.scalar(select(func.count()).select_from(Pedido)) or 0
    n_lines, units = session.execute(
        select(func.count(), func.coalesce(func.sum(func.cast(LineaPedido.Cantidad, Pedido.IdPedido.type)), 0))
    ).one()
    return Totals(n_orders, n_lines, int(units))


def totals(scenario: Escenario, class_totals_: Totals) -> Totals:
    """Orders, lines and units of a scenario: those stored when it was created (migration 0009), or the class
    totals for BDIA."""
    if scenario.Origen == "class":
        return class_totals_
    return Totals(scenario.NumPedidos or 0, scenario.NumLineas or 0, scenario.TotalUnidades or 0)


def order_totals(session: Session, scenario: Escenario) -> dict[str, tuple[int, int]]:
    """Lines and units of each order of a scenario, added up by SQL Server (GET /orders), so the interface
    does not need to download every line to show them."""
    if scenario.Origen == "class":
        rows = session.execute(
            select(LineaPedido.IdPedido, func.count(), func.sum(func.cast(LineaPedido.Cantidad, Pedido.IdPedido.type)))
            .group_by(LineaPedido.IdPedido)
        )
        return {str(order): (n, int(units)) for order, n, units in rows}
    rows = session.execute(
        select(LineaPedidoEscenario.IdPedido, func.count(),
               func.sum(func.cast(LineaPedidoEscenario.Cantidad, Pedido.IdPedido.type)))
        .where(LineaPedidoEscenario.IdEscenario == scenario.IdEscenario)
        .group_by(LineaPedidoEscenario.IdPedido)
    )
    return {order: (n, int(units)) for order, n, units in rows}


def lines_by_order(session: Session, scenario: Escenario) -> dict[str, list[OrderLine]]:
    """The lines of each order, as the optimizer reads them (app/optim/runs.py). Read in the order of the
    tables' primary key (order, line number), which needs no sort, and built straight into the core's
    OrderLine: for a 500,000-line scenario this saves over half a second against lines()."""
    result: dict[str, list[OrderLine]] = defaultdict(list)
    if scenario.Origen == "class":
        for order, product, quantity in session.execute(
            select(LineaPedido.IdPedido, LineaPedido.IdProducto, LineaPedido.Cantidad)
            .order_by(LineaPedido.IdPedido, LineaPedido.NumeroLinea)
        ):
            result[str(order)].append(OrderLine(str(product), quantity))
        return result
    for order_id, product_id, units in session.execute(
        select(LineaPedidoEscenario.IdPedido, LineaPedidoEscenario.IdProducto, LineaPedidoEscenario.Cantidad)
        .where(LineaPedidoEscenario.IdEscenario == scenario.IdEscenario)
        .order_by(LineaPedidoEscenario.IdPedido, LineaPedidoEscenario.NumeroLinea)
    ):
        result[order_id].append(OrderLine(product_id, units))
    return result


def destinations_of(session: Session, scenario: Escenario, order_ids: Iterable[str]) -> dict[str, str]:
    """Destination of each given order of the scenario."""
    wanted = set(order_ids)
    return {o.order_id: o.destination_id for o in orders(session, scenario) if o.order_id in wanted}


# ------------------------------------------------------------------------------------------ storing orders
SEQUENCES = {GENERATED_PREFIX: "SeqEscenariosGenerados", IMPORTED_PREFIX: "SeqEscenariosImportados"}


def next_id(session: Session, prefix: str) -> str:
    """The next identifier of a kind of scenario (GEN0001, IMP0001, ...). It comes from a SQL Server sequence
    (migration 0006), so an identifier is never given twice, even after its scenario is deleted."""
    number = session.execute(text(f"SELECT NEXT VALUE FOR {SEQUENCES[prefix]}")).scalar_one()
    return f"{prefix}{number:04d}"


def _store(session: Session, scenario: Escenario, order_rows: Sequence[OrderRow], line_rows: Sequence[LineRow]) -> None:
    """Writes a scenario's orders and lines. Up to 5,000 orders and 2.5 million lines: each table goes to SQL
    Server as one JSON document that OPENJSON unpacks on the server, about three times faster than sending
    the rows one by one. The scenario's totals are stored with it (migration 0009)."""
    scenario.NumPedidos = len(order_rows)
    scenario.NumLineas = len(line_rows)
    scenario.TotalUnidades = sum(line.quantity for line in line_rows)
    session.add(scenario)
    session.flush()
    position = {o.order_id: k for k, o in enumerate(order_rows, 1)}
    session.execute(
        text(
            "INSERT INTO PedidosEscenario (IdEscenario, IdPedido, Orden, FechaPedido, IdCliente, IdDestino) "
            "SELECT :scenario, o, n, d, c, dest FROM OPENJSON(:rows) "
            "WITH (o varchar(20) '$[0]', n int '$[1]', d date '$[2]', c varchar(20) '$[3]', dest varchar(20) '$[4]')"
        ),
        {"scenario": scenario.IdEscenario, "rows": json.dumps(
            [[o.order_id, position[o.order_id], o.order_date.isoformat(), o.customer_id, o.destination_id]
             for o in order_rows], ensure_ascii=False, separators=(",", ":"))},
    )
    if line_rows:
        session.execute(
            text(
                "INSERT INTO LineasPedidoEscenario (IdEscenario, IdPedido, NumeroLinea, IdProducto, Cantidad) "
                "SELECT :scenario, o, k, p, q FROM OPENJSON(:rows) "
                "WITH (o varchar(20) '$[0]', k smallint '$[1]', p varchar(20) '$[2]', q int '$[3]')"
            ),
            {"scenario": scenario.IdEscenario, "rows": json.dumps(
                [[l.order_id, l.line_number, l.product_id, l.quantity] for l in line_rows],
                ensure_ascii=False, separators=(",", ":"))},
        )


def generate(session: Session, name: str, n_orders: int, mean_lines: int, max_units: int, seed: int,
             product_ids: Sequence[str], destination_ids: Sequence[str]) -> Escenario:
    """Creates a training scenario with the rules of the core generator (synaplogix.data.generate_orders) over
    the catalog of the API (class plus imported rows): mean_lines +/- 50 % lines of distinct products per
    order, 1 to max_units units per line, dated today in Mataró or the day before, for one of 120 customers
    (class customers 1 to 120) and a random destination. The same parameters, seed, catalog and day always
    give the same orders."""
    products = {id_: Product(id_, "", 0.0, 0, 1) for id_ in product_ids}
    destinations = {id_: Destination(id_, "", 0.0, 0.0) for id_ in destination_ids if id_ != DEPOT}
    now = now_mataro()
    generated = generate_orders(n_orders, destinations, products, mean_lines=mean_lines, max_units=max_units,
                                seed=seed, reference_date=now.date())
    scenario = Escenario(IdEscenario=next_id(session, GENERATED_PREFIX), Nombre=name, Tipo="training",
                         Origen="generated", Semilla=seed, NumPedidos=n_orders, MediaLineas=mean_lines,
                         MaxUnidades=max_units, FechaCreacion=now)
    _store(
        session, scenario,
        [OrderRow(o.id, o.order_date, str(int(o.customer[1:])), o.destination) for o in generated],
        [LineRow(o.id, k, line.product, line.quantity) for o in generated for k, line in enumerate(o.lines, 1)],
    )
    return scenario


def create_imported(session: Session, name: str, type_: str, order_rows: Sequence[OrderRow],
                    line_rows: Sequence[LineRow]) -> Escenario:
    """Creates a scenario from an imported file (IMP0001, ...), with its orders in file order."""
    scenario = Escenario(IdEscenario=next_id(session, IMPORTED_PREFIX), Nombre=name, Tipo=type_, Origen="imported",
                         FechaCreacion=now_mataro())
    _store(session, scenario, order_rows, line_rows)
    return scenario
