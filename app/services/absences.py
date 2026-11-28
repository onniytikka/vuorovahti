"""Recording absences: a cleaner can't work today, so their visits need someone else."""

from datetime import date

from sqlalchemy import select

from app.extensions import db
from app.models import Absence, Cleaner, EventKind, Visit, VisitEvent, VisitStatus


def mark_absent(cleaner: Cleaner, day: date) -> list[Visit] | None:
    """Marks `cleaner` absent on `day` and returns the visits that became uncovered.

    Each of those visits loses its cleaner and gets a log event saying who it was taken
    from. Returns None if the absence was already recorded: nothing changes, so a double
    click logs nothing twice, and the caller can tell the supervisor so.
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
    db.session.commit()
    return visits
