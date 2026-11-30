"""Who could take an uncovered visit instead, and why. Rules: docs/PLAN.md, "Rules"."""

from dataclasses import dataclass, field
from datetime import date, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models import Absence, Cleaner, Customer, KeyAccess, Visit, VisitStatus

WORK_START = time(8, 0)
WORK_END = time(17, 0)

# How far the start may move to fit a substitute, in the order they are tried: on time
# first, then the smallest move. More than 30 minutes means calling the customer.
START_SHIFTS = (0, -15, 15, -30, 30)

# Travel minutes between areas. Stands in for a routing API; good enough to rank by.
SAME_AREA_MIN = 30
NEIGHBOUR_MIN = 45
FAR_MIN = 60
NEIGHBOURS = {
    frozenset({"Espoo", "Helsinki länsi"}),
    frozenset({"Helsinki länsi", "Helsinki itä"}),
    frozenset({"Helsinki länsi", "Vantaa"}),
    frozenset({"Helsinki itä", "Vantaa"}),
}

KEY_REASONS = {
    KeyAccess.KEY_BOX: "Avain avainboksissa",
    KeyAccess.CUSTOMER_OPENS: "Asiakas avaa oven",
    KeyAccess.OFFICE: "Avain toimistolta",
}

SUGGESTIONS_SHOWN = 3


@dataclass
class Suggestion:
    cleaner: Cleaner
    start: time  # may differ from the visit's planned start by up to 30 minutes
    reasons: list[str] = field(default_factory=list)  # Finnish, shown to the supervisor


def travel_minutes(from_area: str, to_area: str) -> int:
    if from_area == to_area:
        return SAME_AREA_MIN
    if frozenset({from_area, to_area}) in NEIGHBOURS:
        return NEIGHBOUR_MIN
    return FAR_MIN


def minute_of_day(moment: time) -> int:
    """09:30 -> 570. Plain integers make 'end + travel <= next start' easy to compare."""
    return moment.hour * 60 + moment.minute


