"""Continuity guard: after a stranger, the next visit goes to someone the customer knows.

Rule (docs/PLAN.md): if the customer's previous visit was done by someone outside
familiar_cleaners, only familiar cleaners are eligible this time. If none is free, the
visit becomes needs_call with the reason "Viimeksi kävi vieras sijainen, tuttu ei ole vapaana".
"""

from datetime import date, time

from sqlalchemy import select

from app.extensions import db
from app.models import Cleaner, Customer, Visit, VisitStatus
from app.services.absences import mark_absent
from app.services.calls import call_reason
from app.services.reassign import reassign
from app.services.schedule import visits_for_day
from app.services.substitutes import (
    needs_familiar,
    previous_visits,
    rank_substitutes,
    substitutes_for_day,
)

from .conftest import MONDAY
from .test_substitutes import cleaner, customer, names, visit

LAST_MONDAY = date(2026, 11, 23)

# --- needs_familiar(): Onni writes this ---


def test_guard_applies_after_a_stranger():
    known, stranger = cleaner(1, "Tuttu"), cleaner(2, "Vieras")
    home = customer(familiar=[known])

    assert needs_familiar(home, visit(home, time(10), by=stranger)) is True


def test_guard_does_not_apply_after_a_familiar_cleaner():
    known = cleaner(1, "Tuttu")
    home = customer(familiar=[known])

    assert needs_familiar(home, visit(home, time(10), by=known)) is False


def test_guard_does_not_apply_without_a_previous_visit():
    home = customer(familiar=[cleaner(1, "Tuttu")])

    assert needs_familiar(home, None) is False


def test_guard_does_not_apply_when_nobody_did_the_previous_visit():
    home = customer(familiar=[cleaner(1, "Tuttu")])

    assert needs_familiar(home, visit(home, time(10), by=None)) is False


# --- the filter in rank_substitutes(): Onni writes this ---


def test_with_the_guard_only_familiar_cleaners_are_suggested():
    known, stranger = cleaner(1, "Tuttu"), cleaner(2, "Vieras")
    home = customer(familiar=[known])

    ranked = rank_substitutes(visit(home, time(10)), [known, stranger], {}, {}, set(), True)

    assert names(ranked) == ["Tuttu"]


def test_with_the_guard_and_only_strangers_free_nobody_is_suggested():
    known, stranger = cleaner(1, "Tuttu"), cleaner(2, "Vieras")
    home = customer(familiar=[known])
    busy = {known.id: [visit(customer(), time(9), minutes=240)]}

    ranked = rank_substitutes(visit(home, time(10)), [known, stranger], busy, {}, set(), True)

    assert ranked == []


def test_without_the_guard_strangers_are_still_suggested():
    known, stranger = cleaner(1, "Tuttu"), cleaner(2, "Vieras")
    home = customer(familiar=[known])

    ranked = rank_substitutes(visit(home, time(10)), [known, stranger], {}, {}, set())

    assert names(ranked) == ["Tuttu", "Vieras"]


# --- around the rule: loading history, the exception, the page ---


def make_guarded_day(stranger_last_time=True, mikko_busy=True):
    """Aino is sick on MONDAY. Her 10:00 customer knows Aino and Mikko; last Monday the
    visit was done by Jussi (a stranger) or by Mikko. Jussi is free all MONDAY."""
    aino = Cleaner(name="Aino Korhonen", area="Espoo", weekly_hours_max=30)
    mikko = Cleaner(name="Mikko Virtanen", area="Espoo", weekly_hours_max=37)
    jussi = Cleaner(name="Jussi Mäkelä", area="Espoo", weekly_hours_max=25)
    home = Customer(name="Perhe Testinen", area="Espoo", address="Esimerkkitie 1")
    home.familiar_cleaners.extend([aino, mikko])
    other = Customer(name="Perhe Muu", area="Espoo", address="Muutie 1")
    last_time = jussi if stranger_last_time else mikko
    rows = [
        Visit(customer=home, cleaner=last_time, day=LAST_MONDAY, start=time(10),
              duration_min=120, service="Ylläpitosiivous"),
        Visit(customer=home, cleaner=aino, day=MONDAY, start=time(10), duration_min=120,
              service="Ylläpitosiivous"),
    ]  # fmt: skip
    if mikko_busy:
        rows.append(Visit(customer=other, cleaner=mikko, day=MONDAY, start=time(8),
                          duration_min=360, service="Ylläpitosiivous"))  # fmt: skip
    db.session.add_all([aino, mikko, jussi, home, other, *rows])
    db.session.commit()
    mark_absent(aino, MONDAY)
    return jussi, rows[1]


