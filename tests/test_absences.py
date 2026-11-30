from datetime import time, timedelta

from sqlalchemy import select

from app.extensions import db
from app.models import Absence, Cleaner, Customer, EventKind, Visit, VisitEvent, VisitStatus
from app.services.absences import mark_absent

from .conftest import MONDAY


def make_schedule():
    """Aino has two visits on MONDAY and one on Tuesday; Mikko has one on MONDAY."""
    aino = Cleaner(name="Aino Korhonen", area="Espoo", weekly_hours_max=30)
    mikko = Cleaner(name="Mikko Virtanen", area="Espoo", weekly_hours_max=37)
    # Free all day, so the freed visits have a substitute and stay "uncovered".
    liisa = Cleaner(name="Liisa Laine", area="Espoo", weekly_hours_max=37)
    customer = Customer(name="Perhe Testinen", area="Espoo", address="Esimerkkitie 1, Tapiola")
    visits = [
        Visit(customer=customer, cleaner=aino, day=MONDAY, start=time(8), duration_min=120,
              service="Ylläpitosiivous"),
        Visit(customer=customer, cleaner=aino, day=MONDAY, start=time(11), duration_min=120,
              service="Ylläpitosiivous"),
        Visit(customer=customer, cleaner=aino, day=MONDAY + timedelta(days=1), start=time(8),
              duration_min=120, service="Ylläpitosiivous"),
        Visit(customer=customer, cleaner=mikko, day=MONDAY, start=time(8), duration_min=120,
              service="Ylläpitosiivous"),
    ]  # fmt: skip
    db.session.add_all([aino, mikko, liisa, customer, *visits])
    db.session.commit()
    return aino, mikko, visits


def test_absent_cleaners_visits_that_day_become_uncovered(app):
    with app.app_context():
        aino, mikko, visits = make_schedule()

        changed = mark_absent(aino, MONDAY)

        assert changed == visits[:2]
        for visit in visits[:2]:
            assert visit.status == VisitStatus.UNCOVERED
            assert visit.cleaner_id is None


def test_other_days_and_other_cleaners_are_untouched(app):
    with app.app_context():
        aino, mikko, visits = make_schedule()

        mark_absent(aino, MONDAY)

        tuesday, mikkos = visits[2], visits[3]
        assert (tuesday.status, tuesday.cleaner) == (VisitStatus.PLANNED, aino)
        assert (mikkos.status, mikkos.cleaner) == (VisitStatus.PLANNED, mikko)


def test_absence_and_one_event_per_visit_are_logged(app):
    with app.app_context():
        aino, _, visits = make_schedule()

        mark_absent(aino, MONDAY)

        absence = db.session.scalars(select(Absence)).one()
        assert (absence.cleaner, absence.day) == (aino, MONDAY)
        events = db.session.scalars(select(VisitEvent).order_by(VisitEvent.visit_id)).all()
        assert [e.visit for e in events] == visits[:2]
        for event in events:
            assert event.kind == EventKind.CLEANER_ABSENT
            assert event.from_cleaner == aino
            assert event.to_cleaner is None
            assert event.happened_at is not None


def test_marking_the_same_absence_twice_changes_nothing(app):
    with app.app_context():
        aino, _, _ = make_schedule()
        mark_absent(aino, MONDAY)

        changed = mark_absent(aino, MONDAY)

        assert changed is None
        assert len(db.session.scalars(select(Absence)).all()) == 1
        assert len(db.session.scalars(select(VisitEvent)).all()) == 2


def test_posting_an_absence_redirects_to_the_day_with_the_log(app):
    with app.app_context():
        aino, _, _ = make_schedule()
        aino_id = aino.id
    client = app.test_client()

    response = client.post("/absences", data={"cleaner_id": aino_id, "date": MONDAY.isoformat()})
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/?date={MONDAY.isoformat()}")

    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "Aino Korhonen merkitty poissaolevaksi, 2 käyntiä ilman tekijää" in page
    assert "Ilman tekijää (2)" in page
    assert "Tapahtumat" in page
    assert "Aino Korhonen sairastui" in page


def test_posting_for_an_unknown_cleaner_is_a_404(client):
    response = client.post("/absences", data={"cleaner_id": 999, "date": MONDAY.isoformat()})

    assert response.status_code == 404


def test_posting_with_a_bad_date_is_a_400(app):
    with app.app_context():
        aino, _, _ = make_schedule()
        aino_id = aino.id
    client = app.test_client()

    response = client.post("/absences", data={"cleaner_id": aino_id, "date": "30.11.2026"})

    assert response.status_code == 400


def test_day_view_has_a_sick_button_per_working_cleaner(seeded):
    page = seeded.test_client().get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)

    assert 'action="/absences"' in page
    assert "Merkitse sairaaksi" in page
    assert "return confirm(" in page
    assert "Merkitäänkö Aino Korhonen sairaaksi" in page


def test_posting_without_a_cleaner_is_a_400(client):
    response = client.post("/absences", data={"date": MONDAY.isoformat()})

    assert response.status_code == 400


def test_marking_the_same_absence_again_says_so(app):
    with app.app_context():
        aino, _, _ = make_schedule()
        form = {"cleaner_id": aino.id, "date": MONDAY.isoformat()}
    client = app.test_client()
    client.post("/absences", data=form)

    response = client.post("/absences", data=form, follow_redirects=True)

    page = response.get_data(as_text=True)
    assert "Aino Korhonen on jo merkitty poissaolevaksi tälle päivälle" in page
    assert "flash-error" in page


def test_one_freed_visit_uses_the_singular(app):
    with app.app_context():
        _, mikko, _ = make_schedule()
        form = {"cleaner_id": mikko.id, "date": MONDAY.isoformat()}

    response = app.test_client().post("/absences", data=form, follow_redirects=True)

    assert "1 käynti ilman tekijää" in response.get_data(as_text=True)
