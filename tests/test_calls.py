"""The exception: nobody can take the visit, so the customer gets a call with a new time."""

from datetime import date, time

from sqlalchemy import select

from app.extensions import db
from app.models import Absence, Cleaner, Customer, EventKind, KeyAccess, Visit, VisitEvent
from app.models import VisitStatus as Status
from app.services.absences import cancel_absence, mark_absent
from app.services.calls import book_slot, call_reason, flag_calls, next_free_slot
from app.services.reassign import reassign

from .conftest import MONDAY

TUESDAY = date(2026, 12, 1)
FRIDAY = date(2026, 12, 4)
NEXT_MONDAY = date(2026, 12, 7)


def add_visit(home, cleaner, day, start, minutes=120):
    visit = Visit(customer=home, cleaner=cleaner, day=day, start=start, duration_min=minutes,
                  service="Ylläpitosiivous")  # fmt: skip
    db.session.add(visit)
    return visit


def make_day(key=KeyAccess.KEY_BOX, mikko_busy=False, day=MONDAY):
    """Aino (sick on `day`) has a 10:00 visit to a home that Mikko also knows.

    With `mikko_busy`, Mikko is booked 8:00-14:00 that day, so nobody can take it.
    """
    aino = Cleaner(name="Aino Korhonen", area="Espoo", weekly_hours_max=30)
    mikko = Cleaner(name="Mikko Virtanen", area="Espoo", weekly_hours_max=37)
    home = Customer(name="Perhe Testinen", area="Espoo", address="Esimerkkitie 1", key_access=key)
    home.familiar_cleaners.extend([aino, mikko])
    db.session.add_all([aino, mikko, home])
    visit = add_visit(home, aino, day, time(10))
    if mikko_busy:
        other = Customer(name="Perhe Muu", area="Espoo", address="Muutie 1")
        add_visit(other, mikko, day, time(8), minutes=6 * 60)
    db.session.commit()
    return aino, mikko, home, visit


def events_of(kind):
    return list(db.session.scalars(select(VisitEvent).where(VisitEvent.kind == kind)))


# --- when a visit needs a call ---


def test_key_with_the_sick_cleaner_means_a_call_at_once(app):
    with app.app_context():
        aino, _, _, visit = make_day(key=KeyAccess.REGULAR_CLEANER)

        mark_absent(aino, MONDAY)

        assert visit.status == Status.NEEDS_CALL
        assert call_reason(visit) == "Avain on poissa olevalla siivoojalla"
        [event] = events_of(EventKind.NEEDS_CALL)
        assert (event.visit, event.from_cleaner) == (visit, aino)
        assert event.summary == "Ei sijaista: soita asiakkaalle"


def test_key_reason_wins_over_the_guard():
    """Even a familiar cleaner can't get in, so the key is the reason to give."""
    home = Customer(name="Perhe Testinen", area="Espoo", address="Esimerkkitie 1",
                    key_access=KeyAccess.REGULAR_CLEANER)  # fmt: skip
    visit = Visit(customer=home, day=MONDAY, start=time(10), duration_min=120,
                  service="Ylläpitosiivous")  # fmt: skip

    assert call_reason(visit, guarded=True) == "Avain on poissa olevalla siivoojalla"


def test_nobody_free_means_a_call(app):
    with app.app_context():
        aino, _, _, visit = make_day(mikko_busy=True)

        mark_absent(aino, MONDAY)

        assert visit.status == Status.NEEDS_CALL
        assert call_reason(visit) == "Ei vapaata sijaista"


def test_someone_free_keeps_the_visit_uncovered(app):
    with app.app_context():
        aino, _, _, visit = make_day()

        mark_absent(aino, MONDAY)

        assert visit.status == Status.UNCOVERED
        assert events_of(EventKind.NEEDS_CALL) == []


def test_flag_calls_leaves_the_commit_to_the_caller(app):
    """The action and its flags are one transaction: a rollback undoes both."""
    with app.app_context():
        aino, _, _, visit = make_day(mikko_busy=True)
        visit.cleaner = None
        visit.status = Status.UNCOVERED
        db.session.add(Absence(cleaner=aino, day=MONDAY))

        assert flag_calls(MONDAY) == [visit]
        db.session.rollback()

        assert visit.status == Status.PLANNED
        assert events_of(EventKind.NEEDS_CALL) == []


def test_taking_the_last_free_cleaner_flags_the_other_visit(app):
    with app.app_context():
        aino, mikko, home, first = make_day()
        second = add_visit(home, aino, MONDAY, time(10))  # same time: Mikko can do only one
        db.session.commit()
        mark_absent(aino, MONDAY)
        assert second.status == Status.UNCOVERED

        reassign(first, mikko)

        assert second.status == Status.NEEDS_CALL


def test_cancelling_the_absence_gives_needs_call_visits_back(app):
    with app.app_context():
        aino, _, _, visit = make_day(key=KeyAccess.REGULAR_CLEANER)
        mark_absent(aino, MONDAY)

        returned, _ = cancel_absence(aino, MONDAY)

        assert returned == [visit]
        assert (visit.cleaner, visit.status) == (aino, Status.PLANNED)


# --- next_free_slot() ---


def flagged(**kwargs):
    aino, mikko, home, visit = make_day(**kwargs)
    mark_absent(aino, kwargs.get("day", MONDAY))
    return aino, mikko, home, visit


def test_slot_is_the_first_half_hour_of_the_next_working_day(app):
    with app.app_context():
        _, _, _, visit = flagged(mikko_busy=True)

        slot = next_free_slot(visit)

        # Aino knows the home too, and is well again tomorrow; A before M on a tie.
        assert (slot.day, slot.start, slot.cleaner.name) == (TUESDAY, time(8), "Aino Korhonen")


