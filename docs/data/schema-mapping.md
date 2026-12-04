# Source data mapping

## Scope

This document records verified source structures and proposed mappings
to the application model.

The application database is the class database `BDIADelivery` on
SQL Server 2022 (decision DEC-10). The class backup
`BDIADelivery_SQLServer.bak` was restored and verified on 2026-12-03;
see [database/README.md](../../database/README.md).

## Orders and order lines

The following key definitions are consistent across the supplied
SQL Server scripts and the MySQL dump.

| Source table | Primary key | Meaning |
|---|---|---|
| Pedidos | IdPedido | Identifies an order. |
| LineasPedido | IdPedido, NumeroLinea | Identifies a line within an order. |

Each order line carries its parent order identifier in `IdPedido`.
`IdProducto` identifies the product, not the order line.

## Proposed field mapping

| Source field | Application field | Rule |
|---|---|---|
| Pedidos.IdPedido | order_id | Preserve the source identifier. |
| Pedidos.FechaPedido | order_date | Preserve the supplied date and time until temporal conversion rules are agreed. |
| Pedidos.IdCliente | customer_id | Preserve the customer reference. |
| Pedidos.IdDestino | destination_id | Preserve the destination reference. |
| LineasPedido.IdPedido | order_id | Link the line to its parent order. |
| LineasPedido.NumeroLinea | line_number | Preserve line identity within the order. |
| LineasPedido.IdProducto | product_id | Preserve the product reference. |
| LineasPedido.Cantidad | quantity | Preserve the quantity without aggregation. |

Application field names are proposed and must be coordinated with the
shared contracts.

Implemented in `backend/app/api/catalog.py` and `backend/app/api/scenarios.py`
(2026-12-03, imports 2026-12-04): identifiers are returned as text,
`line_number` is part of every order line (imported lines keep the file's
line numbers or are numbered in file order, and a repeated product is kept
on its own line, as in the example below), and the
order date is returned as a date while the time-of-day rules (DEC-04) are
pending. The class database has no depot and no scenarios: the API adds the
depot Mataró (`D000`) to the destinations and exposes the class orders as
one real scenario, `BDIA`.

## Repeated products

Two lines may reference the same product while having different line
numbers. They must remain separate after import.

For example, order 100 with product 25 on lines 1 and 2, containing
20 and 30 units respectively, must retain both lines and total 50 units.

Using only `order_id` and `product_id` as the line identifier would
incorrectly treat these records as duplicates.

## Sources inspected

- `bdiadelivery (1).sql`
- `bdiadelivery_story (1).sql`
- `BDIADelivery_MySQL.sql` from the supplied archive

The `BDIADelivery_SQLServer.bak` backup was restored in SQL Server 2022 on
2026-12-03. Every row of its six tables (29,869 in total) is identical to
the MySQL dump; `backend/scripts/verify_class_db.py` repeats the check.

## Order line constraints

The inspected SQL Server scripts and MySQL dump declare these rules:

| Field or combination | Declared constraint |
|---|---|
| IdPedido, NumeroLinea | Unique primary key. Neither field may be null. |
| IdPedido | Must reference an existing record in Pedidos. |
| IdProducto | Must reference an existing record in Productos. |
| Cantidad | Required integer between 1 and 500, inclusive. |

Verified on the restored database (2026-12-03): these constraints exist,
are enabled and trusted, and no row violates them. Of the 17,689 order
lines, 1,130 order/product pairs appear on more than one line, so the
repeated-product rule above applies to real data.

## Import validation examples

| Case | Expected outcome |
|---|---|
| Two different line numbers containing the same product | Preserve both lines. |
| Two records with the same order ID and line number | Report a duplicate line identifier. Do not silently overwrite either record. |
| A line references an unknown order | Report the missing order reference. |
| A line references an unknown product | Report the missing product reference. |
| Quantity is 0 or 501 | Report a quantity outside the declared range. |
| Quantity is 1 or 500 | Accept the quantity if the remaining fields are valid. |

The import layer must check these rules even when data is read from
files rather than directly from a database.

## Customer mapping

The following application field names are proposed and must be
aligned with the shared contracts before implementation.

| Source field | Proposed application field | Mapping rule |
|---|---|---|
| Clientes.IdCliente | customer_id | Preserve the source identifier. |
| Clientes.Nombre | name | Preserve the customer name. Report missing or blank names. |
| Clientes.CIF | tax_id | Preserve as text when supplied. |
| Clientes.Telefono | phone | Preserve as text, including prefixes and leading zeros. |
| Clientes.Email | email | Preserve when supplied. |