def clock_time(minutes: int) -> time:
    """570 -> 09:30. The inverse of minute_of_day()."""
    return time(minutes // 60, minutes % 60)


def hours_label(minutes: int) -> str:
    """Hours the Finnish way: 600 -> '10', 630 -> '10,5'."""
    hours = round(minutes / 60, 1)
    return f"{hours:g}".replace(".", ",")


def detour_minutes(cleaner: Cleaner, visit: Visit, start: time, busy: list[Visit]) -> int:
    """Extra driving for `cleaner` to fit `visit` at `start` into a day that has `busy`.

    The visit goes between the place before it and the place after it: the previous and
    next busy visit, or the cleaner's home area when there is none. The extra is
    previous -> customer -> next minus driving previous -> next straight. On an otherwise
    empty day the cleaner wouldn't drive at all, so the whole round trip counts.
    """
    begins = minute_of_day(start)
    before = [v for v in busy if minute_of_day(v.start) < begins]
    after = [v for v in busy if minute_of_day(v.start) > begins]
    previous = max(before, key=lambda v: v.start).customer.area if before else cleaner.area
    following = min(after, key=lambda v: v.start).customer.area if after else cleaner.area
    area = visit.customer.area
    straight = travel_minutes(previous, following) if busy else 0
    return travel_minutes(previous, area) + travel_minutes(area, following) - straight


def find_start(visit: Visit, busy: list[Visit]) -> time | None:
    """The start time at which a cleaner whose day already has `busy` could do `visit`.

    Try each move in START_SHIFTS in order and return the first start that fits, or None
    if none does. A start fits when:
    - the visit begins at or after WORK_START and ends at or before WORK_END;
    - for every visit in `busy`, the two don't overlap and there is time to travel between
      them: travel_minutes() between the two customers' areas, both when the busy visit
      comes before this one and when it comes after.

    `visit.start` is the planned start; `visit.duration_min` stays the same when it moves.
    """
    planned = minute_of_day(visit.start)
    for shift in START_SHIFTS:
        start = planned + shift
        end = start + visit.duration_min
        if start < minute_of_day(WORK_START) or end > minute_of_day(WORK_END):
            continue
        if all(has_room(visit, start, end, other) for other in busy):
            return clock_time(start)
    return None


def has_room(visit: Visit, start: int, end: int, other: Visit) -> bool:
    """True if `other` leaves time to travel between it and `visit` placed at start..end.

    Either `other` ends early enough to travel here, or this visit ends early enough to
    travel there. If neither, they overlap or are too close.
    """
    travel = travel_minutes(other.customer.area, visit.customer.area)
    other_start = minute_of_day(other.start)
    other_end = other_start + other.duration_min
    return other_end + travel <= start or end + travel <= other_start


def rank_substitutes(
    visit: Visit,
    cleaners: list[Cleaner],
    day_visits: dict[int, list[Visit]],
    week_minutes: dict[int, int],
    absent_ids: set[int],
    familiar_only: bool = False,
) -> list[Suggestion]:
    """Everyone who could take `visit`, best first, each with Finnish reasons.

    Arguments (all already loaded; this function runs no queries):
    - day_visits: cleaner id -> that cleaner's other visits on the visit's day
    - week_minutes: cleaner id -> minutes already booked that week (Mon-Sun)
    - absent_ids: ids of cleaners absent on the visit's day

    Nobody is eligible if the customer's key is with the regular cleaner
    (KeyAccess.REGULAR_CLEANER). Otherwise a cleaner is eligible if they are active, not
    absent, find_start() finds a start for them, and the visit keeps them within
    weekly_hours_max (exactly at the limit is allowed). With `familiar_only` (the
    continuity guard, see needs_familiar()), only cleaners who know the home are eligible.

    Order: knows the home first (in visit.customer.familiar_cleaners), whatever else is
    true; then same area as the customer; then fewest minutes that week; then name, so the
    order is stable.

    Reasons, in this order, only those that apply:
    - "Käynyt täällä ennenkin"
    - "Sama alue"
    - "Alkaa 15 min aiemmin" / "Alkaa 15 min myöhemmin" (when the start moved)
    - "Viikolla 10 / 37 h" (hours booked before this visit, using hours_label(), / max)
    - the key reason from KEY_REASONS
    """
    home = visit.customer
    if home.key_access == KeyAccess.REGULAR_CLEANER:
        return []

    ranked: list[tuple[tuple, Suggestion]] = []
    for cleaner in cleaners:
        if not cleaner.active or cleaner.id in absent_ids:
            continue
        knows_home = cleaner in home.familiar_cleaners
        if familiar_only and not knows_home:
            continue
        booked = week_minutes.get(cleaner.id, 0)
        if booked + visit.duration_min > cleaner.weekly_hours_max * 60:
            continue
        start = find_start(visit, day_visits.get(cleaner.id, []))
        if start is None:
            continue

        same_area = cleaner.area == home.area
        moved = minute_of_day(start) - minute_of_day(visit.start)
        reasons = []
        if knows_home:
            reasons.append("Käynyt täällä ennenkin")
        if same_area:
            reasons.append("Sama alue")
        if moved < 0:
            reasons.append(f"Alkaa {-moved} min aiemmin")
        elif moved > 0:
            reasons.append(f"Alkaa {moved} min myöhemmin")
        reasons.append(f"Viikolla {hours_label(booked)} / {cleaner.weekly_hours_max} h")
        reasons.append(KEY_REASONS[home.key_access])

        # False sorts before True, so "not knows_home" puts familiar cleaners first. Tuples
        # compare one item at a time: area only matters between equally familiar cleaners.
        sort_key = (not knows_home, not same_area, booked, cleaner.name)
        ranked.append((sort_key, Suggestion(cleaner, start, reasons)))

    ranked.sort(key=lambda pair: pair[0])
    return [suggestion for _, suggestion in ranked]


def needs_familiar(customer: Customer, previous: Visit | None) -> bool:
    """The continuity guard: True if only familiar cleaners may take the customer's visit.

    It applies when the customer's previous visit was done by a cleaner who is not in
    customer.familiar_cleaners. No previous visit, or one nobody was assigned to, means
    the guard doesn't apply.
    """
    if previous is None or previous.cleaner is None:
        return False
    return previous.cleaner not in customer.familiar_cleaners


def previous_visits(day: date, customer_ids: set[int]) -> dict[int, Visit]:
    """Customer id -> their latest visit before `day` that had a cleaner. One query."""
    if not customer_ids:
        return {}
    query = (
        select(Visit)
        .where(
            Visit.customer_id.in_(customer_ids),
            Visit.day < day,
            Visit.cleaner_id.is_not(None),
        )
        .options(selectinload(Visit.cleaner))
        .order_by(Visit.day.desc(), Visit.start.desc())
    )
    latest: dict[int, Visit] = {}
    for visit in db.session.scalars(query):
        latest.setdefault(visit.customer_id, visit)  # newest first: the first one wins
    return latest


def familiar_only_customers(day: date, visits: list[Visit]) -> set[int]:
    """Ids of the customers of `day`'s unassigned visits that the continuity guard covers."""
    unassigned = [visit for visit in visits if visit.cleaner_id is None]
    previous = previous_visits(day, {visit.customer_id for visit in unassigned})
    return {
        visit.customer_id
        for visit in unassigned
        if needs_familiar(visit.customer, previous.get(visit.customer_id))
    }


def week_bounds(day: date) -> tuple[date, date]:
    """Monday and Sunday of the week `day` is in."""
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)


