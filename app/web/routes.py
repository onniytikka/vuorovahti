"""Pages and the health check. The UI is in Finnish; the code is in English."""

from datetime import date, timedelta

from flask import Blueprint, abort, jsonify, render_template, request
from sqlalchemy import text

from app.extensions import db
from app.services.schedule import group_by_cleaner, next_day_with_visits, unassigned, visits_for_day
from app.services.times import finnish_date, helsinki_today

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
    raw_date = request.args.get("date")
    try:
        day = date.fromisoformat(raw_date) if raw_date else helsinki_today()
    except ValueError:
        abort(400, description="Päivämäärä pitää antaa muodossa VVVV-KK-PP.")

    visits = visits_for_day(day)
    return render_template(
        "day.html",
        day=day,
        day_label=finnish_date(day),
        previous_day=day - timedelta(days=1),
        next_day=day + timedelta(days=1),
        by_cleaner=group_by_cleaner(visits),
        unassigned=unassigned(visits),
        visit_count=len(visits),
        next_with_visits=None if visits else next_day_with_visits(day),
    )
