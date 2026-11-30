"""The demo around the app: where the story is, and starting it over."""

from datetime import date

from sqlalchemy import select

from app.extensions import db
from app.models import DemoInfo
from app.seed import reset_demo_data


def demo_day() -> date | None:
    """The day the seeded demo story is on, or None if there is no demo data."""
    return db.session.scalar(select(DemoInfo.demo_day).limit(1))


def restart_demo(today: date) -> date:
    """Replaces all data with a fresh demo whose story starts `today`; returns its day."""
    reset_demo_data(today)
    return demo_day()