@dataclass
class DayContext:
    """Everything rank_substitutes() needs about one day, loaded once."""

    cleaners: list[Cleaner]
    day_visits: dict[int, list[Visit]]
    week_minutes: dict[int, int]
    absent_ids: set[int]
    familiar_only: set[int]  # customer ids under the continuity guard

    def rank(self, visit: Visit) -> list[Suggestion]:
        return rank_substitutes(
            visit,
            self.cleaners,
            self.day_visits,
            self.week_minutes,
            self.absent_ids,
            familiar_only=visit.customer_id in self.familiar_only,
        )


def load_day_context(
    day: date, visits: list[Visit], familiar_only: set[int] | None = None
) -> DayContext:
    """Four queries, however many visits get ranked. `visits` are the day's visits.

    `familiar_only`: the guarded customer ids, if the caller already has them (saves the
    history query); otherwise they are loaded here.
    """
    cleaners = list(db.session.scalars(select(Cleaner).order_by(Cleaner.name)))
    absent_ids = set(db.session.scalars(select(Absence.cleaner_id).where(Absence.day == day)))
    monday, sunday = week_bounds(day)
    week_minutes = dict(
        db.session.execute(
            select(Visit.cleaner_id, func.sum(Visit.duration_min))
            .where(Visit.day.between(monday, sunday), Visit.cleaner_id.is_not(None))
            .group_by(Visit.cleaner_id)
        ).all()
    )
    day_visits: dict[int, list[Visit]] = {}
    for visit in visits:
        if visit.cleaner_id is not None:
            day_visits.setdefault(visit.cleaner_id, []).append(visit)
    if familiar_only is None:
        familiar_only = familiar_only_customers(day, visits)
    return DayContext(cleaners, day_visits, week_minutes, absent_ids, familiar_only)


def substitutes_for_day(
    day: date, visits: list[Visit], familiar_only: set[int] | None = None
) -> dict[int, list[Suggestion]]:
    """Visit id -> the top suggestions, for each uncovered visit in `visits` (the day's).

    `familiar_only` as in load_day_context().
    """
    uncovered = [v for v in visits if v.status == VisitStatus.UNCOVERED]
    if not uncovered:
        return {}
    context = load_day_context(day, visits, familiar_only)
    return {visit.id: context.rank(visit)[:SUGGESTIONS_SHOWN] for visit in uncovered}
