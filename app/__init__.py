"""Vuorovahti: a browser demo of daily supervision for a home-cleaning company."""

from flask import Flask

from app.config import Config
from app.extensions import db


def create_app(config: type[Config] = Config) -> Flask:
    """Application factory: builds a configured Flask app.

    Tests call this with TestConfig to get their own app and database.
    """
    app = Flask(__name__)
    app.config.from_object(config)

    db.init_app(app)

    from app.web.routes import web

    app.register_blueprint(web)

    from app.cli import init_db_command, seed_command

    app.cli.add_command(init_db_command)
    app.cli.add_command(seed_command)

    from app import models  # noqa: F401  (registers the models with SQLAlchemy)

    # Tables are created by `flask init-db`, not here: every gunicorn worker runs this
    # factory, and concurrent CREATE TABLE statements collide on PostgreSQL.
    return app
