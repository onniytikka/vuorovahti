"""Pages and the health check. The UI is in Finnish; the code is in English."""

from datetime import date, timedelta

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import text

from app.extensions import db
from app.models import Cleaner, Visit, VisitStatus
from app.services.absences import cancel_absence, mark_absent
from app.services.calls import book_slot, calls_for_day
from app.services.demo import demo_day, restart_demo
from app.services.euros import day_euros, euro_label
from app.services.reassign import messages_for_day, reassign, send_messages
from app.services.schedule import (
    absent_cleaners,
    events_for_day,
    group_by_cleaner,
    next_day_with_visits,
    unassigned,
    visits_for_day,
)
from app.services.substitutes import familiar_only_customers, substitutes_for_day
from app.services.times import (
    finnish_date,
    finnish_time,
    helsinki_clock,
    helsinki_today,
    short_date,
)

web = Blueprint("web", __name__)


@web.get("/health")
def health():
    """Liveness + database check, used by Docker, CI and the hosting service."""
    try:
        db.session.execute(text("SELECT 1"))
        database = "ok"
    except Exception:  # any database failure means the service is unhealthy
        database = "unavailable"
    status = 200 if database == "ok" else 503
    return jsonify({"status": "ok" if status == 200 else "degraded", "database": database}), status


@web.get("/")
def day_view():
    """The supervisor's view of one day (?date=YYYY-MM-DD).

    Without a date this demo opens the day its story is on; a real deployment would show
    today. Evaluators may come days after the data was seeded.
    """
    story_day = demo_day()
    if request.args.get("date") is None and story_day is not None:
        return redirect(url_for("web.day_view", date=story_day.isoformat()))
    day = parse_day(request.args.get("date"))
    visits = visits_for_day(day)
    events = events_for_day(day)
    guarded = familiar_only_customers(day, visits)
    return render_template(
        "day.html",
        day=day,
        day_label=finnish_date(day),
        previous_day=day - timedelta(days=1),
        next_day=day + timedelta(days=1),
        by_cleaner=group_by_cleaner(visits),
        unassigned=unassigned(visits),
        suggestions=substitutes_for_day(day, visits, guarded),
        reassigned=[visit for visit in visits if visit.status == VisitStatus.REASSIGNED],
        messages=messages_for_day(visits, events),
        calls=calls_for_day(visits, guarded),
        guarded=guarded,
        money=day_euros(visits, events),
        euro_label=euro_label,
        visit_count=len(visits),
        next_with_visits=None if visits else next_day_with_visits(day),
        absent=absent_cleaners(day),
        events=events,
        demo_day=story_day,
        clock=helsinki_clock,
        short_date=short_date,
        finnish_time=finnish_time,
    )


@web.post("/absences")
def record_absence():
    """The supervisor marks a cleaner sick for a day (form on the day view)."""
    day = parse_day(request.form.get("date"))
    cleaner_id = request.form.get("cleaner_id", type=int)
    if cleaner_id is None:
        abort(400, description="Siivooja puuttuu.")
    cleaner = db.get_or_404(Cleaner, cleaner_id)
    uncovered = mark_absent(cleaner, day)
    if uncovered is None:
        flash(f"{cleaner.name} on jo merkitty poissaolevaksi tälle päivälle.", "error")
    else:
        visits = "käynti" if len(uncovered) == 1 else "käyntiä"
        message = f"{cleaner.name} merkitty poissaolevaksi, {len(uncovered)} {visits} "
        message += "ilman tekijää."
        calls = sum(1 for visit in uncovered if visit.status == VisitStatus.NEEDS_CALL)
        if calls:
            message += f" {calls} vaatii soiton asiakkaalle."
        flash(message)
    return redirect(url_for("web.day_view", date=day.isoformat()))


@web.post("/absences/cancel")
def cancel_absence_route():
    """The supervisor undoes a sick marking (e.g. pressed by mistake, or the cleaner is well)."""
    day = parse_day(request.form.get("date"))
    cleaner_id = request.form.get("cleaner_id", type=int)
    if cleaner_id is None:
        abort(400, description="Siivooja puuttuu.")
    cleaner = db.get_or_404(Cleaner, cleaner_id)
    result = cancel_absence(cleaner, day)
    if result is None:
        flash(f"{cleaner.name} ei ole merkitty poissaolevaksi tälle päivälle.", "error")
    else:
        returned, kept = result
        visits = "käynti" if len(returned) == 1 else "käyntiä"
        message = f"{cleaner.name} palasi töihin, {len(returned)} {visits} palautettu."
        if kept:
            message += f" {len(kept)} jäi sijaiselle, koska viesti on jo lähetetty."
        flash(message)
    return redirect(url_for("web.day_view", date=day.isoformat()))


@web.post("/messages/send")
def send_messages_route():
    """The supervisor confirms the day's reassignments; the customer messages go out."""
    day = parse_day(request.form.get("date"))
    sent = send_messages(day)
    if not sent:
        flash("Ei lähetettäviä viestejä.", "error")
    else:
        messages = "viesti" if len(sent) == 1 else "viestiä"
        flash(f"{len(sent)} {messages} lähetetty asiakkaille (simuloitu). Siirrot ovat lopullisia.")
    return redirect(url_for("web.day_view", date=day.isoformat()))


@web.post("/visits/<int:visit_id>/book-slot")
def book_slot_route(visit_id: int):
    """After calling the customer, the supervisor books the offered next free slot."""
    visit = db.get_or_404(Visit, visit_id)
    original_day = visit.day
    slot = book_slot(visit)
    if slot is None:
        flash("Siirto ei onnistunut: aikaa ei enää ole tai käynti on jo hoidettu.", "error")
    else:
        flash(
            f"Käynti siirretty: {visit.customer.name} {short_date(slot.day)} "
            f"klo {finnish_time(slot.start)}, {slot.cleaner.name}."
        )
    return redirect(url_for("web.day_view", date=original_day.isoformat()))


@web.post("/visits/<int:visit_id>/reassign")
def reassign_visit(visit_id: int):
    """The supervisor picks a suggested substitute for an uncovered visit (day view)."""
    visit = db.get_or_404(Visit, visit_id)
    cleaner_id = request.form.get("cleaner_id", type=int)
    if cleaner_id is None:
        abort(400, description="Siivooja puuttuu.")
    cleaner = db.get_or_404(Cleaner, cleaner_id)
    if reassign(visit, cleaner) is None:
        flash(
            "Siirto ei onnistunut: käynti on jo hoidettu tai siivooja ei enää sovi. "
            "Valitse uudelleen.",
            "error",
        )
        return redirect(url_for("web.day_view", date=visit.day.isoformat()))
    flash(f"Käynti siirretty: {visit.customer.name} → {cleaner.name}. Viesti asiakkaalle alla.")
    return redirect(
        url_for("web.day_view", date=visit.day.isoformat(), _anchor=f"message-{visit.id}")
    )


@web.post("/demo/reset")
def reset_demo():
    """Anyone trying the public demo can start the story over from today."""
    day = restart_demo(helsinki_today())
    flash("Demodata palautettu: tarina alkaa alusta tältä päivältä.")
    return redirect(url_for("web.day_view", date=day.isoformat()))


def parse_day(raw: str | None) -> date:
    """YYYY-MM-DD from a query string or form; missing means today in Helsinki."""
    try:
        return date.fromisoformat(raw) if raw else helsinki_today()
    except ValueError:
        abort(400, description="Päivämäärä pitää antaa muodossa VVVV-KK-PP.")
