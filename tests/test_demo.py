"""The demo around the app: the remembered demo day, the guide, and resetting the data."""

from datetime import date, time

from sqlalchemy import select

from app.extensions import db
from app.models import Absence, Cleaner, Visit, VisitStatus
from app.services.absences import mark_absent
from app.services.calls import book_slot
from app.services.demo import demo_day
from app.services.reassign import reassign
from app.services.schedule import visits_for_day

from .conftest import MONDAY

TUESDAY = date(2026, 12, 1)


def test_seed_remembers_the_demo_day(seeded):
    with seeded.app_context():
        assert demo_day() == MONDAY


def test_no_demo_day_without_data(app):
    with app.app_context():
        assert demo_day() is None


def test_front_page_opens_the_demo_day(seeded):
    """Evaluators may come days later: the story is on the seeded day, not today."""
    response = seeded.test_client().get("/")

    assert response.status_code == 302
    assert response.location.endswith(f"/?date={MONDAY.isoformat()}")


def test_front_page_without_data_shows_today(client):
    assert client.get("/").status_code == 200


def test_guide_shows_on_the_demo_day_only(seeded):
    client = seeded.test_client()

    demo = client.get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)
    other = client.get(f"/?date={TUESDAY.isoformat()}").get_data(as_text=True)

    assert "Näin kokeilet" in demo
    assert "Kaikki tiedot ovat kuvitteellisia" in demo
    assert "Näin kokeilet" not in other
    assert "Avaa demopäivä" in other


def test_reset_restores_the_demo_and_opens_it(seeded):
    client = seeded.test_client()
    with seeded.app_context():
        aino = db.session.scalar(select(Cleaner).where(Cleaner.name == "Aino Korhonen"))
        mark_absent(aino, MONDAY)

    response = client.post("/demo/reset", follow_redirects=True)

    page = response.get_data(as_text=True)
    assert "Demodata palautettu" in page
    with seeded.app_context():
        assert db.session.scalars(select(Absence)).all() == []
        assert demo_day() is not None
        assert db.session.scalar(select(Visit).where(Visit.day == demo_day())) is not None


def test_reset_needs_a_post(seeded):
    assert seeded.test_client().get("/demo/reset").status_code == 405


def test_header_has_the_reset_button(seeded):
    page = seeded.test_client().get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)

    assert 'action="/demo/reset"' in page
    assert "Palauta demodata" in page


def test_footer_names_the_owner(seeded):
    """The public demo is what evaluators see, so it carries the copyright notice too."""
    page = seeded.test_client().get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)

    assert "© 2026 Onni Tikka, kaikki oikeudet pidätetään" in page


def test_guide_story_runs_end_to_end(seeded):
    """The steps in the guide box, in order, on the seeded data."""
    with seeded.app_context():
        by_name = {c.name: c for c in db.session.scalars(select(Cleaner))}
        aino, mikko = by_name["Aino Korhonen"], by_name["Mikko Virtanen"]

        mark_absent(aino, MONDAY)
        visits = {v.start: v for v in visits_for_day(MONDAY) if v.cleaner_id is None}
        assert reassign(visits[time(8, 30)], mikko) is not None  # 2. familiar Mikko
        assert visits[time(11, 30)].status == VisitStatus.UNCOVERED  # 3. a stranger may go
        assert visits[time(14, 30)].status == VisitStatus.NEEDS_CALL  # 4. key with Aino
        assert book_slot(visits[time(14, 30)]).cleaner == aino  # 4. booked after the call

        mark_absent(mikko, MONDAY)  # 6. the continuity guard
        unassigned = [v for v in visits_for_day(MONDAY) if v.cleaner_id is None]
        guarded = next(v for v in unassigned if v.start == time(14))
        assert guarded.status == VisitStatus.NEEDS_CALL
