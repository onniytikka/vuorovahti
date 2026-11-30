"""Pages and the health check. The UI is in Finnish; the code is in English."""

from datetime import date, timedelta

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import text

from app.extensions import db
from app.models import Cleaner
from app.services.absences import mark_absent
from app.services.schedule import (
    absent_cleaners,
    events_for_day,
    group_by_cleaner,
    next_day_with_visits,
    unassigned,
    visits_for_day,
)
from app.services.substitutes import substitutes_for_day
from app.services.times import finnish_date, helsinki_clock, helsinki_today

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
    """The supervisor's view of one day (?date=YYYY-MM-DD, default today in Helsinki)."""
    day = parse_day(request.args.get("date"))
    visits = visits_for_day(day)
    return render_template(
        "day.html",
        day=day,
        day_label=finnish_date(day),
        previous_day=day - timedelta(days=1),
        next_day=day + timedelta(days=1),
        by_cleaner=group_by_cleaner(visits),
        unassigned=unassigned(visits),
        suggestions=substitutes_for_day(day, visits),
        visit_count=len(visits),
        next_with_visits=None if visits else next_day_with_visits(day),
        absent=absent_cleaners(day),
        events=events_for_day(day),
        clock=helsinki_clock,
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
        flash(f"{cleaner.name} merkitty poissaolevaksi, {len(uncovered)} {visits} ilman tekijää.")
    return redirect(url_for("web.day_view", date=day.isoformat()))


def parse_day(raw: str | None) -> date:
    """YYYY-MM-DD from a query string or form; missing means today in Helsinki."""
    try:
        return date.fromisoformat(raw) if raw else helsinki_today()
    except ValueError:
        abort(400, description="Päivämäärä pitää antaa muodossa VVVV-KK-PP.")
