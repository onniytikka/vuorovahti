from datetime import UTC, datetime

from app.services.times import helsinki_clock


def test_utc_moment_is_shown_in_helsinki_time():
    # 30.11. is winter time: Helsinki is UTC+2.
    assert helsinki_clock(datetime(2026, 11, 30, 7, 5, tzinfo=UTC)) == "9.05"


def test_naive_moment_from_sqlite_is_treated_as_utc():
    assert helsinki_clock(datetime(2026, 11, 30, 7, 5)) == "9.05"
