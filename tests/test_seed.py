from collections import defaultdict
from datetime import date, datetime

from sqlalchemy import func, inspect, select

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import Cleaner, Visit
from app.seed import build_demo_data, working_days

from .conftest import MONDAY


def test_working_days_skip_weekends():
    friday = date(2026, 12, 4)

    days = working_days(friday, 3)

    assert days == [date(2026, 12, 4), date(2026, 12, 7), date(2026, 12, 8)]


def test_demo_data_is_deterministic():
    first = build_demo_data(MONDAY, days=3)[2]
    second = build_demo_data(MONDAY, days=3)[2]

    assert [(v.day, v.start, v.duration_min) for v in first] == [
        (v.day, v.start, v.duration_min) for v in second
    ]


def test_no_cleaner_has_overlapping_visits():
    _, _, visits = build_demo_data(MONDAY, days=5)
    per_cleaner_day = defaultdict(list)
    for visit in visits:
        per_cleaner_day[(visit.cleaner.name, visit.day)].append(visit)

    for day_visits in per_cleaner_day.values():
        day_visits.sort(key=lambda v: v.start)
        for earlier, later in zip(day_visits, day_visits[1:], strict=False):
            assert datetime.combine(later.day, later.start) >= datetime.combine(
                earlier.day, earlier.end
            )


def test_weekly_hours_stay_within_each_cleaners_limit():
    _, _, visits = build_demo_data(MONDAY, days=5)  # exactly one working week
    minutes = defaultdict(int)
    limits = {}
    for visit in visits:
        minutes[visit.cleaner.name] += visit.duration_min
        limits[visit.cleaner.name] = visit.cleaner.weekly_hours_max

    for name, total in minutes.items():
        assert total <= limits[name] * 60


def test_regular_cleaner_knows_the_customer():
    _, _, visits = build_demo_data(MONDAY, days=5)

    for visit in visits:
        assert visit.cleaner in visit.customer.familiar_cleaners


def test_seed_command_resets_and_if_empty_keeps_existing_data():
    app = create_app(TestConfig)
    runner = app.test_cli_runner()
    with app.app_context():
        db.create_all()

    first = runner.invoke(args=["seed", "--days", "2"])
    again = runner.invoke(args=["seed", "--days", "2"])
    skipped = runner.invoke(args=["seed", "--if-empty"])

    assert first.exit_code == 0 and again.exit_code == 0
    assert "nothing to do" in skipped.output
    with app.app_context():
        # Reseeding replaced the data instead of adding a second copy.
        assert db.session.scalar(select(func.count(Cleaner.id))) == 8
        assert db.session.scalar(select(func.count(Visit.id))) > 0
        db.session.remove()
        db.drop_all()


def test_init_db_creates_tables_and_is_safe_to_rerun():
    app = create_app(TestConfig)
    runner = app.test_cli_runner()

    first = runner.invoke(args=["init-db"])
    second = runner.invoke(args=["init-db"])

    assert first.exit_code == 0 and second.exit_code == 0
    with app.app_context():
        assert "visits" in inspect(db.engine).get_table_names()
        db.drop_all()
