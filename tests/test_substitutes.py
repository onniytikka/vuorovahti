"""Substitute suggestions. Most tests use plain unsaved objects: the rule runs no queries."""

from datetime import time, timedelta

from app.extensions import db
from app.models import Cleaner, Customer, KeyAccess, Visit, VisitStatus
from app.services.absences import mark_absent
from app.services.schedule import visits_for_day
from app.services.substitutes import (
    find_start,
    hours_label,
    rank_substitutes,
    substitutes_for_day,
    travel_minutes,
    week_bounds,
)

from .conftest import MONDAY


def cleaner(id, name="Siivooja", area="Espoo", hours=37, active=True):
    return Cleaner(id=id, name=name, area=area, weekly_hours_max=hours, active=active)


def customer(area="Espoo", key=KeyAccess.KEY_BOX, familiar=()):
    home = Customer(name="Perhe Testinen", area=area, address="Esimerkkitie 1", key_access=key)
    home.familiar_cleaners.extend(familiar)
    return home


def visit(home, start, minutes=120, by=None):
    return Visit(
        customer=home,
        cleaner=by,
        day=MONDAY,
        start=start,
        duration_min=minutes,
        service="Ylläpitosiivous",
        status=VisitStatus.PLANNED if by else VisitStatus.UNCOVERED,
    )


def busy_in(area, start, end):
    """A visit elsewhere that keeps a cleaner busy from `start` to `end`."""
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    return visit(customer(area=area), start, minutes)


# --- helpers (already implemented) ---


def test_travel_minutes_by_area():
    assert travel_minutes("Espoo", "Espoo") == 30
    assert travel_minutes("Espoo", "Helsinki länsi") == 45
    assert travel_minutes("Helsinki länsi", "Espoo") == 45
    assert travel_minutes("Espoo", "Vantaa") == 60


def test_hours_label_uses_a_decimal_comma():
    assert hours_label(600) == "10"
    assert hours_label(630) == "10,5"


def test_week_bounds_are_monday_to_sunday():
    wednesday = MONDAY + timedelta(days=2)

    assert week_bounds(wednesday) == (MONDAY, MONDAY + timedelta(days=6))


# --- find_start: is there a start time that fits this cleaner's day? ---

TEN = time(10, 0)  # the uncovered visit is 10:00-12:00 in Espoo unless a test says otherwise


def test_free_day_keeps_the_planned_start():
    assert find_start(visit(customer(), TEN), []) == TEN


def test_same_area_needs_30_minutes_after_the_previous_visit():
    before = busy_in("Espoo", time(8, 0), time(9, 30))

    assert find_start(visit(customer(), TEN), [before]) == TEN


def test_start_moves_later_when_travel_does_not_fit():
    before = busy_in("Espoo", time(8, 0), time(9, 45))  # free from 10:15

    assert find_start(visit(customer(), TEN), [before]) == time(10, 15)


def test_start_moves_earlier_to_reach_the_next_visit():
    after = busy_in("Espoo", time(12, 15), time(14, 0))  # must finish by 11:45

    assert find_start(visit(customer(), TEN), [after]) == time(9, 45)


def test_neighbouring_area_needs_45_minutes():
    before = busy_in("Helsinki länsi", time(8, 0), time(9, 30))  # free from 10:15

    assert find_start(visit(customer(), TEN), [before]) == time(10, 15)


def test_far_area_needs_60_minutes():
    before = busy_in("Vantaa", time(8, 0), time(9, 30))  # free from 10:30

    assert find_start(visit(customer(), TEN), [before]) == time(10, 30)


def test_more_than_30_minutes_off_does_not_fit():
    before = busy_in("Espoo", time(8, 0), time(10, 15))  # free from 10:45

    assert find_start(visit(customer(), TEN), [before]) is None


def test_overlapping_visit_does_not_fit():
    same_time = busy_in("Espoo", time(10, 0), time(12, 0))

    assert find_start(visit(customer(), TEN), [same_time]) is None


def test_fits_between_two_visits():
    before = busy_in("Espoo", time(8, 0), time(9, 30))
    after = busy_in("Espoo", time(12, 30), time(14, 0))

    assert find_start(visit(customer(), TEN), [after, before]) == TEN


def test_visit_must_end_by_five():
    late = visit(customer(), time(15, 30), minutes=120)  # 17:30; 30 min earlier ends 17:00

    assert find_start(late, []) == time(15, 0)
    assert find_start(visit(customer(), time(16, 0), minutes=120), []) is None


def test_visit_must_start_at_eight_or_later():
    early = visit(customer(), time(7, 45), minutes=60)

    assert find_start(early, []) == time(8, 0)


# --- rank_substitutes: who is eligible, in what order, and why ---


def rank(target, cleaners, day_visits=None, week_minutes=None, absent_ids=None):
    return rank_substitutes(
        target, cleaners, day_visits or {}, week_minutes or {}, absent_ids or set()
    )


def names(suggestions):
    return [s.cleaner.name for s in suggestions]


def test_absent_and_inactive_cleaners_are_not_suggested():
    absent, inactive, free = (
        cleaner(1, "Poissa"),
        cleaner(2, "Lopettanut", active=False),
        cleaner(3, "Vapaa"),
    )

    suggestions = rank(visit(customer(), TEN), [absent, inactive, free], absent_ids={1})

    assert names(suggestions) == ["Vapaa"]


