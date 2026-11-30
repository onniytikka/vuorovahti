"""Recording absences: a cleaner can't work today, so their visits need someone else.
Cancelling one gives back the visits whose customers haven't been told about a change."""

from datetime import date

from sqlalchemy import select

from app.extensions import db
from app.models import Absence, Cleaner, EventKind, Visit, VisitEvent, VisitStatus
from app.services.calls import flag_calls
from app.services.history import absent_cleaner, latest_event


def mark_absent(cleaner: Cleaner, day: date) -> list[Visit] | None:
    """Marks `cleaner` absent on `day` and returns the visits that became uncovered.

    Each of those visits loses its cleaner and gets a log event saying who it was taken
    from. Those nobody can take become "needs_call" (see flag_calls()). Returns None if
    the absence was already recorded: nothing changes, so a double click logs nothing
    twice, and the caller can tell the supervisor so.
    """
    already = db.session.scalar(
        select(Absence).where(Absence.cleaner_id == cleaner.id, Absence.day == day)
    )
    if already is not None:
        return None

    db.session.add(Absence(cleaner=cleaner, day=day))
    visits = list(
        db.session.scalars(
            select(Visit)
            .where(Visit.cleaner_id == cleaner.id, Visit.day == day)
            .order_by(Visit.start, Visit.id)
        )
    )
    for visit in visits:
        db.session.add(VisitEvent(visit=visit, kind=EventKind.CLEANER_ABSENT, from_cleaner=cleaner))
        visit.cleaner = None
        visit.status = VisitStatus.UNCOVERED
    flag_calls(day)
    db.session.commit()
    return visits


def cancel_absence(cleaner: Cleaner, day: date) -> tuple[list[Visit], list[Visit]] | None:
    """Removes `cleaner`'s absence on `day`; returns (visits given back, visits kept).

    The visits the absence left uncovered (or needing a call) go back to `cleaner`,
    planned again, and so do those reassigned to a substitute whose message hasn't been
    sent: the original start is restored. Visits whose message was sent stay with the
    substitute, because the customer has already been told who comes. Every visit given
    back is logged.
    Returns None if there was no absence to cancel.
    """
    absence = db.session.scalar(
        select(Absence).where(Absence.cleaner_id == cleaner.id, Absence.day == day)
    )
    if absence is None:
        return None

    candidates = db.session.scalars(
        select(Visit)
        .where(
            Visit.day == day,
            Visit.status.in_(
                [VisitStatus.UNCOVERED, VisitStatus.NEEDS_CALL, VisitStatus.REASSIGNED]
            ),
        )
        .order_by(Visit.start, Visit.id)
    )
    returned, kept = [], []
    for visit in candidates:
        if absent_cleaner(visit) != cleaner:
            continue  # uncovered by someone else's absence
        if visit.message_sent_at is not None:
            kept.append(visit)
            continue
        if visit.status == VisitStatus.REASSIGNED:
            old_start = latest_event(visit, EventKind.REASSIGNED).old_start
            if old_start is not None:
                visit.start = old_start
        db.session.add(
            VisitEvent(
                visit=visit,
                kind=EventKind.CLEANER_BACK,
                from_cleaner=visit.cleaner,
                to_cleaner=cleaner,
            )
        )
        visit.cleaner = cleaner
        visit.status = VisitStatus.PLANNED
        returned.append(visit)
    db.session.delete(absence)
    db.session.commit()
    return returned, kept
