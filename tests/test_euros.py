"""The day's euros: revenue at risk, revenue saved, and the cost of extra driving."""

from datetime import time
from decimal import Decimal

from sqlalchemy import select

from app.extensions import db
from app.models import Cleaner, Customer, EventKind, KeyAccess, Visit, VisitEvent, VisitStatus
from app.services.absences import mark_absent
from app.services.euros import day_euros, euro_label, visit_revenue
from app.services.reassign import reassign
from app.services.substitutes import detour_minutes

from .conftest import MONDAY


def visit(status=VisitStatus.PLANNED, minutes=120, area="Espoo", start=time(10)):
    home = Customer(name="Perhe Testinen", area=area, address="Esimerkkitie 1")
    return Visit(id=None, customer=home, day=MONDAY, start=start, duration_min=minutes,
                 service="Ylläpitosiivous", status=status)  # fmt: skip


# --- visit_revenue() ---


def test_revenue_is_hours_times_price_plus_the_visit_fee_without_vat():
    assert visit_revenue(visit(minutes=120)) == Decimal("118.64")  # 2 × 54.18 + 10.28
    assert visit_revenue(visit(minutes=90)) == Decimal("91.55")  # 1.5 × 54.18 + 10.28


# --- day_euros() ---


def test_at_risk_saved_and_calls_by_status():
    visits = [
        visit(VisitStatus.UNCOVERED),
        visit(VisitStatus.NEEDS_CALL),
        visit(VisitStatus.REASSIGNED, minutes=90),
        visit(VisitStatus.PLANNED),
    ]

    euros = day_euros(visits, events=[])

    assert euros.at_risk == Decimal("237.28")  # 2 × 118.64
    assert euros.saved == Decimal("91.55")
    assert euros.calls == 1
    assert euros.total == Decimal("328.83")  # at risk + saved


def test_extra_driving_costs_the_wage_for_the_logged_detours():
    reassigned = [visit(VisitStatus.REASSIGNED) for _ in range(3)]
    for number, item in enumerate(reassigned, 1):
        item.id = number
    events = [
        VisitEvent(visit_id=1, kind=EventKind.REASSIGNED, extra_travel_min=30),
        VisitEvent(visit_id=2, kind=EventKind.REASSIGNED, extra_travel_min=15),
        # saved before extra_travel_min existed: counts as no extra driving
        VisitEvent(visit_id=3, kind=EventKind.REASSIGNED, extra_travel_min=None),
        VisitEvent(visit_id=2, kind=EventKind.CLEANER_ABSENT),
    ]

    euros = day_euros(reassigned, events)

    assert euros.extra_minutes == 45
    assert euros.extra_driving == Decimal("15.75")  # 45 min × 21 €/h


def test_a_quiet_day_has_nothing_to_show():
    euros = day_euros([visit(VisitStatus.PLANNED)], events=[])

    assert not euros.has_activity


def test_euro_label_is_whole_euros_the_finnish_way():
    assert euro_label(Decimal("1234.50")) == "1 235 €"
    assert euro_label(Decimal("91.49")) == "91 €"


# --- detour_minutes(): plain objects, no database ---


def at(area, start, minutes=60):
    return visit(area=area, start=start, minutes=minutes)


SUBSTITUTE = Cleaner(name="Mikko Virtanen", area="Espoo", weekly_hours_max=37)


def test_detour_on_an_empty_day_is_the_round_trip_from_home():
    assert detour_minutes(SUBSTITUTE, visit(), time(10), busy=[]) == 60  # 30 there + 30 back


def test_detour_between_two_visits_is_the_extra_over_driving_straight():
    before = at("Espoo", time(8))
    after = at("Vantaa", time(13))

    # Espoo→Espoo 30 + Espoo→Vantaa 60 − Espoo→Vantaa 60
    assert detour_minutes(SUBSTITUTE, visit(), time(10), busy=[after, before]) == 30


def test_detour_after_the_last_visit_ends_at_home():
    before = at("Helsinki länsi", time(8))

    # Helsinki länsi→Espoo 45 + Espoo→home (Espoo) 30 − Helsinki länsi→home 45
    assert detour_minutes(SUBSTITUTE, visit(), time(10), busy=[before]) == 30


# --- stored when reassigning, shown on the day view ---


def make_sick_day():
    aino = Cleaner(name="Aino Korhonen", area="Espoo", weekly_hours_max=30)
    mikko = Cleaner(name="Mikko Virtanen", area="Espoo", weekly_hours_max=37)
    home = Customer(name="Perhe Testinen", area="Espoo", address="Esimerkkitie 1")
    locked = Customer(name="Perhe Avain", area="Espoo", address="Esimerkkitie 2",
                      key_access=KeyAccess.REGULAR_CLEANER)  # fmt: skip
    home.familiar_cleaners.append(mikko)
    first = Visit(customer=home, cleaner=aino, day=MONDAY, start=time(10), duration_min=120,
                  service="Ylläpitosiivous")  # fmt: skip
    second = Visit(customer=locked, cleaner=aino, day=MONDAY, start=time(14), duration_min=120,
                   service="Ylläpitosiivous")  # fmt: skip
    db.session.add_all([aino, mikko, home, locked, first, second])
    db.session.commit()
    mark_absent(aino, MONDAY)
    return mikko, first


def test_reassign_stores_the_substitutes_detour(app):
    with app.app_context():
        mikko, first = make_sick_day()

        reassign(first, mikko)

        event = db.session.scalar(select(VisitEvent).where(VisitEvent.kind == EventKind.REASSIGNED))
        assert event.extra_travel_min == 60  # Mikko's day was empty: home → customer → home


def test_day_view_shows_the_euro_panel(app):
    with app.app_context():
        mikko, first = make_sick_day()
        reassign(first, mikko)

    page = app.test_client().get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)

    assert "Vaarassa nyt" in page
    assert "119 €" in page  # at risk: the locked visit; saved: the first, same amount
    assert "Pelastettu <strong>119 €</strong> / 237 €" in page
    assert "Soitettavia 1" in page
    assert "Lisäajo 21 €" in page  # 60 min × 21 €/h
    assert "Demo-oletukset" in page


def test_day_view_hides_the_panel_on_a_quiet_day(seeded):
    page = seeded.test_client().get(f"/?date={MONDAY.isoformat()}").get_data(as_text=True)

    assert "Vaarassa nyt" not in page
