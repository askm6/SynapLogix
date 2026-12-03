# Project Decisions

## Purpose

Record scope and business-rule decisions that affect requirements,
implementation and acceptance tests.

An existing implementation is evidence of current behaviour, not proof
that a requirement has been confirmed.

## Decision Register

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

## Recording a Confirmed Decision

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

## Development While Decisions Are Pending

Use small synthetic datasets and explicitly documented assumptions.

Work that does not depend on an unresolved rule may continue. Do not mark
a requirement as satisfied solely because the prototype implements it.

## Assignment Review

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
  Docker Compose. It replaces the PostgreSQL database and the data model of
  section 4.4 planned in the P1 report. The class tables keep their names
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
  `docs/data/schema-mapping.md`, `docs/diagrams` (figures 2 and 3), README.
- **Confirmation date:** 2026-12-03.
