"""Reassigning an uncovered visit to a substitute, and the message for the customer."""

from datetime import time

from sqlalchemy import select

from app.extensions import db
from app.models import Cleaner, Customer, EventKind, Visit, VisitEvent, VisitStatus
from app.services.absences import mark_absent
from app.services.reassign import customer_message, reassign
from app.services.schedule import visits_for_day
from app.services.substitutes import substitutes_for_day

from .conftest import MONDAY


def make_sick_morning(mikko_busy_until=None):
    """Aino is sick; her 10:00 visit is uncovered. Mikko knows the home, Liisa is inactive.

    With `mikko_busy_until`, Mikko has an Espoo visit from 8:00 until then.
    """
    aino = Cleaner(name="Aino Korhonen", area="Espoo", weekly_hours_max=30)
    mikko = Cleaner(name="Mikko Virtanen", area="Espoo", weekly_hours_max=37)
    liisa = Cleaner(name="Liisa Laine", area="Espoo", weekly_hours_max=37, active=False)
    home = Customer(
        name="Perhe Testinen", area="Espoo", address="Esimerkkitie 1", notes="Kissa sisällä"
    )
    home.familiar_cleaners.extend([aino, mikko])
    visit = Visit(customer=home, cleaner=aino, day=MONDAY, start=time(10), duration_min=120,
                  service="Ylläpitosiivous")  # fmt: skip
    db.session.add_all([aino, mikko, liisa, home, visit])
    if mikko_busy_until:
        other = Customer(name="Perhe Muu", area="Espoo", address="Esimerkkitie 2")
        minutes = mikko_busy_until.hour * 60 + mikko_busy_until.minute - 8 * 60
        db.session.add(Visit(customer=other, cleaner=mikko, day=MONDAY, start=time(8),
                             duration_min=minutes, service="Ylläpitosiivous"))  # fmt: skip
    db.session.commit()
    mark_absent(aino, MONDAY)
    return aino, mikko, liisa, visit


def reassign_events(visit):
    query = select(VisitEvent).where(
        VisitEvent.visit_id == visit.id, VisitEvent.kind == EventKind.REASSIGNED
    )
    return list(db.session.scalars(query))


# --- reassign() ---


def test_reassign_gives_the_visit_to_the_substitute(app):
    with app.app_context():
        aino, mikko, _, visit = make_sick_morning()

        chosen = reassign(visit, mikko)

        assert chosen is not None
        assert visit.cleaner == mikko
        assert visit.status == VisitStatus.REASSIGNED
        assert visit.start == time(10)


def test_reassign_logs_who_took_over_from_whom(app):
    with app.app_context():
        aino, mikko, _, visit = make_sick_morning()

        reassign(visit, mikko)

        [event] = reassign_events(visit)
        assert (event.from_cleaner, event.to_cleaner) == (aino, mikko)
        assert event.old_start is None
        assert event.summary == "Sijaiseksi Mikko Virtanen"


def test_reassign_moves_the_start_when_the_ranking_did(app):
    with app.app_context():
        _, mikko, _, visit = make_sick_morning(mikko_busy_until=time(9, 45))

        reassign(visit, mikko)

        [event] = reassign_events(visit)
        assert visit.start == time(10, 15)  # 9:45 + 30 min travel in the same area
        assert event.old_start == time(10)
        assert event.summary == "Sijaiseksi Mikko Virtanen, alkaa 10.00 → 10.15"


def test_ineligible_cleaner_is_refused_and_nothing_changes(app):
    with app.app_context():
        _, _, liisa, visit = make_sick_morning()

        assert reassign(visit, liisa) is None

        assert visit.status == VisitStatus.UNCOVERED
        assert visit.cleaner is None
        assert reassign_events(visit) == []


def test_absent_cleaner_cannot_take_back_their_own_visit(app):
    with app.app_context():
        aino, _, _, visit = make_sick_morning()

        assert reassign(visit, aino) is None


