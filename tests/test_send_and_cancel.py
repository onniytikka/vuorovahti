"""Sending the customer messages (final), and cancelling an absence (undoes what isn't)."""

from datetime import time

from sqlalchemy import select

from app.extensions import db
from app.models import Absence, Cleaner, Customer, EventKind, Visit, VisitEvent, VisitStatus
from app.services.absences import cancel_absence, mark_absent
from app.services.reassign import reassign, send_messages

from .conftest import MONDAY


def make_sick_day(*starts, mikko_busy_until=None):
    """Aino has a 60-minute visit at each of `starts`, each to a different Espoo home that
    Mikko also knows; then she is marked sick. With `mikko_busy_until`, Mikko has an Espoo
    visit from 8:00 until then."""
    aino = Cleaner(name="Aino Korhonen", area="Espoo", weekly_hours_max=30)
    mikko = Cleaner(name="Mikko Virtanen", area="Espoo", weekly_hours_max=37)
    visits = []
    for number, start in enumerate(starts, 1):
        home = Customer(name=f"Perhe {number}", area="Espoo", address=f"Esimerkkitie {number}")
        home.familiar_cleaners.extend([aino, mikko])
        visits.append(Visit(customer=home, cleaner=aino, day=MONDAY, start=start,
                            duration_min=60, service="Ylläpitosiivous"))  # fmt: skip
    db.session.add_all([aino, mikko, *visits])
    if mikko_busy_until:
        other = Customer(name="Perhe Muu", area="Espoo", address="Muutie 1")
        minutes = mikko_busy_until.hour * 60 + mikko_busy_until.minute - 8 * 60
        db.session.add(Visit(customer=other, cleaner=mikko, day=MONDAY, start=time(8),
                             duration_min=minutes, service="Ylläpitosiivous"))  # fmt: skip
    db.session.commit()
    mark_absent(aino, MONDAY)
    return aino, mikko, visits


def events_of(kind):
    return list(db.session.scalars(select(VisitEvent).where(VisitEvent.kind == kind)))


# --- send_messages() ---


def test_sending_finalises_reassigned_visits_and_logs_it(app):
    with app.app_context():
        _, mikko, (first, second) = make_sick_day(time(10), time(13))
        reassign(first, mikko)

        sent = send_messages(MONDAY)

        assert sent == [first]
        assert first.message_sent_at is not None
        assert second.message_sent_at is None  # still uncovered: nothing to send
        [event] = events_of(EventKind.MESSAGE_SENT)
        assert (event.visit, event.to_cleaner) == (first, mikko)
        assert event.summary == "Viesti lähetetty asiakkaalle"


def test_sending_again_sends_nothing(app):
    with app.app_context():
        _, mikko, (visit,) = make_sick_day(time(10))
        reassign(visit, mikko)
        send_messages(MONDAY)

        assert send_messages(MONDAY) == []

        assert len(events_of(EventKind.MESSAGE_SENT)) == 1


# --- cancel_absence() ---


def test_cancel_gives_uncovered_visits_back(app):
    with app.app_context():
        aino, _, (visit,) = make_sick_day(time(10))

        returned, kept = cancel_absence(aino, MONDAY)

        assert (returned, kept) == ([visit], [])
        assert (visit.cleaner, visit.status) == (aino, VisitStatus.PLANNED)
        assert db.session.scalars(select(Absence)).all() == []
        [event] = events_of(EventKind.CLEANER_BACK)
        assert (event.from_cleaner, event.to_cleaner) == (None, aino)
        assert event.summary == "Aino Korhonen palasi, käynti palautettu"


def test_cancel_takes_back_an_unsent_reassignment_at_the_original_start(app):
    with app.app_context():
        aino, mikko, (visit,) = make_sick_day(time(10), mikko_busy_until=time(9, 45))
        reassign(visit, mikko)
        assert visit.start == time(10, 15)

        returned, kept = cancel_absence(aino, MONDAY)

        assert (returned, kept) == ([visit], [])
        assert (visit.cleaner, visit.status, visit.start) == (aino, VisitStatus.PLANNED, time(10))
        [event] = events_of(EventKind.CLEANER_BACK)
        assert (event.from_cleaner, event.to_cleaner) == (mikko, aino)


def test_cancel_leaves_sent_visits_with_the_substitute(app):
    """The customer has already been told who comes, so the change stands."""
    with app.app_context():
        aino, mikko, (sent, unsent) = make_sick_day(time(10), time(13))
        reassign(sent, mikko)
        send_messages(MONDAY)

        returned, kept = cancel_absence(aino, MONDAY)

        assert (returned, kept) == ([unsent], [sent])
        assert (sent.cleaner, sent.status) == (mikko, VisitStatus.REASSIGNED)


def test_cancel_without_an_absence_changes_nothing(app):
    with app.app_context():
        aino, _, _ = make_sick_day(time(10))
        cancel_absence(aino, MONDAY)

        assert cancel_absence(aino, MONDAY) is None

        assert len(events_of(EventKind.CLEANER_BACK)) == 1


def test_cleaner_can_be_marked_sick_again_after_a_cancel(app):
    with app.app_context():
        aino, _, (visit,) = make_sick_day(time(10))
        cancel_absence(aino, MONDAY)

        assert mark_absent(aino, MONDAY) == [visit]


# --- routes ---


def test_send_button_marks_messages_sent(app):
    with app.app_context():
        _, mikko, (visit,) = make_sick_day(time(10))
        reassign(visit, mikko)
    client = app.test_client()

    response = client.post("/messages/send", data={"date": MONDAY.isoformat()})

    assert response.status_code == 302
    page = client.get(response.location).get_data(as_text=True)
    assert "1 viesti lähetetty" in page
    assert "Lähetetty klo" in page


def test_send_with_nothing_to_send_says_so(app):
    with app.app_context():
        make_sick_day(time(10))

    response = app.test_client().post(
        "/messages/send", data={"date": MONDAY.isoformat()}, follow_redirects=True
    )

    assert "Ei lähetettäviä viestejä" in response.get_data(as_text=True)


def test_cancel_button_returns_visits_and_reports_what_stayed(app):
    with app.app_context():
        aino, mikko, (sent, _) = make_sick_day(time(10), time(13))
        reassign(sent, mikko)
        send_messages(MONDAY)
        form = {"cleaner_id": aino.id, "date": MONDAY.isoformat()}
    client = app.test_client()
    day_page = client.get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)
    assert "Peru sairastuminen" in day_page
    assert "Perutaanko sairastuminen: Aino Korhonen?" in day_page
    # The cancel form sits in the summary; a <p> can't hold a form (browsers end the
    # paragraph at it and the button drops to its own line), so the summary is a <div>.
    assert '<div class="summary">' in day_page

    response = client.post("/absences/cancel", data=form, follow_redirects=True)

    page = response.get_data(as_text=True)
    assert "Aino Korhonen palasi töihin, 1 käynti palautettu" in page
    assert "1 jäi sijaiselle, koska viesti on jo lähetetty" in page


def test_cancel_for_a_cleaner_who_is_not_absent_says_so(app):
    with app.app_context():
        _, mikko, _ = make_sick_day(time(10))
        form = {"cleaner_id": mikko.id, "date": MONDAY.isoformat()}

    response = app.test_client().post("/absences/cancel", data=form, follow_redirects=True)

    assert "Mikko Virtanen ei ole merkitty poissaolevaksi" in response.get_data(as_text=True)
