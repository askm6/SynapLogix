# Documentation

This folder will hold the project documentation: the P1 project report, the architecture and data model diagrams, and the user manual.

**Delivery area: all of mainland Spain.** Andorra and Portugal are not served. The P1 brief included them; that change is explained in the main [README](../README.md), and the documentation in this folder follows the new scope.

Until the report is updated, the current figures are in the root [README](../README.md): the delivery area is now mainland Spain only (Portugal and Andorra are out of scope), so the results of sections 7.3 to 7.5 of the report come from an earlier run.

The frontend documentation, including the API contract the backend has to implement, is in [frontend/README.md](../frontend/README.md).

## Contents

| Document | Content |
|----------|---------|
| [requirements.md](requirements.md) | Project requirements and acceptance criteria |
| [decisions.md](decisions.md) | Scope and business-rule decisions (DEC-01 to DEC-10) |
| [data/schema-mapping.md](data/schema-mapping.md) | Mapping of the class database to the application model |
| [diagrams/](diagrams/) | Figures 2 and 3 of the report, updated: Graphviz sources (`.dot`), SVG and PNG |
| [../database/README.md](../database/README.md) | The database: BDIADelivery on SQL Server 2022, its tables, sources and verification |

## Diagrams

The database is the class database **BDIADelivery on SQL Server 2022** (decision DEC-10), which replaces the PostgreSQL database of the P1 report. Figures 2 and 3 reflect it:

![Figure 2. Architecture](diagrams/fig2-arquitectura.png)

![Figure 3. Entity-relationship model](diagrams/fig3-entidad-relacion.png)

To regenerate them after editing a `.dot` file:

```bash
cd frontend
npm install --no-save @viz-js/viz
node ../docs/diagrams/render.mjs
```

## Creators

Creators: Adam Serroukh Kharchich, Marvin Esteban Gonzales & Maxime Pol Marcet
