# SynapLogix

**Intelligent routes. Smarter Logistics.**

Delivery planning and route optimization platform for perishable goods.

SynapLogix is being developed for IA DELIVERY SL, a manufacturer of short-shelf-life food products based in Mataró (Barcelona). The company currently outsources its deliveries and wants to bring them in-house with the smallest possible fleet of its own trucks. SynapLogix calculates the minimum number of trucks needed to serve every order across mainland Spain, and guarantees that each order arrives before its most perishable product expires.

**Delivery area: all of mainland Spain.** Andorra and Portugal are not served.

> **Scope change.** The project brief includes deliveries to Portugal and Andorra. The team has decided not to deliver there, so the 18 destinations in Portugal and the one in Andorra (formerly D048-D066) were removed from `data/destinations.csv`. Every result below uses the 47 destinations in mainland Spain.

## The problem

From a technical point of view, this is a capacitated vehicle routing problem with time windows (CVRPTW):

- a single depot in Mataró, where every route starts and ends;
- a homogeneous fleet with the same capacity (in product units), average speed and cost per km for every truck;
- orders that cannot be split between trucks;
- a delivery deadline for each order.

The objective is hierarchical. First minimize the number of trucks, then the total distance (and therefore the cost), and finally the total delivery time.

Each order's dates follow the rules of the project brief. Production starts the day after the order is received.

| Concept | Rule |
|---------|------|
| Expiry date of each line | order date + manufacturing days + shelf-life days |
| Expiry date of the order | the earliest expiry date among its lines |
| Ready date of the order | order date + 1 + the longest manufacturing time among its lines |

A truck leaves Mataró at 08:00 on the latest ready date among the orders it carries. Each order must arrive by 23:59 on its expiry date.

## Current status

The calculation core is implemented in Python and covered by unit tests:

- **Data model and date rules.** Ready date and expiry date of every order.
- **Data loading and validation.** A reproducible synthetic scenario generator with a fixed seed.
- **Distances.** Estimated road distances between the 48 points (Mataró and 47 destinations in mainland Spain), computed as the Haversine distance × 1.25. This is the documented fallback for when the OSRM routing service is not available.
- **Clarke-Wright savings algorithm.** Used as the reference solution.
- **Simulated annealing.** An in-house metaheuristic that improves the reference solution with relocate, swap and 2-opt moves.
- **Validation and indicators.** An independent validator that checks capacity, expiry and single assignment of every order, a lower bound on the number of trucks, and KPIs: trucks, km, cost, hours, load factor and expiry margin.

The web interface (React, TypeScript and Leaflet) is in `frontend/`. Until the API exists it runs on its own with mock data and an in-browser port of the calculation core; see [frontend/README.md](frontend/README.md).

Not yet implemented: the REST API (FastAPI), the database (PostgreSQL), the OSRM routing engine, the OR-Tools solver and the Docker Compose setup.

## Repository structure

```
backend/
  synaplogix/
    models.py            entities and date rules
    data.py              data loading, input validation and scenario generator
    routing.py           distances, Clarke-Wright, simulated annealing, validator and KPIs
  tests/
    test_core.py         unit tests PU-01 to PU-09 and the metaheuristic test
  benchmark.py           scenarios S1-S3 and scalability test (writes benchmark_results.json)
  benchmark_results.json results of the latest benchmark run
  measure_coverage.py    line coverage of the calculation core
  app/                   REST API (planned): api, core, optim and db packages
data/
  destinations.csv       Mataró (D000) and the 47 destinations in mainland Spain (D001-D047) with GPS coordinates
docs/                    project documentation (planned)
frontend/                web interface: React, TypeScript, Vite and Leaflet (see frontend/README.md)
```

The calculation core currently lives in `backend/synaplogix`. When the REST API is integrated, it will move to `backend/app/core` and `backend/app/optim`.

## Getting started

You need Python 3.11 or later.

```bash
cd backend
pip install -r requirements.txt
python -m pytest -q          # unit tests
python measure_coverage.py   # line coverage of the calculation core
python benchmark.py          # scenarios S1-S3 and scalability (about 4 minutes)
```

## Input data

All files use a semicolon as the field separator and a dot as the decimal separator.

| File | Header |
|------|--------|
| `products.csv` | `product_id;name;sale_price;manufacturing_days;shelf_life_days` |
| `destinations.csv` | `destination_id;name;latitude;longitude` |
| `orders.csv` | `order_id;order_date;customer_id;destination_id` |
| `order_lines.csv` | `order_id;product_id;quantity` |

## Results

These results use a test fleet of 60,000 units per truck, 70 km/h and €1.10 per km, with no driving-time limit and estimated distances.

| Scenario | Orders | Clarke-Wright | Simulated annealing | Lower bound |
|----------|-------:|--------------:|--------------------:|------------:|
| S1       |     50 |     24 trucks |           21 trucks |          19 |
| S2       |    200 |     95 trucks |           85 trucks |          76 |
| S3       |    500 |    236 trucks |          214 trucks |         199 |

No solution violates the capacity or expiry constraints. Some orders cannot reach their destination before expiring, even on a direct route, so they are reported as infeasible and excluded from the plan. This affects 2 orders in S1, 16 in S2 and 26 in S3. These figures come from `backend/benchmark_results.json` with the 47 destinations in mainland Spain, so they differ from section 7.3 of the project report, which included Portugal and Andorra.

## Creators

Creators: Adam Serroukh Kharchich, Marvin Esteban Gonzales & Maxime Pol Marcet
