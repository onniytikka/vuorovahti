from collections import defaultdict
from datetime import date, datetime

from sqlalchemy import func, inspect, select

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import Cleaner, KeyAccess, Visit, VisitStatus
from app.seed import PART_TIME_LATE_START, build_demo_data, working_days
from app.services.absences import mark_absent
from app.services.calls import next_free_slot
from app.services.schedule import visits_for_day
from app.services.substitutes import substitutes_for_day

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

    # From MONDAY on; PAST_VISITS before it include a stranger on purpose (continuity guard).
    for visit in visits:
        if visit.day >= MONDAY:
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


def test_demo_day_tells_the_story_when_aino_is_sick(seeded):
    """The two-minute demo (docs/PLAN.md): one visit with a familiar substitute, one with
    only strangers free, one where the key is with Aino so nobody can go."""
    with seeded.app_context():
        aino = db.session.scalars(select(Cleaner).where(Cleaner.name == "Aino Korhonen")).one()
        mark_absent(aino, MONDAY)
        visits = visits_for_day(MONDAY)
        suggestions = substitutes_for_day(MONDAY, visits)

        uncovered = [v for v in visits if v.status == VisitStatus.UNCOVERED]
        needs_call = [v for v in visits if v.status == VisitStatus.NEEDS_CALL]
        assert len(uncovered) == 2
        familiar, strangers_only = (suggestions[v.id] for v in uncovered)

        assert familiar[0].cleaner.name == "Mikko Virtanen"
        assert "Käynyt täällä ennenkin" in familiar[0].reasons
        assert strangers_only
        assert all("Käynyt täällä ennenkin" not in s.reasons for s in strangers_only)
        [key_with_aino] = needs_call
        assert key_with_aino.customer.key_access == KeyAccess.REGULAR_CLEANER
        assert next_free_slot(key_with_aino).cleaner == aino


def test_seed_has_a_stranger_visit_before_the_demo_day():
    """The continuity guard needs history: some customer's last visit was by a stranger."""
    _, _, visits = build_demo_data(MONDAY, days=5)

    past = [v for v in visits if v.day < MONDAY]

    assert any(v.cleaner not in v.customer.familiar_cleaners for v in past)
    assert any(v.cleaner in v.customer.familiar_cleaners for v in past)


def test_part_timers_leave_gaps_for_substitutes():
    _, _, visits = build_demo_data(MONDAY, days=5)

    afternoon_starts = {
        (v.cleaner.name, v.day)
        for v in visits
        if v.cleaner.weekly_hours_max < 30 and v.start >= PART_TIME_LATE_START
    }

    assert afternoon_starts, "part-timers should sometimes start their day late"
