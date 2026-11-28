from datetime import date

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.seed import reset_demo_data

# A fixed Monday, so tests don't depend on what day they run.
MONDAY = date(2026, 11, 30)


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def seeded(app):
    """App with the fictional demo schedule, starting on MONDAY, loaded."""
    with app.app_context():
        reset_demo_data(MONDAY, days=5)
    return app
