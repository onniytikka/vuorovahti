"""Command-line tasks: `flask init-db` and `flask seed`."""

import click
from flask.cli import with_appcontext

from app.extensions import db
from app.models import Cleaner
from app.seed import reset_demo_data
from app.services.times import helsinki_today


@click.command("init-db")
@with_appcontext
def init_db_command():
    """Create missing database tables (existing tables are left unchanged)."""
    db.create_all()
    click.echo("Database tables are ready.")


@click.command("seed")
@click.option(
    "--if-empty",
    is_flag=True,
    help="Do nothing if data already exists (used when the server starts).",
)
@click.option("--days", default=15, show_default=True, help="Working days to schedule.")
@with_appcontext
def seed_command(if_empty: bool, days: int):
    """Replace all data with fictional demo data, scheduled from today (Helsinki)."""
    if if_empty and db.session.query(Cleaner.id).first() is not None:
        click.echo("Demo data already exists, nothing to do.")
        return
    counts = reset_demo_data(helsinki_today(), days)
    click.echo(
        f"Demo data ready: {counts['cleaners']} cleaners, "
        f"{counts['customers']} customers, {counts['visits']} visits."
    )
