"""Test helper: scenario sequences (migration 0006) put back as they were, so tests do not use up numbers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text

from app.db.session import get_engine

SEQUENCES = ("SeqEscenariosGenerados", "SeqEscenariosImportados")


@contextmanager
def sequences_restored() -> Iterator[None]:
    with get_engine().connect() as connection:
        before = {name: connection.execute(text(
            "SELECT ISNULL(CONVERT(int, last_used_value) + 1, CONVERT(int, current_value)) FROM sys.sequences "
            "WHERE name = :name"), {"name": name}).scalar_one() for name in SEQUENCES}
    try:
        yield
    finally:
        with get_engine().begin() as connection:
            for name, next_value in before.items():
                connection.execute(text(f"ALTER SEQUENCE {name} RESTART WITH {int(next_value)}"))
