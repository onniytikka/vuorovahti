"""Database models.

All visit times are Helsinki wall-clock times (a date plus a local time). The business runs
in one time zone and a 9:00 visit is at 9:00 whatever daylight saving time does, so there
is nothing to convert. Timestamps of things that happen (e.g. "reported at") would be UTC.
"""

from datetime import UTC, datetime, time, timedelta

from app.extensions import db
from app.services.times import finnish_time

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


class KeyAccess:
    """Allowed values of Customer.key_access: how a cleaner gets into the home."""

    KEY_BOX = "key_box"
    CUSTOMER_OPENS = "customer_opens"
    OFFICE = "office"
    # The only key is with the regular cleaner, so nobody else can get in when they're away.
    REGULAR_CLEANER = "regular_cleaner"


class Customer(db.Model):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    area = db.Column(db.String(40), nullable=False)
    address = db.Column(db.String(120), nullable=False)
    notes = db.Column(db.Text, nullable=False, default="")
    key_access = db.Column(db.String(20), nullable=False, default="key_box")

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
    # When the customer was told about a substitute (simulated). After that the change is
    # final: cancelling the absence no longer takes the visit back.
    message_sent_at = db.Column(db.DateTime(timezone=True), nullable=True)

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


class Absence(db.Model):
    """A cleaner can't work on a given day (e.g. called in sick). One row per cleaner per day."""

    __tablename__ = "absences"

    id = db.Column(db.Integer, primary_key=True)
    cleaner_id = db.Column(db.ForeignKey("cleaners.id"), nullable=False)
    day = db.Column(db.Date, nullable=False)

    cleaner = db.relationship("Cleaner")

    __table_args__ = (db.UniqueConstraint("cleaner_id", "day", name="uq_absence_cleaner_day"),)


class EventKind:
    """Allowed values of VisitEvent.kind."""

    CLEANER_ABSENT = "cleaner_absent"
    REASSIGNED = "reassigned"
    MESSAGE_SENT = "message_sent"
    NEEDS_CALL = "needs_call"  # nobody can take the visit: call the customer
    BOOKED = "booked"  # after the call, moved to the offered slot (old_start = before)
    CLEANER_BACK = "cleaner_back"  # the absence was cancelled and the visit returned


class VisitEvent(db.Model):
    """Log entry: what happened to a visit's cleaner or status, when, and from whom to whom."""

    __tablename__ = "visit_events"

    id = db.Column(db.Integer, primary_key=True)
    visit_id = db.Column(db.ForeignKey("visits.id"), nullable=False, index=True)
    # A moment in time, not a schedule time, so it is stored in UTC.
    happened_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    kind = db.Column(db.String(30), nullable=False)
    from_cleaner_id = db.Column(db.ForeignKey("cleaners.id"), nullable=True)
    to_cleaner_id = db.Column(db.ForeignKey("cleaners.id"), nullable=True)
    # The start before this change, only when the change moved it; the visit holds the new one.
    old_start = db.Column(db.Time, nullable=True)
    # Reassignments only: the substitute's extra driving, fixed when the choice was made.
    extra_travel_min = db.Column(db.Integer, nullable=True)

    visit = db.relationship("Visit")
    from_cleaner = db.relationship("Cleaner", foreign_keys=[from_cleaner_id])
    to_cleaner = db.relationship("Cleaner", foreign_keys=[to_cleaner_id])

    @property
    def summary(self) -> str:
        """One Finnish line for the log on the day view."""
        if self.kind == EventKind.CLEANER_ABSENT:
            return f"{self.from_cleaner.name} sairastui, käynti jäi ilman tekijää"
        if self.kind == EventKind.REASSIGNED:
            line = f"Sijaiseksi {self.to_cleaner.name}"
            if self.old_start is not None:
                line += f", alkaa {finnish_time(self.old_start)} → {finnish_time(self.visit.start)}"
            return line
        if self.kind == EventKind.NEEDS_CALL:
            return "Ei sijaista: soita asiakkaalle"
        if self.kind == EventKind.BOOKED:
            return f"Sovittu puhelimessa: siirretty tälle päivälle, {self.to_cleaner.name}"
        if self.kind == EventKind.MESSAGE_SENT:
            return "Viesti lähetetty asiakkaalle"
        if self.kind == EventKind.CLEANER_BACK:
            return f"{self.to_cleaner.name} palasi, käynti palautettu"
        return self.kind


class DemoInfo(db.Model):
    """One row: the day the demo story is on (the seed's first day). Evaluators may open
    the demo days after it was seeded, so the app sends them there instead of today."""

    __tablename__ = "demo_info"

    id = db.Column(db.Integer, primary_key=True)
    demo_day = db.Column(db.Date, nullable=False)
