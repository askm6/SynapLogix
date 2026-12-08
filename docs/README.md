# Documentation

This folder holds the project documentation: requirements, decisions, the mapping of the class database and the architecture and data model diagrams. The P1 project report and its user manual are kept outside the repository.

**Delivery area: all of mainland Spain.** Andorra and Portugal are not served. The P1 brief included them; that change is explained in the main [README](../README.md), and the documentation in this folder and the report follow the new scope.

The frontend documentation, including the API contract the backend has to implement, is in [frontend/README.md](../frontend/README.md).

## Contents

| Document | Content |
|----------|---------|
| [requirements.md](requirements.md) | Project requirements and acceptance criteria |
| [decisions.md](decisions.md) | Scope and business-rule decisions (DEC-01 to DEC-13) |
| [road-distances.md](road-distances.md) | Optional OSRM road distances: providers, local graphs and their resource budget |
| [render.md](render.md) | The public demo on Render: image, settings, database copy and the limit on pending optimizations |
| [data/schema-mapping.md](data/schema-mapping.md) | Mapping of the class database to the application model |
| [diagrams/](diagrams/) | Figures 1 to 4 of the report: Graphviz sources (`.dot`), the scalability chart drawn from `backend/benchmark_results.json`, SVG and PNG |
| [../database/README.md](../database/README.md) | The database: BDIADelivery on SQL Server 2022, its tables, sources and verification |

## Diagrams

The figures of the report, as the application stands: its use cases, its architecture, the class database **BDIADelivery on SQL Server 2022** (decision DEC-10, which replaced the PostgreSQL database first planned) and the scalability of the optimizer.

![Figure 1. Use cases](diagrams/fig1-use-cases.png)

![Figure 2. Architecture](diagrams/fig2-architecture.png)

![Figure 3. Entity-relationship model](diagrams/fig3-entity-relationship.png)

![Figure 4. Scalability](diagrams/fig4-scalability.png)

To regenerate them after editing a `.dot` file or running `backend/benchmark.py`:

```bash
cd frontend
npm install --no-save @viz-js/viz
node ../docs/diagrams/render.mjs
```

## Creators

Creators: Adam Serroukh Kharchich, Marvin Esteban Gonzales & Maxime Pol Marcet