Tax ID, phone and email are nullable in the inspected source schema.
Missing optional values must not cause an otherwise valid customer
to be rejected.

Contact details are not routing inputs. Include them in application
outputs only where a defined feature requires them.

### Customer references

Each order references a customer through `Pedidos.IdCliente`.

Import validation must report:

- Missing customer identifiers.
- Duplicate customer identifiers.
- Orders referencing customers absent from the imported customer dataset.

Do not generate replacement customers or silently discard orders
with unresolved references.

### Validation examples

| Case | Expected outcome |
|---|---|
| Customer 10 exists and an order references customer 10 | Accept the customer reference. |
| An order references customer 99, absent from the customer dataset | Report the unresolved reference. |
| Two customer records share identifier 10 | Report a duplicate identifier. Do not silently overwrite either record. |
| A customer has no phone or email | Accept if the required fields are valid. |
| A phone number starts with a plus sign or zero | Preserve its text representation. |

These examples define expected behaviour. They are not evidence
that an importer has been implemented or tested.

## Product mapping

| Source field | Proposed application field | Mapping rule |
|---|---|---|
| IdProducto | product_id | Preserve the source identifier. |
| Nombre | name | Preserve the product name. |
| PrecioVenta | sale_price | Preserve decimal precision. |
| TiempoFabricacionMedioDias | manufacturing_days | Preserve the value in days. |
| CaducidadDias | shelf_life_days | Preserve the value in days. |

The SQL Server story script also declares
`TiempoTransporteMedioDias`. This field is absent from the other two
inspected product definitions.

Its meaning and provenance require clarification before use. It must
not be treated as observed delivery history or a supervised-learning
target merely because it exists in the schema.

## Destination mapping

| Source field | Proposed application field | Mapping rule |
|---|---|---|
| IdDestino | destination_id | Preserve the source identifier. |
| Direccion, Ciudad, IdProvincia | name | A readable label, `"<Direccion>, <Ciudad> (<Provincia>)"`, with the province name from `Provincias`; the original fields stay in the source data. |
| Latitud | latitude | Preserve a valid latitude when available. |
| Longitud | longitude | Preserve a valid longitude when available. |
| Coordenadas | Coordinate extraction | Use a source-specific conversion if separate latitude and longitude values are unavailable. |

The inspected destination tables do not declare a distance-from-Mataró
field. Do not invent a source mapping for `km_from_mataro`.

## Coordinate differences

- The SQL Server scripts declare `Coordenadas` as `geography`.
- The MySQL dump declares it as `POINT` with SRID 4326.
- Both sources allow null values in the separate `Latitud` and
  `Longitud` columns.

Verified on 2026-12-03: in SQL Server, `Coordenadas.Lat` and
`Coordenadas.Long` equal `Latitud` and `Longitud` for all 1,500
destinations, with SRID 4326. The MySQL dump writes each point as
`POINT(longitude latitude)` with `axis-order=long-lat`. No destination has
null coordinates.

For other sources, before implementing conversion, verify coordinate order, spatial
reference and consistency with any separately supplied coordinates.

Missing or conflicting coordinates must produce an explicit validation
finding. They must not be silently replaced with fabricated values.

## Mapping example

The following synthetic example defines the expected conversion of
two order lines. It does not represent actual customer data.

### Source records

Assume order `100` and product `25` exist.

| IdPedido | NumeroLinea | IdProducto | Cantidad |
|---|---|---|---|
| 100 | 1 | 25 | 20 |
| 100 | 2 | 25 | 30 |

### Expected application records

This example proposes string identifiers and an integer line number.
The final representation must be agreed in the shared contracts.

| order_id | line_number | product_id | quantity |
|---|---|---|---|
| "100" | 1 | "25" | 20 |
| "100" | 2 | "25" | 30 |

### Reconciliation

| Check | Source | Expected output |
|---|---|---|
| Order line count | 2 | 2 |
| Distinct order identifiers | 1 | 1 |
| Distinct product identifiers | 1 | 1 |
| Total quantity | 50 | 50 |
| Distinct order-line keys | 2 | 2 |

The repeated product does not make the second line a duplicate.
The line numbers distinguish the records.

This is a manually checked mapping example. It does not demonstrate
that an implemented importer produces the expected output.