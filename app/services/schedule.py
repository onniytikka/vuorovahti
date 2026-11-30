"""Reading the schedule: what happens on a given day, and who does it."""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models import Absence, Cleaner, Customer, Visit, VisitEvent


def visits_for_day(day: date) -> list[Visit]:
    """All visits on one day, earliest first, with customer and cleaner loaded up front
    (one query each instead of one per visit when the page lists them)."""
    query = (
        select(Visit)
        .where(Visit.day == day)
        .options(
            selectinload(Visit.customer).selectinload(Customer.familiar_cleaners),
            selectinload(Visit.cleaner),
        )
        .order_by(Visit.start, Visit.id)
    )
    return list(db.session.scalars(query))


def group_by_cleaner(visits: list[Visit]) -> list[tuple[Cleaner, list[Visit]]]:
    """Assigned visits grouped per cleaner, cleaners in alphabetical order.

    Visits with nobody assigned are left out; see unassigned().
    """
    groups: dict[int, tuple[Cleaner, list[Visit]]] = {}
    for visit in visits:
        if visit.cleaner is not None:
            groups.setdefault(visit.cleaner.id, (visit.cleaner, []))[1].append(visit)
    return sorted(groups.values(), key=lambda group: group[0].name)


def unassigned(visits: list[Visit]) -> list[Visit]:
    return [visit for visit in visits if visit.cleaner_id is None]


def next_day_with_visits(after: date) -> date | None:
    """The first day on or after `after` that has visits, so an empty day can link onward."""
    return db.session.scalar(select(func.min(Visit.day)).where(Visit.day >= after))


def absent_cleaners(day: date) -> list[Cleaner]:
    query = select(Cleaner).join(Absence).where(Absence.day == day).order_by(Cleaner.name)
    return list(db.session.scalars(query))


def events_for_day(day: date) -> list[VisitEvent]:
    """Log entries about the day's visits, newest first."""
    query = (
        select(VisitEvent)
        .join(Visit)
        .where(Visit.day == day)
        .options(
            selectinload(VisitEvent.visit).selectinload(Visit.customer),
            selectinload(VisitEvent.from_cleaner),
            selectinload(VisitEvent.to_cleaner),
        )
        .order_by(VisitEvent.happened_at.desc(), VisitEvent.id.desc())
    )
    return list(db.session.scalars(query))