def test_previous_visits_are_the_latest_earlier_day_with_a_cleaner(app):
    with app.app_context():
        jussi, today = make_guarded_day()
        unassigned_earlier = Visit(customer=today.customer, day=date(2026, 11, 27),
                                   start=time(10), duration_min=60, service="Ylläpitosiivous",
                                   status=VisitStatus.UNCOVERED)  # fmt: skip
        older = Visit(customer=today.customer, cleaner=jussi, day=date(2026, 11, 16),
                      start=time(10), duration_min=60, service="Ylläpitosiivous")  # fmt: skip
        db.session.add_all([unassigned_earlier, older])
        db.session.commit()

        previous = previous_visits(MONDAY, {today.customer_id})

        assert previous[today.customer_id].day == LAST_MONDAY


def test_stranger_last_time_and_familiar_busy_means_a_call(app):
    with app.app_context():
        _, today = make_guarded_day()

        assert today.status == VisitStatus.NEEDS_CALL
        assert call_reason(today, guarded=True) == (
            "Viimeksi kävi vieras sijainen, tuttu ei ole vapaana"
        )


def test_familiar_last_time_lets_a_stranger_substitute(app):
    with app.app_context():
        jussi, today = make_guarded_day(stranger_last_time=False)

        assert today.status == VisitStatus.UNCOVERED
        assert reassign(today, jussi) is not None


def test_guarded_visit_goes_to_a_free_familiar_cleaner(app):
    with app.app_context():
        jussi, today = make_guarded_day(mikko_busy=False)
        mikko = db.session.scalar(select(Cleaner).where(Cleaner.name == "Mikko Virtanen"))

        assert today.status == VisitStatus.UNCOVERED
        assert reassign(today, jussi) is None  # the server checks the guard too
        assert reassign(today, mikko) is not None


def test_given_guard_set_is_used_as_is(app):
    """The day view passes the guarded customers it already loaded, so they aren't loaded
    twice; whatever is passed is what the ranking uses."""
    with app.app_context():
        jussi, today = make_guarded_day(stranger_last_time=False, mikko_busy=False)
        visits = visits_for_day(MONDAY)

        free_for_all = substitutes_for_day(MONDAY, visits)[today.id]
        guarded = substitutes_for_day(MONDAY, visits, {today.customer_id})[today.id]

        assert jussi in [s.cleaner for s in free_for_all]
        assert jussi not in [s.cleaner for s in guarded]


def test_day_view_explains_the_guard(app):
    with app.app_context():
        make_guarded_day(mikko_busy=False)

    page = app.test_client().get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)

    assert "Viimeksi kävi vieras sijainen: vain tutut siivoojat" in page


def test_seed_shows_the_guard_when_mikko_is_sick(seeded):
    """Demo: Mikko's 14:00 customer had a stranger last week and only Mikko knows the home."""
    with seeded.app_context():
        mikko = db.session.scalar(select(Cleaner).where(Cleaner.name == "Mikko Virtanen"))
        mark_absent(mikko, MONDAY)
        by_start = {v.start: v for v in visits_for_day(MONDAY) if v.cleaner_id is None}
        assert by_start[time(14)].status == VisitStatus.NEEDS_CALL
        assert by_start[time(11, 30)].status == VisitStatus.UNCOVERED
