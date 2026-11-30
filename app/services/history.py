"""Reading the visit log: what happened to a visit before now."""

from sqlalchemy import select

from app.extensions import db
from app.models import Cleaner, EventKind, Visit, VisitEvent


def latest_event(visit: Visit, kind: str) -> VisitEvent | None:
    return db.session.scalar(
        select(VisitEvent)
        .where(VisitEvent.visit_id == visit.id, VisitEvent.kind == kind)
        .order_by(VisitEvent.happened_at.desc(), VisitEvent.id.desc())
        .limit(1)
    )


def absent_cleaner(visit: Visit) -> Cleaner | None:
    """Whose absence left `visit` uncovered, from the latest absence event in the log."""
    event = latest_event(visit, EventKind.CLEANER_ABSENT)
    return event.from_cleaner if event else None


def latest_by_visit(events: list[VisitEvent], kind: str) -> dict[int, VisitEvent]:
    """Visit id -> its latest event of `kind`.

    `events` must be newest first, as events_for_day() returns them: the first one seen per
    visit is then the latest.
    """
    latest: dict[int, VisitEvent] = {}
    for event in events:
        if event.kind == kind:
            latest.setdefault(event.visit_id, event)
    return latest
