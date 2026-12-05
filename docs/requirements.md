# Project scope and acceptance criteria

## Purpose

Define the delivery-planning requirements for SynapLogix and how each
requirement will be verified.

The implementation and the project report describe the current prototype.
Requirements must still be checked against the assignment and recorded
teacher clarifications.

## Initial working scope

The agreed geographic scope is Spain. The current prototype supports
deliveries within mainland Spain.

The integrated workflow allows a user to:

1. Import a small delivery dataset.
2. Validate products, destinations, orders and order lines.
3. Configure the fleet.
4. Generate a delivery plan.
5. Validate the resulting routes independently.
6. Inspect and export the results.

The prototype works with synthetic scenarios and with the class database
BDIADelivery on SQL Server 2022 (decision DEC-10).

## Requirements review

The following entries are proposed acceptance criteria.
They must be checked against the assignment before being marked confirmed.

| ID | Requirement | Acceptance criterion | Status |
|---|---|---|---|
| REQ-01 | Preserve imported order lines. | Repeated products on distinct lines retain their identity and quantities. | Pending confirmation |
| REQ-02 | Reject invalid input clearly. | Invalid records identify the affected field and reason. | Pending confirmation |
| REQ-03 | Respect vehicle capacity. | No accepted route exceeds the configured capacity. | Pending confirmation |
| REQ-04 | Respect order availability and expiry. | Each delivery meets the agreed date and time boundaries. | Pending confirmation |
| REQ-05 | Account for every order. | Each order is assigned exactly once or explicitly reported as unserved with a reason. | Pending confirmation |
| REQ-06 | Validate solutions independently. | Deliberately invalid routes are rejected even when the optimizer reports success. | Pending confirmation |
| REQ-07 | Present consistent results. | Route details and exported data refer to the same run and agree on values and units. | Pending confirmation |
| REQ-08 | Accept the destination information allowed by the assignment. | A destination supplied with its distance from Mataró instead of GPS coordinates has an explicitly defined processing path; missing coordinates are not silently invented. | Input alternatives verified; handling pending |

## Decisions requiring confirmation

- Whether delivery coverage must extend beyond the mainland destinations
  currently supported by the prototype.
- Manufacturing, availability and expiry calculations.
- Whether one vehicle may perform multiple trips.
- Priority between vehicle count, distance and delivery time.
- Required learning component and its evaluation.
- Whether OSRM, OR-Tools, Docker or deployment are mandatory.

For each decision, record the source, agreed interpretation and date
in `docs/decisions.md`.

## Acceptance examples

These examples define expected behaviour. They do not claim that the
current implementation has passed the checks.

### AC-01 — Valid delivery

**Given**
- One order containing 60 product units.
- One vehicle with a capacity of 100 units.
- The order is available before departure.
- The planned arrival is strictly before the delivery deadline.

**When**
The system generates and validates a delivery plan.

**Then**
- The order is assigned to exactly one vehicle.
- Vehicle capacity is not exceeded.
- The delivery meets the availability and expiry constraints.
- The independent validator accepts the solution.
- Displayed and exported results identify the same order and run.

**Related requirements:** REQ-03, REQ-04, REQ-05, REQ-06, REQ-07.

### AC-02 — Order exceeds vehicle capacity

**Given**
- One order containing 120 product units.
- A homogeneous fleet with a capacity of 100 units per vehicle.
- All input fields and references are valid.
- An order cannot be split between vehicles.

**When**
The system evaluates whether the order can be served.

**Then**
- The order is reported as infeasible because it exceeds vehicle capacity.
- It is not split, silently discarded or presented as delivered.
- The result identifies the order and explains the reason.

**Related requirements:** REQ-03, REQ-05.

### AC-03 — Unknown product reference

**Given**
- An order line references product `P999`.
- The supplied product catalogue does not contain `P999`.

**When**
The dataset is validated.

**Then**
- Validation reports the affected order line and product reference.
- The error explains that the product does not exist in the catalogue.
- The invalid dataset is not passed to the optimizer.
- No successful delivery plan is presented for that invalid input.

**Related requirement:** REQ-02.

### AC-04 — Repeated product on distinct order lines

**Given**
- Product `P001` exists in the catalogue.
- Order `O001` contains these two distinct lines:

| Order ID | Line number | Product ID | Quantity |
|---|---|---|---|
| O001 | 1 | P001 | 20 |
| O001 | 2 | P001 | 30 |

**When**
The dataset is imported and the order is retrieved.

**Then**
- Both lines are preserved with their original identifiers and quantities.
- The total order quantity is 50 units.
- Neither line is rejected merely because the product appears twice.
- Neither line silently overwrites the other.

**Related requirement:** REQ-01.

**Basis:** the provisional v2 source identifies order lines by
`IdPedido` and `NumeroLinea`. This mapping must be rechecked when the
corrected source is supplied.

### AC-05 — Destination supplied without GPS coordinates

**Given**
- Destination `D_TEST` has a valid identifier and name.
- Its distance from Mataró is 50 km.
- No GPS coordinates are supplied.
- This input alternative is permitted by the assignment.

**When**
The destination is processed for delivery planning.

**Then**
- The supplied distance is preserved.
- GPS coordinates and distances between destinations are not invented.
- Any operation requiring unavailable geographic information identifies
  the missing information clearly.
- The system follows the agreed handling policy for distance-only inputs.

**Related requirement:** REQ-08.

**Source:** P1 Enunciado (the brief), sections “Supuestos a tener en cuenta”
(assumptions to take into account), “Información de entrada” (input
information) and “Destinos de reparto” (delivery destinations).

**Status:** partially specified. Full acceptance remains pending until
the handling policy is agreed. Rejecting all distance-only inputs does
not demonstrate compliance with the assignment.

## Requirement traceability

Assignment references refer to P1 Enunciado, available in Classroom
under Act 1. Proposed engineering requirements are identified separately
from explicit assignment rules.

| Requirement | Source or rationale | Acceptance example | Remaining work |
|---|---|---|---|
| REQ-01 | Provisional v2 source: order lines identified by `IdPedido` and `NumeroLinea`. | AC-04 | Implemented in the API and the import screen (2026-12-04): lines are identified by order and line number, and AC-04 is covered by tests on both sides. Recheck the mapping against the corrected source. |
| REQ-02 | Proposed engineering requirement: detect invalid data before optimization. | AC-03 | Agree validation and import failure behaviour. |
| REQ-03 | Assignment: fleet assumptions specify a predefined vehicle capacity. | AC-01, AC-02 | Verify implementation against the examples. |
| REQ-04 | Assignment: delivery must precede expiry; manufacturing starts the day after receipt. | AC-01 | Clarify availability and exact time boundaries; add boundary cases. |
| REQ-05 | Assignment: each order is delivered using one vehicle. Explicit reporting of unserved orders is a proposed engineering requirement. | AC-01, AC-02 | Add missing-order and duplicate-assignment checks. |
| REQ-06 | Proposed engineering requirement: check solutions independently of the optimizer. | AC-01 | Add a deliberately invalid solution to verify rejection. |
| REQ-07 | Proposed engineering requirement: keep displayed and exported results consistent. | AC-01 | Compare individual fields and units during integration testing. |
| REQ-08 | Assignment: destinations may provide distance from Mataró or GPS coordinates. | AC-05 | Agree the distance-only handling policy. Until then, imports require coordinates, and a run that reaches a destination without them fails naming it, without inventing distances. |

These examples define acceptance expectations. They do not constitute
evidence that the implementation has passed them.