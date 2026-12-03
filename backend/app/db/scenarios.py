"""Orders of a scenario, wherever they are stored, and the scenario generator (RF-05).

The class scenario BDIA reads the class tables Pedidos and LineasPedido (order identifiers "1" to "133");
a generated scenario reads PedidosEscenario and LineasPedidoEscenario ("ORD0001", ...). Both give the same
rows, so the API and the optimizer do not need to know where a scenario comes from.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models import (
    Destino,
    Escenario,
    LineaPedido,
    LineaPedidoEscenario,
    Pedido,
    PedidoEscenario,
    Producto,
)
from synaplogix.data import DEPOT, generate_orders
from synaplogix.models import Destination, Product

CLASS_SCENARIO_ID = "BDIA"
GENERATED_PREFIX = "GEN"
# The reference date of the core generator: orders are dated that day or the day before.
REFERENCE_DATE = date(2026, 11, 12)


def generated_order_id(number: int) -> str:
    return f"ORD{number:04d}"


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
        rows = session.execute(
            select(Pedido.IdPedido, Pedido.FechaPedido, Pedido.IdCliente, Pedido.IdDestino).order_by(Pedido.IdPedido)
        )
        return [OrderRow(str(i), when.date(), str(c), str(d)) for i, when, c, d in rows]
    rows = session.execute(
        select(PedidoEscenario.NumeroPedido, PedidoEscenario.FechaPedido, PedidoEscenario.IdCliente,
               PedidoEscenario.IdDestino)
        .where(PedidoEscenario.IdEscenario == scenario.IdEscenario).order_by(PedidoEscenario.NumeroPedido)
    )
    return [OrderRow(generated_order_id(n), when, str(c), str(d)) for n, when, c, d in rows]


def lines(session: Session, scenario: Escenario) -> list[LineRow]:
    if scenario.Origen == "class":
        rows = session.execute(
            select(LineaPedido.IdPedido, LineaPedido.NumeroLinea, LineaPedido.IdProducto, LineaPedido.Cantidad)
            .order_by(LineaPedido.IdPedido, LineaPedido.NumeroLinea)
        )
        return [LineRow(str(o), n, str(p), q) for o, n, p, q in rows]
    rows = session.execute(
        select(LineaPedidoEscenario.NumeroPedido, LineaPedidoEscenario.NumeroLinea, LineaPedidoEscenario.IdProducto,
               LineaPedidoEscenario.Cantidad)
        .where(LineaPedidoEscenario.IdEscenario == scenario.IdEscenario)
        .order_by(LineaPedidoEscenario.NumeroPedido, LineaPedidoEscenario.NumeroLinea)
    )
    return [LineRow(generated_order_id(o), n, str(p), q) for o, n, p, q in rows]


def totals(session: Session) -> dict[str, Totals]:
    """Orders, lines and units of every scenario, in three queries."""
    result: dict[str, Totals] = {}
    n_orders = session.scalar(select(func.count()).select_from(Pedido)) or 0
    n_lines, units = session.execute(
        select(func.count(), func.coalesce(func.sum(func.cast(LineaPedido.Cantidad, Pedido.IdPedido.type)), 0))
    ).one()
    result[CLASS_SCENARIO_ID] = Totals(n_orders, n_lines, int(units))
    generated_orders = dict(session.execute(
        select(PedidoEscenario.IdEscenario, func.count()).group_by(PedidoEscenario.IdEscenario)
    ).all())
    for scenario_id, n, units in session.execute(
        select(LineaPedidoEscenario.IdEscenario, func.count(),
               func.sum(func.cast(LineaPedidoEscenario.Cantidad, Pedido.IdPedido.type)))
        .group_by(LineaPedidoEscenario.IdEscenario)
    ):
        result[scenario_id] = Totals(generated_orders.get(scenario_id, 0), n, int(units))
    return result


def destinations_of(session: Session, scenario: Escenario, order_ids: Iterable[str]) -> dict[str, str]:
    """Destination of each given order of the scenario."""
    wanted = set(order_ids)
    return {o.order_id: o.destination_id for o in orders(session, scenario) if o.order_id in wanted}


# ------------------------------------------------------------------------------------------ generator
def next_generated_id(session: Session) -> str:
    numbers = session.scalars(
        select(Escenario.IdEscenario).where(Escenario.IdEscenario.like(f"{GENERATED_PREFIX}%"))
    ).all()
    last = max((int(n[len(GENERATED_PREFIX):]) for n in numbers if n[len(GENERATED_PREFIX):].isdigit()), default=0)
    return f"{GENERATED_PREFIX}{last + 1:04d}"


def generate(session: Session, name: str, n_orders: int, mean_lines: int, max_units: int, seed: int) -> Escenario:
    """Creates a training scenario with the rules of the core generator (synaplogix.data.generate_orders) over
    the class catalog: mean_lines +/- 50 % lines of distinct products per order, 1 to max_units units per
    line, dated on the reference date or the day before, for one of 120 customers (class customers 1 to 120)
    and a random class destination. The same parameters and seed always give the same orders."""
    products = {
        str(id_): Product(str(id_), "", 0.0, 0, 1)
        for id_ in session.scalars(select(Producto.IdProducto).order_by(Producto.IdProducto))
    }
    destinations = {
        str(id_): Destination(str(id_), "", 0.0, 0.0)
        for id_ in session.scalars(select(Destino.IdDestino).order_by(Destino.IdDestino))
    }
    destinations.pop(DEPOT, None)
    generated = generate_orders(n_orders, destinations, products, mean_lines=mean_lines, max_units=max_units,
                                seed=seed, reference_date=REFERENCE_DATE)

    scenario = Escenario(IdEscenario=next_generated_id(session), Nombre=name, Tipo="training", Origen="generated",
                         Semilla=seed, NumPedidos=n_orders, MediaLineas=mean_lines, MaxUnidades=max_units)
    session.add(scenario)
    session.flush()
    # Up to 5,000 orders and 2.5 million lines: each table goes to SQL Server as one JSON document that
    # OPENJSON unpacks on the server, about three times faster than sending the rows one by one.
    number = {order.id: int(order.id[3:]) for order in generated}  # "ORD0001" -> 1
    orders_json = json.dumps(
        [[number[o.id], o.order_date.isoformat(), int(o.customer[1:]), int(o.destination)] for o in generated],
        separators=(",", ":"),
    )
    lines_json = json.dumps(
        [[number[o.id], k, int(line.product), line.quantity] for o in generated for k, line in enumerate(o.lines, 1)],
        separators=(",", ":"),
    )
    session.execute(
        text(
            "INSERT INTO PedidosEscenario (IdEscenario, NumeroPedido, FechaPedido, IdCliente, IdDestino) "
            "SELECT :scenario, n, d, c, dest FROM OPENJSON(:rows) "
            "WITH (n int '$[0]', d date '$[1]', c int '$[2]', dest int '$[3]')"
        ),
        {"scenario": scenario.IdEscenario, "rows": orders_json},
    )
    session.execute(
        text(
            "INSERT INTO LineasPedidoEscenario (IdEscenario, NumeroPedido, NumeroLinea, IdProducto, Cantidad) "
            "SELECT :scenario, n, k, p, q FROM OPENJSON(:rows) "
            "WITH (n int '$[0]', k smallint '$[1]', p int '$[2]', q int '$[3]')"
        ),
        {"scenario": scenario.IdEscenario, "rows": lines_json},
    )
    return scenario
