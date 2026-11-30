"""What the morning costs and saves in euros. Demo assumptions, labelled as such in the UI.

Prices follow a typical home-cleaning price list: 68 €/h and a 12.90 € visit fee, both
including VAT 25.5 %. Revenue is shown without VAT, so the constants are those divided by
1.255. The driving wage is an estimated hourly labour cost for a cleaner.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.models import EventKind, Visit, VisitEvent, VisitStatus
from app.services.history import latest_by_visit

HOURLY_EXCL_VAT = Decimal("54.18")  # 68 €/h / 1.255
VISIT_FEE_EXCL_VAT = Decimal("10.28")  # 12.90 € / 1.255
DRIVING_WAGE_PER_H = Decimal("21")

CENT = Decimal("0.01")


@dataclass
class DayEuros:
    at_risk: Decimal  # uncovered and needs_call visits: nobody is going yet
    saved: Decimal  # reassigned visits: revenue kept thanks to a substitute
    calls: int  # needs_call visits: customers to phone
    extra_minutes: int  # substitutes' detours
    extra_driving: Decimal  # those minutes at the driving wage

    @property
    def total(self) -> Decimal:
        """Everything the day's absences put at risk, saved or not."""
        return self.at_risk + self.saved

    @property
    def has_activity(self) -> bool:
        return bool(self.at_risk or self.saved)


def visit_revenue(visit: Visit) -> Decimal:
    """Hours x hourly price + visit fee, without VAT, to the cent."""
    hours = Decimal(visit.duration_min) / 60
    return (hours * HOURLY_EXCL_VAT + VISIT_FEE_EXCL_VAT).quantize(CENT, ROUND_HALF_UP)


def day_euros(visits: list[Visit], events: list[VisitEvent]) -> DayEuros:
    """The euro panel for one day. `visits` are the day's, `events` the day's log entries
    newest first (as events_for_day() returns them).

    Extra driving is read from the reassignment events (see reassign()), counting only the
    latest one per visit that is still reassigned: a cancelled move costs nothing.
    """
    at_risk_statuses = (VisitStatus.UNCOVERED, VisitStatus.NEEDS_CALL)
    at_risk = sum((visit_revenue(v) for v in visits if v.status in at_risk_statuses), Decimal(0))
    reassigned = [v for v in visits if v.status == VisitStatus.REASSIGNED]
    saved = sum((visit_revenue(v) for v in reassigned), Decimal(0))
    calls = sum(1 for v in visits if v.status == VisitStatus.NEEDS_CALL)

    latest = latest_by_visit(events, EventKind.REASSIGNED)
    extra_minutes = sum(latest[v.id].extra_travel_min or 0 for v in reassigned if v.id in latest)
    extra_driving = (Decimal(extra_minutes) * DRIVING_WAGE_PER_H / 60).quantize(CENT, ROUND_HALF_UP)
    return DayEuros(at_risk, saved, calls, extra_minutes, extra_driving)


def euro_label(amount: Decimal) -> str:
    """Whole euros the Finnish way: 1234.50 -> '1 235 €' (non-breaking spaces)."""
    whole = int(amount.quantize(Decimal(1), ROUND_HALF_UP))
    return f"{whole:,}".replace(",", "\u00a0") + "\u00a0€"
