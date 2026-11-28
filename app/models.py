"""Database models.

All visit times are Helsinki wall-clock times (a date plus a local time). The business runs
in one time zone and a 9:00 visit is at 9:00 whatever daylight saving time does, so there
is nothing to convert. Timestamps of things that happen (e.g. "reported at") would be UTC.
"""

from datetime import datetime, time, timedelta

from app.extensions import db

# Which cleaners already know a customer's home (and have key access). Used later when
# choosing a replacement: a familiar face is better for the customer.
customer_familiar_cleaners = db.Table(
    "customer_familiar_cleaners",
    db.Column("customer_id", db.ForeignKey("customers.id"), primary_key=True),
    db.Column("cleaner_id", db.ForeignKey("cleaners.id"), primary_key=True),
)


class Cleaner(db.Model):
    __tablename__ = "cleaners"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    # Home area; cleaners mostly work near it, which keeps travel short.
    area = db.Column(db.String(40), nullable=False)
    weekly_hours_max = db.Column(db.Integer, nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)

    visits = db.relationship("Visit", back_populates="cleaner")

    def __repr__(self) -> str:
        return f"<Cleaner {self.name}>"


class Customer(db.Model):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    area = db.Column(db.String(40), nullable=False)
    address = db.Column(db.String(120), nullable=False)
    notes = db.Column(db.Text, nullable=False, default="")

    familiar_cleaners = db.relationship("Cleaner", secondary=customer_familiar_cleaners)
    visits = db.relationship("Visit", back_populates="customer")

    def __repr__(self) -> str:
        return f"<Customer {self.name}>"


class VisitStatus:
    """Allowed values of Visit.status, with the Finnish labels shown in the UI."""

    PLANNED = "planned"
    UNCOVERED = "uncovered"  # the cleaner can't come and nobody has been assigned yet
    REASSIGNED = "reassigned"
    NEEDS_CALL = "needs_call"  # no suitable replacement: someone must call the customer

    LABELS = {
        PLANNED: "Suunniteltu",
        UNCOVERED: "Ilman tekijää",
        REASSIGNED: "Sijainen sovittu",
        NEEDS_CALL: "Soita asiakkaalle",
    }


class Visit(db.Model):
    """One cleaning visit to one customer's home."""

    __tablename__ = "visits"

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.ForeignKey("customers.id"), nullable=False)
    # None while the visit has nobody assigned (status "uncovered" or "needs_call").
    cleaner_id = db.Column(db.ForeignKey("cleaners.id"), nullable=True)
    day = db.Column(db.Date, nullable=False, index=True)
    start = db.Column(db.Time, nullable=False)
    duration_min = db.Column(db.Integer, nullable=False)
    service = db.Column(db.String(40), nullable=False)
    status = db.Column(db.String(20), nullable=False, default=VisitStatus.PLANNED)

    customer = db.relationship("Customer", back_populates="visits")
    cleaner = db.relationship("Cleaner", back_populates="visits")

    __table_args__ = (db.CheckConstraint("duration_min > 0", name="ck_visit_duration_positive"),)

    @property
    def end(self) -> time:
        started = datetime.combine(self.day, self.start)
        return (started + timedelta(minutes=self.duration_min)).time()

    @property
    def status_label(self) -> str:
        return VisitStatus.LABELS.get(self.status, self.status)

    def __repr__(self) -> str:
        return f"<Visit {self.day} {self.start:%H:%M} customer={self.customer_id}>"
