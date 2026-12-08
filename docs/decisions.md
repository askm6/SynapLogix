# Project decisions

## Purpose

Record scope and business-rule decisions that affect requirements,
implementation and acceptance tests.

An existing implementation is evidence of current behaviour, not proof
that a requirement has been confirmed.

## Decision register

| ID | Topic | Current finding | Status |
|---|---|---|---|
| DEC-01 | Delivery area | The agreed scope is Spain. The current prototype covers mainland Spain. | Country scope confirmed |
| DEC-02 | Order availability | Manufacturing starts the day after receipt. The prototype's exact availability calculation requires clarification. | Partially verified |
| DEC-03 | Order expiry | The assignment defines line expiry as order date + manufacturing time + shelf-life days; order expiry is the earliest line expiry. Applied to the class database, every order expires before it is ready; the literal rule is kept. | Formula confirmed (literal, also for the class data); time boundary pending |
| DEC-04 | Time boundaries | Departure at 08:00 and expiry at 23:59 are prototype assumptions. | Clarification required |
| DEC-05 | Vehicle reuse | The prototype counts routes as trucks. Whether a truck may perform multiple trips remains unresolved. | Clarification required |
| DEC-06 | Optimization objective | Fleet minimization is stated in the assignment; the full ordering of objectives is not explicit. | Partially verified |
| DEC-07 | Learning component | An AI prototype is required, but the reviewed assignment does not specify a mandatory learning model. | Supplementary instructions to be checked |
| DEC-08 | Required technologies | The reviewed assignment does not explicitly require OSRM, OR-Tools, Docker or deployment. | Supplementary instructions to be checked |
| DEC-09 | Destinations without GPS coordinates | The assignment permits GPS coordinates or distance from Mataró; the frontend currently requires coordinates. | Input alternatives verified; handling pending |
| DEC-10 | Database engine | The class database BDIADelivery on SQL Server 2022 replaces the PostgreSQL database planned in the P1 report. | Confirmed |
| DEC-11 | Clock of the application | All times are Mataró local times (Europe/Madrid, CET/CEST), and plans are made from the current time. | Confirmed |
| DEC-12 | Costs | The cost of a run is the diesel its trucks burn at the price in Mataró; sales and profit come from the orders served. | Confirmed |
| DEC-13 | Distances | Runs use Haversine × 1.25 by default; OSRM road distances are optional and every run records its provider. | Confirmed |

## Recording a confirmed decision

For each confirmed decision, add:

- **Decision ID:**
- **Source:** assignment section or dated teacher clarification.
- **Agreed interpretation:**
- **Acceptance example:**
- **Affected requirements:**
- **Affected implementation and documentation:**
- **Confirmation date:**

If sources conflict, describe the conflict and keep the decision pending
until it is resolved.

## Development while decisions are pending

Use small synthetic datasets and explicitly documented assumptions.

Work that does not depend on an unresolved rule may continue. Do not mark
a requirement as satisfied solely because the prototype implements it.

## Assignment review

Source: P1 Enunciado, available in Classroom under Act 1.
Review date: 2026-12-02.

### DEC-01 — Geographic coverage

The agreed project scope is Spain. This replaces the geographic scope
defined in the original assignment.

The current prototype supports deliveries within mainland Spain.

### DEC-03 — Order expiry

The assignment explicitly defines each product's expiry date as:

`order date + manufacturing time + shelf-life days`

The order expiry is the earliest expiry date among its product lines.

Status: formula verified in the written assignment.
Exact time-of-day boundaries remain unresolved.

**Finding on the class database (2026-12-03).** Applied literally, the formula makes all 133 class orders
infeasible (`would_expire`). Each order has 133 lines of random products, so it always contains a product
with 15 manufacturing days (ready on day 1 + 15 = 16) and a product whose manufacturing plus shelf-life days
is 8 to 12: the order expires on day 8 to 12, before it is ready. The optimizer reports this correctly
(0 trucks, 133 infeasible orders). With 30 more shelf-life days per product every order can be served
(14 trucks, the lower bound, with OR-Tools).

**Decision (2026-12-03): keep the literal rule.** The expiry is not counted from the day the whole order is
ready. On the class database the expected result is therefore 0 trucks and 133 infeasible orders, each
reported as `would_expire` (ERR-05); feasible plans come from scenarios whose products allow it.

### DEC-04 — Time boundaries

The assignment states that manufacturing begins the day after an order
is received. It does not specify departure at 08:00 or expiry at 23:59.

These times are prototype assumptions, not confirmed assignment rules.
The availability calculation and treatment of an arrival exactly at
expiry must be clarified.

Status: clarification required.

### DEC-06 — Optimization objective

The assignment asks for the smallest possible owned fleet and delivery
in the shortest possible time while respecting expiry.

It does not explicitly establish the complete lexicographic ordering
used by the prototype between vehicle count, distance and delivery time.

Status: fleet minimization verified; objective ordering requires clarification.

### DEC-07 and DEC-08 — Learning and technologies

The assignment requires an AI prototype but does not name a mandatory
machine-learning model or explicitly require OSRM, OR-Tools, Docker
or deployment.

Additional classroom instructions may specify these requirements.
Their absence from this document does not establish that they are optional.

Status: check supplementary instructions before deciding.

### DEC-09 — Destinations without GPS coordinates

The assignment permits a destination to provide either GPS coordinates
or its distance from Mataró.

The current frontend requires coordinates. Distance from the depot alone
does not determine the distances between destinations or their map positions.

The team must define how distance-only inputs will be handled and clarify
any restriction with the teacher. Coordinates and inter-destination
distances must not be silently invented.

