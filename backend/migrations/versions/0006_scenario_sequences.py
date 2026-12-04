"""Scenario identifiers that are never reused: one sequence per kind of scenario.

Generated scenarios are GEN0001, GEN0002, ... and imported ones IMP0001, IMP0002, ...; until now the next
number was the highest existing one plus one, so deleting GEN0003 and generating again gave GEN0003 again,
and the interface, which caches orders by scenario, could show the deleted scenario's orders for the new one.
Each kind now takes its numbers from a SEQUENCE, which never goes back (as the identities of runs and fleets).

Revision ID: 0006_scenario_sequences
Revises: 0005_imports
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0006_scenario_sequences"
down_revision: str | Sequence[str] | None = "0005_imports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEQUENCES = {"SeqEscenariosGenerados": "GEN", "SeqEscenariosImportados": "IMP"}


def upgrade() -> None:
    for name, prefix in SEQUENCES.items():
        # Start after the highest number in use, so existing scenarios keep theirs.
        op.execute(
            f"DECLARE @next int = 1 + ISNULL((SELECT MAX(TRY_CAST(SUBSTRING(IdEscenario, 4, 16) AS int)) "
            f"FROM Escenarios WHERE IdEscenario LIKE '{prefix}%'), 0); "
            f"DECLARE @sql nvarchar(200) = N'CREATE SEQUENCE {name} AS int START WITH ' + CAST(@next AS nvarchar(12)) "
            f"+ N' INCREMENT BY 1 NO CACHE'; EXEC sp_executesql @sql"
        )


def downgrade() -> None:
    for name in SEQUENCES:
        op.execute(f"DROP SEQUENCE {name}")