def test_cleaner_with_no_time_is_not_suggested():
    busy, free = cleaner(1, "Kiireinen"), cleaner(2, "Vapaa")
    day = {1: [busy_in("Espoo", time(9, 0), time(13, 0))]}

    assert names(rank(visit(customer(), TEN), [busy, free], day_visits=day)) == ["Vapaa"]


def test_weekly_hours_limit_is_respected_and_exactly_full_is_allowed():
    over, full = cleaner(1, "Yli", hours=30), cleaner(2, "Täysi", hours=30)
    week = {1: 29 * 60, 2: 28 * 60}  # the visit adds 2 h

    assert names(rank(visit(customer(), TEN), [over, full], week_minutes=week)) == ["Täysi"]


def test_nobody_is_suggested_when_the_key_is_with_the_regular_cleaner():
    home = customer(key=KeyAccess.REGULAR_CLEANER)

    assert rank(visit(home, TEN), [cleaner(1)]) == []


def test_knowing_the_home_beats_area_and_hours():
    familiar = cleaner(1, "Tuttu", area="Vantaa")
    stranger = cleaner(2, "Vieras", area="Espoo")
    home = customer(area="Espoo", familiar=[familiar])
    week = {1: 30 * 60, 2: 0}

    assert names(rank(visit(home, TEN), [stranger, familiar], week_minutes=week)) == [
        "Tuttu",
        "Vieras",
    ]


def test_same_area_beats_fewer_hours():
    near = cleaner(1, "Lähellä", area="Espoo")
    far = cleaner(2, "Kaukana", area="Vantaa")
    week = {1: 20 * 60, 2: 0}

    assert names(rank(visit(customer(), TEN), [far, near], week_minutes=week)) == [
        "Lähellä",
        "Kaukana",
    ]


def test_fewer_hours_then_name_break_ties():
    a, b, c = cleaner(1, "Bea"), cleaner(2, "Aada"), cleaner(3, "Cecilia")
    week = {1: 5 * 60, 2: 5 * 60, 3: 0}

    assert names(rank(visit(customer(), TEN), [a, b, c], week_minutes=week)) == [
        "Cecilia",
        "Aada",
        "Bea",
    ]


def test_reasons_for_a_familiar_cleaner_from_the_same_area():
    familiar = cleaner(1, "Tuttu", area="Espoo", hours=37)
    home = customer(area="Espoo", familiar=[familiar])

    [suggestion] = rank(visit(home, TEN), [familiar], week_minutes={1: 600})

    assert suggestion.start == TEN
    assert suggestion.reasons == [
        "Käynyt täällä ennenkin",
        "Sama alue",
        "Viikolla 10 / 37 h",
        "Avain avainboksissa",
    ]


def test_moved_start_is_explained():
    later = cleaner(1, "Myöhemmin")
    day = {1: [busy_in("Espoo", time(8, 0), time(9, 45))]}

    [suggestion] = rank(visit(customer(key=KeyAccess.OFFICE), TEN), [later], day_visits=day)

    assert suggestion.start == time(10, 15)
    assert "Alkaa 15 min myöhemmin" in suggestion.reasons
    assert "Avain toimistolta" in suggestion.reasons


def test_earlier_start_is_explained():
    earlier = cleaner(1, "Aiemmin")
    day = {1: [busy_in("Espoo", time(12, 15), time(14, 0))]}

    [suggestion] = rank(visit(customer(), TEN), [earlier], day_visits=day)

    assert "Alkaa 15 min aiemmin" in suggestion.reasons


# --- loading from the database and showing them on the day view ---


def make_absence_day(app):
    """Aino is absent; Mikko knows the customer and is free; Sara is free but a stranger."""
    with app.app_context():
        aino = Cleaner(name="Aino Korhonen", area="Espoo", weekly_hours_max=30, active=True)
        mikko = Cleaner(name="Mikko Virtanen", area="Espoo", weekly_hours_max=37, active=True)
        sara = Cleaner(
            name="Sara Nieminen", area="Helsinki länsi", weekly_hours_max=37, active=True
        )
        home = Customer(
            name="Perhe Testinen",
            area="Espoo",
            address="Esimerkkitie 1, Tapiola",
            notes="Koira kotona",
            key_access=KeyAccess.KEY_BOX,
        )
        home.familiar_cleaners.extend([aino, mikko])
        db.session.add_all(
            [
                aino,
                mikko,
                sara,
                home,
                Visit(
                    customer=home,
                    cleaner=aino,
                    day=MONDAY,
                    start=TEN,
                    duration_min=120,
                    service="Ylläpitosiivous",
                ),
            ]
        )
        db.session.commit()
        mark_absent(aino, MONDAY)
        return aino.id


def test_substitutes_for_day_ranks_each_uncovered_visit(app):
    make_absence_day(app)
    with app.app_context():
        visits = visits_for_day(MONDAY)

        suggestions = substitutes_for_day(MONDAY, visits)

        [uncovered] = visits
        assert names(suggestions[uncovered.id]) == ["Mikko Virtanen", "Sara Nieminen"]


def test_day_view_shows_suggestions_with_reasons_and_notes(app):
    make_absence_day(app)

    page = app.test_client().get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)

    assert "Mikko Virtanen" in page
    assert "Käynyt täällä ennenkin" in page
    assert "Koira kotona" in page
