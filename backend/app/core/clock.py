"""The time of Mataró, the company's depot: the clock of the whole application.

Europe/Madrid, with the change to summer time (last Sunday of March, 02:00 -> 03:00) and back to winter time
(last Sunday of October, 03:00 -> 02:00) taken from the IANA time zone database (the tzdata package), never
from the clock of the machine or of the SQL Server container (which runs in UTC).

The API exchanges naive ISO date-times (2026-11-14T08:00:00) that are Mataró local times, as the Python core
uses them; every timestamp the application stores is taken from here.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

MATARO = ZoneInfo("Europe/Madrid")


def now_mataro() -> datetime:
    """The current local time in Mataró, to the second, without time zone (as stored and exchanged)."""
    return datetime.now(MATARO).replace(microsecond=0, tzinfo=None)


def utc_offset_label(moment: datetime | None = None) -> str:
    """CET in winter, CEST in summer, for the given local time or now."""
    aware = (moment.replace(tzinfo=MATARO) if moment is not None else datetime.now(MATARO))
    return aware.tzname() or ""
