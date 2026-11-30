"""Time helpers. The business runs on Helsinki time."""

from datetime import UTC, date, datetime, time, timedelta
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


def working_days(start: date, count: int) -> list[date]:
    """The next `count` weekdays starting from `start` (Saturdays and Sundays skipped)."""
    days, day = [], start
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


def short_date(day: date) -> str:
    """E.g. 'ti 1.12.' for slots and lists."""
    return f"{WEEKDAYS_FI[day.weekday()][:2]} {day.day}.{day.month}."


def helsinki_today() -> date:
    # The server may run in UTC; between 00:00 and 02:00/03:00 Helsinki time the UTC date
    # is still yesterday, so "today" must be computed in Helsinki time.
    return datetime.now(HELSINKI).date()


def finnish_date(day: date) -> str:
    """E.g. 'maanantai 30.11.2026'."""
    return f"{WEEKDAYS_FI[day.weekday()]} {day.day}.{day.month}.{day.year}"


def finnish_time(moment: time) -> str:
    """A schedule time the Finnish way, e.g. '9.05'."""
    return f"{moment.hour}.{moment.minute:02d}"


def helsinki_clock(moment: datetime) -> str:
    """A stored UTC moment as Helsinki clock time, e.g. '9.05'."""
    # SQLite returns timestamps without a time zone even when stored as UTC.
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return finnish_time(moment.astimezone(HELSINKI).time())