def test_slot_skips_the_weekend(app):
    with app.app_context():
        _, _, _, visit = flagged(mikko_busy=True, day=FRIDAY)

        assert next_free_slot(visit).day == NEXT_MONDAY


def test_slot_leaves_room_for_travel_around_booked_visits(app):
    with app.app_context():
        aino, mikko, _, visit = flagged(mikko_busy=True)
        db.session.add(Absence(cleaner=mikko, day=TUESDAY))
        other = Customer(name="Perhe Kaukana", area="Vantaa", address="Kauempana 1")
        add_visit(other, aino, TUESDAY, time(8), minutes=60)  # 8-9 in Vantaa: 60 min travel
        db.session.commit()

        slot = next_free_slot(visit)

        assert (slot.day, slot.start, slot.cleaner) == (TUESDAY, time(10), aino)


def test_key_with_the_sick_cleaner_waits_for_her(app):
    """Mikko knows the home but has no key, so only Aino can go."""
    with app.app_context():
        aino, _, _, visit = flagged(key=KeyAccess.REGULAR_CLEANER)
        db.session.add(Absence(cleaner=aino, day=TUESDAY))
        db.session.commit()

        slot = next_free_slot(visit)

        assert (slot.day, slot.cleaner) == (date(2026, 12, 2), aino)


def test_slot_respects_weekly_hours(app):
    with app.app_context():
        aino, mikko, _, visit = flagged(mikko_busy=True)
        aino.weekly_hours_max = 1  # the 2-hour visit can't fit her week
        mikko.weekly_hours_max = 7  # 6 h booked Monday + 2 h would be 8
        db.session.commit()

        assert next_free_slot(visit).day == NEXT_MONDAY


def test_no_slot_in_ten_working_days_is_none(app):
    with app.app_context():
        aino, mikko, _, visit = flagged(mikko_busy=True)
        aino.active = False
        mikko.active = False
        db.session.commit()

        assert next_free_slot(visit) is None


# --- the day view ---


def test_day_view_shows_the_call_reason_and_slot(app):
    with app.app_context():
        aino, _, _, _ = flagged(key=KeyAccess.REGULAR_CLEANER)

    page = app.test_client().get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)

    assert "Soita asiakkaalle" in page
    assert "Avain on poissa olevalla siivoojalla" in page
    assert "Seuraava vapaa aika tutulla: ti 1.12. klo 8.00 · Aino Korhonen" in page


def test_absence_flash_counts_the_calls(app):
    with app.app_context():
        aino, _, _, _ = make_day(key=KeyAccess.REGULAR_CLEANER)
        form = {"cleaner_id": aino.id, "date": MONDAY.isoformat()}

    response = app.test_client().post("/absences", data=form, follow_redirects=True)

    assert "1 vaatii soiton asiakkaalle" in response.get_data(as_text=True)


# --- after the call: book the offered slot ---


def test_booking_moves_the_visit_to_the_slot_and_logs_it(app):
    with app.app_context():
        aino, _, _, visit = flagged(key=KeyAccess.REGULAR_CLEANER)

        slot = book_slot(visit)

        assert (slot.day, slot.start, slot.cleaner) == (TUESDAY, time(8), aino)
        assert (visit.day, visit.start, visit.cleaner) == (TUESDAY, time(8), aino)
        assert visit.status == Status.PLANNED
        [event] = events_of(EventKind.BOOKED)
        assert (event.to_cleaner, event.old_start) == (aino, time(10))
        assert event.summary == "Sovittu puhelimessa: siirretty tälle päivälle, Aino Korhonen"


def test_booking_needs_a_visit_that_needs_a_call(app):
    with app.app_context():
        aino, _, _, visit = make_day()
        mark_absent(aino, MONDAY)
        assert visit.status == Status.UNCOVERED

        assert book_slot(visit) is None
        assert visit.day == MONDAY


def test_booking_without_a_free_slot_changes_nothing(app):
    with app.app_context():
        aino, mikko, _, visit = flagged(mikko_busy=True)
        aino.active = False
        mikko.active = False
        db.session.commit()

        assert book_slot(visit) is None
        assert (visit.day, visit.status) == (MONDAY, Status.NEEDS_CALL)
        assert events_of(EventKind.BOOKED) == []


def test_booked_visit_stays_when_the_absence_is_cancelled(app):
    """The customer agreed to the new time on the phone, so it stands."""
    with app.app_context():
        aino, _, _, visit = flagged(key=KeyAccess.REGULAR_CLEANER)
        book_slot(visit)

        returned, _ = cancel_absence(aino, MONDAY)

        assert returned == []
        assert visit.day == TUESDAY


def test_book_button_moves_the_visit_and_says_where(app):
    with app.app_context():
        _, _, _, visit = flagged(key=KeyAccess.REGULAR_CLEANER)
        visit_id = visit.id
    client = app.test_client()
    page = client.get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)
    assert "Sovittu: siirrä tähän aikaan" in page

    response = client.post(f"/visits/{visit_id}/book-slot", follow_redirects=True)

    text = response.get_data(as_text=True)
    assert "Käynti siirretty: Perhe Testinen ti 1.12. klo 8.00, Aino Korhonen" in text


def test_book_button_for_a_visit_without_a_slot_says_so(app):
    with app.app_context():
        aino, mikko, _, visit = flagged(mikko_busy=True)
        aino.active = False
        mikko.active = False
        db.session.commit()
        visit_id = visit.id

    response = app.test_client().post(f"/visits/{visit_id}/book-slot", follow_redirects=True)

    assert "Siirto ei onnistunut" in response.get_data(as_text=True)


def test_book_unknown_visit_is_a_404(client):
    assert client.post("/visits/99999/book-slot").status_code == 404
