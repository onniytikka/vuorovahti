"""The exception: nobody can take an uncovered visit, so someone calls the customer.

Rules: docs/PLAN.md, "Key access" and "Next free slot for needs_call".
"""

from dataclasses import dataclass
from datetime import date, time, timedelta

from app.extensions import db
from app.models import Cleaner, EventKind, KeyAccess, Visit, VisitEvent, VisitStatus
from app.services.history import absent_cleaner
from app.services.schedule import visits_for_day
from app.services.substitutes import (
    WORK_END,
    WORK_START,
    clock_time,
    has_room,
    load_day_context,
    minute_of_day,
)
from app.services.times import working_days

SLOT_SEARCH_DAYS = 10
SLOT_STEP_MIN = 30  # offered starts are on the half hour


@dataclass
class Slot:
    day: date
    start: time
    cleaner: Cleaner


@dataclass
class Call:
    """What the supervisor needs on the phone: why, and what to offer instead."""

    reason: str
    slot: Slot | None


def flag_calls(day: date) -> list[Visit]:
    """Marks each uncovered visit on `day` that nobody can take as needs_call, and logs it.

    Runs after anything that can use up substitutes (an absence, a reassignment), inside
    the caller's transaction: it doesn't commit, so the action and its flags are saved
    together or not at all. Returns the visits flagged now.
    """
    visits = visits_for_day(day)
    uncovered = [visit for visit in visits if visit.status == VisitStatus.UNCOVERED]
    if not uncovered:
        return []
    context = load_day_context(day, visits)
    flagged = [visit for visit in uncovered if not context.rank(visit)]
    for visit in flagged:
        visit.status = VisitStatus.NEEDS_CALL
        db.session.add(
            VisitEvent(visit=visit, kind=EventKind.NEEDS_CALL, from_cleaner=absent_cleaner(visit))
        )
    return flagged


def call_reason(visit: Visit, guarded: bool = False) -> str:
    """Why nobody can go, in Finnish, for the supervisor's call.

    `guarded`: the continuity guard covers this customer (see needs_familiar()).
    """
    if visit.customer.key_access == KeyAccess.REGULAR_CLEANER:
        return "Avain on poissa olevalla siivoojalla"
    if guarded:
        return "Viimeksi kävi vieras sijainen, tuttu ei ole vapaana"
    return "Ei vapaata sijaista"


def next_free_slot(visit: Visit) -> Slot | None:
    """The earliest time in the next working days when someone familiar can do `visit`.

    Candidates are the cleaners who know the home; if the key is with the regular
    cleaner, only they can get in. A slot is a half-hour start within the working day
    where the cleaner is active, not absent, free including travel to and from their other
    visits, and stays within weekly_hours_max. Earliest day first, then earliest start,
    then name. None if nothing fits in SLOT_SEARCH_DAYS working days after the visit's day.
    """
    if visit.customer.key_access == KeyAccess.REGULAR_CLEANER:
        holder = absent_cleaner(visit)
        candidates = [holder] if holder else []
    else:
        candidates = list(visit.customer.familiar_cleaners)
    candidates = sorted((c for c in candidates if c.active), key=lambda c: c.name)
    if not candidates:
        return None

    first_start = minute_of_day(WORK_START)
    last_start = minute_of_day(WORK_END) - visit.duration_min
    for day in working_days(visit.day + timedelta(days=1), SLOT_SEARCH_DAYS):
        context = load_day_context(day, visits_for_day(day))
        free = [
            cleaner
            for cleaner in candidates
            if cleaner.id not in context.absent_ids
            and context.week_minutes.get(cleaner.id, 0) + visit.duration_min
            <= cleaner.weekly_hours_max * 60
        ]
        for start in range(first_start, last_start + 1, SLOT_STEP_MIN):
            end = start + visit.duration_min
            for cleaner in free:
                busy = context.day_visits.get(cleaner.id, [])
                if all(has_room(visit, start, end, other) for other in busy):
                    return Slot(day, clock_time(start), cleaner)
    return None


def book_slot(visit: Visit) -> Slot | None:
    """After the call: moves a needs_call `visit` to the next free slot and logs it.

    The slot is searched again here, not taken from the page, because it may be gone.
    The visit gets the slot's day, start and cleaner and is planned again; the customer
    agreed to it on the phone, so cancelling the absence later doesn't undo it. Returns
    None, changing nothing, if the visit doesn't need a call or there is no free slot.
    """
    if visit.status != VisitStatus.NEEDS_CALL:
        return None
    slot = next_free_slot(visit)
    if slot is None:
        return None
    db.session.add(
        VisitEvent(
            visit=visit, kind=EventKind.BOOKED, to_cleaner=slot.cleaner, old_start=visit.start
        )
    )
    visit.day = slot.day
    visit.start = slot.start
    visit.cleaner = slot.cleaner
    visit.status = VisitStatus.PLANNED
    flag_calls(slot.day)  # the slot may have been another uncovered visit's only option
    db.session.commit()
    return slot


def calls_for_day(visits: list[Visit], guarded: set[int]) -> dict[int, Call]:
    """Visit id -> reason and next free slot, for each needs_call visit in `visits`.

    `guarded` are the customer ids under the continuity guard (familiar_only_customers()).
    """
    return {
        visit.id: Call(call_reason(visit, visit.customer_id in guarded), next_free_slot(visit))
        for visit in visits
        if visit.status == VisitStatus.NEEDS_CALL
    }