def test_second_reassign_of_the_same_visit_is_refused(app):
    """A double click or a stale page must not log the move twice."""
    with app.app_context():
        _, mikko, _, visit = make_sick_morning()
        reassign(visit, mikko)

        assert reassign(visit, mikko) is None

        assert len(reassign_events(visit)) == 1


# --- customer_message(): plain objects, no database ---


def message_for(knows_home=True, old_start=None, notes="Kissa sisällä"):
    aino = Cleaner(name="Aino Korhonen", area="Espoo", weekly_hours_max=30)
    mikko = Cleaner(name="Mikko Virtanen", area="Espoo", weekly_hours_max=37)
    home = Customer(name="Perhe Testinen", area="Espoo", address="Esimerkkitie 1", notes=notes)
    home.familiar_cleaners.append(aino)
    if knows_home:
        home.familiar_cleaners.append(mikko)
    visit = Visit(customer=home, cleaner=mikko, day=MONDAY, start=time(10, 15),
                  duration_min=120, service="Ylläpitosiivous")  # fmt: skip
    event = VisitEvent(
        visit=visit,
        kind=EventKind.REASSIGNED,
        from_cleaner=aino,
        to_cleaner=mikko,
        old_start=old_start,
    )
    return customer_message(visit, event)


def test_message_says_who_is_sick_and_who_comes_when():
    message = message_for()

    assert "siivoojanne Aino on sairastunut" in message
    assert "maanantaina 30.11. klo 10.15" in message
    assert "Mikko Virtanen" in message


def test_message_reassures_when_the_substitute_knows_the_home():
    assert "joka on käynyt teillä ennenkin" in message_for(knows_home=True)
    assert "ennenkin" not in message_for(knows_home=False)


def test_message_mentions_a_moved_start_only_when_it_moved():
    assert "Aloitusaika muuttuu klo 10.00 → 10.15" in message_for(old_start=time(10))
    assert "Aloitusaika" not in message_for(old_start=None)


def test_message_confirms_the_customers_notes_were_passed_on():
    assert "Kissa sisällä" in message_for(notes="Kissa sisällä")
    assert "Ohjeenne" not in message_for(notes="")


# --- the route ---


def first_reassignable(app):
    """Marks Aino sick on the seeded demo day; returns (visit id, best substitute's id)."""
    with app.app_context():
        aino = db.session.scalar(select(Cleaner).where(Cleaner.name == "Aino Korhonen"))
        mark_absent(aino, MONDAY)
        suggestions = substitutes_for_day(MONDAY, visits_for_day(MONDAY))
        visit_id, options = next((v, o) for v, o in suggestions.items() if o)
        return visit_id, options[0].cleaner.id


def test_reassign_button_moves_the_visit_and_shows_the_message(seeded):
    client = seeded.test_client()
    visit_id, cleaner_id = first_reassignable(seeded)

    response = client.post(f"/visits/{visit_id}/reassign", data={"cleaner_id": cleaner_id})

    assert response.status_code == 302
    page = client.get(response.location).get_data(as_text=True)
    assert "Käynti siirretty" in page
    assert "Viesti asiakkaalle" in page
    assert "on sairastunut" in page


def test_reassigning_twice_shows_an_error(seeded):
    client = seeded.test_client()
    visit_id, cleaner_id = first_reassignable(seeded)
    client.post(f"/visits/{visit_id}/reassign", data={"cleaner_id": cleaner_id})

    response = client.post(
        f"/visits/{visit_id}/reassign", data={"cleaner_id": cleaner_id}, follow_redirects=True
    )

    assert "Siirto ei onnistunut" in response.get_data(as_text=True)


def test_reassign_unknown_visit_is_a_404(seeded):
    response = seeded.test_client().post("/visits/99999/reassign", data={"cleaner_id": 1})

    assert response.status_code == 404


def test_reassign_without_a_cleaner_is_a_400(seeded):
    visit_id, _ = first_reassignable(seeded)

    response = seeded.test_client().post(f"/visits/{visit_id}/reassign", data={})

    assert response.status_code == 400
