"""Configuration read from environment variables (12-factor style)."""

import os

LOCAL_DATABASE = "postgresql+psycopg://vuorovahti:vuorovahti@localhost:5433/vuorovahti"


def database_url(raw: str) -> str:
    """Hosting services hand out postgres:// URLs, but SQLAlchemy needs to be told to use
    the psycopg 3 driver, so both spellings are rewritten to postgresql+psycopg://."""
    for prefix in ("postgres://", "postgresql://"):
        if raw.startswith(prefix):
            return "postgresql+psycopg://" + raw[len(prefix) :]
    return raw


class Config:
    SQLALCHEMY_DATABASE_URI = database_url(os.environ.get("DATABASE_URL", LOCAL_DATABASE))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Signs the session cookie (used for flash messages). Set a real value when deployed.
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-not-secret")


class TestConfig(Config):
    TESTING = True
    # Tests default to an in-memory SQLite database so they run anywhere.
    # CI overrides this with a real PostgreSQL via TEST_DATABASE_URL.
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL", "sqlite:///:memory:")
