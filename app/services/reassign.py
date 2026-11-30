"""Giving an uncovered visit to a substitute, and the message that tells the customer."""

from datetime import UTC, date, datetime

from sqlalchemy import select

from app.extensions import db
from app.models import Cleaner, EventKind, Visit, VisitEvent, VisitStatus
from app.services.calls import flag_calls
from app.services.history import absent_cleaner, latest_by_visit
from app.services.schedule import visits_for_day
from app.services.substitutes import Suggestion, detour_minutes, load_day_context
from app.services.times import WEEKDAYS_FI, finnish_time


def reassign(visit: Visit, cleaner: Cleaner) -> Suggestion | None:
    """Gives `visit` to `cleaner` and logs it; returns the suggestion that was used.

    The ranking runs again here instead of trusting the page: the page may be stale, and
    the start time comes from the ranking, not from the form. Returns None, changing
    nothing, if the visit is no longer uncovered or `cleaner` is not eligible for it now.
    """
    if visit.status != VisitStatus.UNCOVERED:
        return None
    context = load_day_context(visit.day, visits_for_day(visit.day))
    chosen = next((s for s in context.rank(visit) if s.cleaner.id == cleaner.id), None)
    if chosen is None:
        return None

    moved = chosen.start != visit.start
    db.session.add(
        VisitEvent(
            visit=visit,
            kind=EventKind.REASSIGNED,
            from_cleaner=absent_cleaner(visit),
            to_cleaner=cleaner,
            old_start=visit.start if moved else None,
            extra_travel_min=detour_minutes(
                cleaner, visit, chosen.start, context.day_visits.get(cleaner.id, [])
            ),
        )
    )
    visit.cleaner = cleaner
    visit.start = chosen.start
    visit.status = VisitStatus.REASSIGNED
    flag_calls(visit.day)  # the substitute may have been someone else's only option
    db.session.commit()
    return chosen


def customer_message(visit: Visit, event: VisitEvent) -> str:
    """A ready Finnish text message for the customer about a reassigned visit.

    `event` is the visit's REASSIGNED log entry: who was away, who comes, the old start.
    """
    substitute = event.to_cleaner
    regular = event.from_cleaner.name.split()[0] if event.from_cleaner else None
    # Every Finnish weekday takes -na for "on <weekday>": maanantaina, tiistaina...
    when = f"{WEEKDAYS_FI[visit.day.weekday()]}na {visit.day.day}.{visit.day.month}."

    lines = ["Hei,", ""]
    if regular:
        lines.append(f"tavallinen siivoojanne {regular} on sairastunut.")
    else:
        lines.append("tavallinen siivoojanne on estynyt.")
    comes = f"Käyntinne {when} klo {finnish_time(visit.start)} hoitaa {substitute.name}"
    if substitute in visit.customer.familiar_cleaners:
        comes += ", joka on käynyt teillä ennenkin"
    lines.append(comes + ".")
    if event.old_start is not None:
        lines.append(
            f"Aloitusaika muuttuu klo {finnish_time(event.old_start)} → "
            f"{finnish_time(visit.start)}."
        )
    if visit.customer.notes:
        lines.append(f"Ohjeenne ({visit.customer.notes}) on välitetty hänelle.")
    lines += ["", "Jos aika ei sovi, vastatkaa tähän viestiin.", "", "Ystävällisin terveisin,",
              "työnjohto"]  # fmt: skip
    return "\n".join(lines)


def send_messages(day: date) -> list[Visit]:
    """Marks every reassigned visit on `day` whose message is unsent as sent, and logs it.

    Sending is simulated: in production this is where the text messages would go out.
    Returns the visits sent now; an empty list means there was nothing to send.
    """
    visits = list(
        db.session.scalars(
            select(Visit)
            .where(
                Visit.day == day,
                Visit.status == VisitStatus.REASSIGNED,
                Visit.message_sent_at.is_(None),
            )
            .order_by(Visit.start, Visit.id)
        )
    )
    now = datetime.now(UTC)
    for visit in visits:
        visit.message_sent_at = now
        db.session.add(
            VisitEvent(visit=visit, kind=EventKind.MESSAGE_SENT, to_cleaner=visit.cleaner)
        )
    db.session.commit()
    return visits


def messages_for_day(visits: list[Visit], events: list[VisitEvent]) -> dict[int, str]:
    """Visit id -> customer message, for each reassigned visit in `visits`.

    `events` are the day's log entries newest first (see latest_by_visit()).
    """
    latest = latest_by_visit(events, EventKind.REASSIGNED)
    return {
        visit.id: customer_message(visit, latest[visit.id])
        for visit in visits
        if visit.status == VisitStatus.REASSIGNED and visit.id in latest
    }