Status: accepted input alternatives verified; implementation approach pending.

### DEC-10 — Database engine

- **Decision ID:** DEC-10
- **Source:** team decision, 2026-12-03, based on the class database
  BDIADelivery supplied as a SQL Server backup, a MySQL dump and the
  creation scripts.
- **Agreed interpretation:** the application database is BDIADelivery on
  SQL Server 2022, restored from `BDIADelivery_SQLServer.bak` and run with
  Docker Compose. It replaces the PostgreSQL database and the data model first
  planned in section 4.4 of the P1 report, which now describes BDIADelivery. The class tables keep their names
  and columns; the API translates them to the contract of the frontend
  (docs/data/schema-mapping.md), and the tables the application adds go
  through Alembic migrations.
- **Acceptance example:** `backend/scripts/verify_class_db.py` reports 47
  provinces, 500 customers, 1,500 destinations, 10,000 products, 133 orders
  and 17,689 order lines, every constraint enabled and trusted, no orphan
  rows, and every row identical to the MySQL dump.
- **Affected requirements:** data storage and import (CU-01, RF-01 to RF-04).
- **Affected implementation and documentation:** `docker-compose.yml`,
  `backend/app`, `backend/migrations`, `backend/scripts`, `database/README.md`,
  `docs/data/schema-mapping.md`, `docs/diagrams` (figures 2 and 3), README, the P1 report.
- **Confirmation date:** 2026-12-03.

### DEC-11 — Clock of the application

- **Decision ID:** DEC-11
- **Source:** team request, 2026-12-04.
- **Agreed interpretation:** the whole application runs on the current time of Mataró, the depot:
  Europe/Madrid, with the changes to summer time (CEST, last Sunday of March) and back to winter time
  (CET, last Sunday of October) from the IANA time zone database (`tzdata`), never from the clock of the
  computer or of the database container. Every stored timestamp is Mataró local time; generated scenarios
  are dated today and yesterday; a run plans from the moment it is requested: a truck leaves at 08:00 on the
  latest ready date of its orders (DEC-04) and never before that moment, so orders that can no longer arrive
  before their expiry are reported as infeasible (`would_expire`). The interface shows the live time of
  Mataró. The calculation core keeps planning on dates alone when no current time is given, so the results
  of the P1 report stay reproducible.
- **Acceptance example:** a run requested at 12:30 on 4 December 2026 has no departure before
  2026-12-04T12:30, and an order whose expiry date is 1 December is reported as `would_expire`.
- **Affected implementation:** `backend/app/core/clock.py`, `backend/synaplogix/models.py`
  (`earliest_departure`), `backend/app/optim/runs.py`, `frontend/src/lib/clock.ts`, the mock service, and
  migration `0008_mataro_time_defaults` (the dates SQL Server fills in are Mataró time too).
- **Confirmation date:** 2026-12-04.

### DEC-12 — Costs, sales and profit

- **Decision ID:** DEC-12
- **Source:** team request, 2026-12-04.
- **Agreed interpretation:** the cost of the fleet is its fuel. Every truck burns the same diesel per
  100 km (32 L/100 km by default: the average of a refrigerated articulated truck in long-haul transport,
  cooling unit included), at the average price of diesel (Gasóleo A) at the stations of Mataró, where the
  trucks refuel, read from the official service of the Ministry for the Ecological Transition (Geoportal de
  Gasolineras, `energia.serviciosmin.gob.es`). A run keeps the price of the moment it starts. Its sales are those of the orders it serves
  (quantity × sale price of each line), its profit the sales minus the diesel, and its lost sales those of the
  orders no truck can serve. When the Ministry's service is unavailable, the last saved prices are used,
  marked as such; before any reading, a reference price (1.45 EUR/L).
- **Acceptance example:** a run of 8,866.6 km at 32 L/100 km burns 2,837.3 L; at 1.45 EUR/L it costs
  4,114.08 EUR, and its profit is its sales minus that cost.
- **Affected implementation:** migration `0007_fuel_costs`, `backend/app/services/fuel_prices.py`,
  `backend/app/api/fuel.py`, `backend/app/optim/runs.py`, the Fleet, Home, Results and Compare screens, the
  CSV exports and the mock solver.
- **Confirmation date:** 2026-12-04.

### DEC-13 — Distances between points

- **Decision ID:** DEC-13
- **Source:** team review, 2026-12-08.
- **Agreed interpretation:** the default distance between two points is the great-circle (Haversine)
  distance × 1.25, an estimate of the extra length of the road. It needs no external service and covers
  every mainland destination. Road distances from OSRM (car profile) are an option per run
  (`"distance_provider": "osrm"`). They are not the default because a graph for all of mainland Spain needs
  about 25 GiB of disk and 12 GiB of Docker memory to prepare, which a usual laptop or the free Render plan
  does not have, and the small Catalonia graph accepts only 25 points. A run never switches provider after a
  failure, and it stores the provider that produced its kilometres (`distance_source`), shown in the results
  and the CSV export. Neither provider validates truck height, weight or access restrictions.
- **Acceptance example:** a run requested without `distance_provider` is computed with Haversine × 1.25 and
  its result reports the message `approximate_distances`; the same run with `"osrm"` and no OSRM service
  configured answers `503` instead of falling back.
- **Affected implementation:** `backend/app/optim/distances.py`, `backend/app/optim/osrm_distances.py`,
  `backend/app/api/optimize.py`, the Optimization and Results screens, [road-distances.md](road-distances.md).
- **Confirmation date:** 2026-12-08.
