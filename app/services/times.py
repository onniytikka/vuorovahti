"""Time helpers. The business runs on Helsinki time."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

HELSINKI = ZoneInfo("Europe/Helsinki")

WEEKDAYS_FI = [
    "maanantai",
    "tiistai",
    "keskiviikko",
    "torstai",
    "perjantai",
    "lauantai",
    "sunnuntai",
]


def helsinki_today() -> date:
    # The server may run in UTC; between 00:00 and 02:00/03:00 Helsinki time the UTC date
    # is still yesterday, so "today" must be computed in Helsinki time.
    return datetime.now(HELSINKI).date()


def finnish_date(day: date) -> str:
    """E.g. 'maanantai 30.11.2026'."""
    return f"{WEEKDAYS_FI[day.weekday()]} {day.day}.{day.month}.{day.year}"


def helsinki_clock(moment: datetime) -> str:
    """A stored UTC moment as Helsinki clock time, e.g. '9.05'."""
    # SQLite returns timestamps without a time zone even when stored as UTC.
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    local = moment.astimezone(HELSINKI)
    return f"{local.hour}.{local.minute:02d}"
