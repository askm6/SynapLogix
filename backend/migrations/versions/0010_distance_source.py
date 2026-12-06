"""Store the source of distances for new optimization results."""

from alembic import op
from sqlalchemy import Column, UnicodeText

revision = "0010_distance_source"
down_revision = "0009_scenario_totals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "Ejecuciones",
        Column("OrigenDistancias", UnicodeText(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("Ejecuciones", "OrigenDistancias")
