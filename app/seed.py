"""Fictional demo data: cleaners, customers and a few weeks of planned visits.

Everything here is made up (names, addresses, notes). The generator is deterministic for a
given start day and seed, so tests and demos see the same schedule every time.
"""

import random
from datetime import date, datetime, time, timedelta

from app.extensions import db
from app.models import Cleaner, Customer, Visit, VisitStatus

DISTRICTS = {
    "Espoo": ["Tapiola", "Leppävaara", "Matinkylä"],
    "Helsinki länsi": ["Munkkiniemi", "Pitäjänmäki", "Haaga"],
    "Helsinki itä": ["Herttoniemi", "Vuosaari", "Kontula"],
    "Vantaa": ["Tikkurila", "Myyrmäki", "Koivukylä"],
}

# (name, home area, weekly hours). Part-timers leave gaps in the schedule, which is
# where replacements can come from.
CLEANERS = [
    ("Aino Korhonen", "Espoo", 30),
    ("Mikko Virtanen", "Espoo", 37),
    ("Sara Nieminen", "Helsinki länsi", 37),
    ("Jussi Mäkelä", "Helsinki länsi", 25),
    ("Leena Salonen", "Helsinki itä", 37),
    ("Omar Hassan", "Helsinki itä", 30),
    ("Elina Laine", "Vantaa", 37),
    ("Tuomas Heikkinen", "Vantaa", 20),
]

FAMILY_NAMES = [
    "Lahtinen", "Koskinen", "Järvinen", "Lehtonen", "Saarinen", "Rantanen", "Peltonen",
    "Kinnunen", "Turunen", "Salminen", "Heinonen", "Tuominen", "Aaltonen", "Mattila",
    "Laaksonen", "Karjalainen", "Ahonen", "Hiltunen", "Miettinen", "Pitkänen", "Vainio",
    "Seppälä", "Lindqvist", "Nyström", "Kallio", "Lehtinen", "Hakala", "Räsänen",
    "Jokinen", "Hirvonen", "Mustonen", "Ojala", "Leinonen", "Sundström", "Kärkkäinen",
    "Honkanen", "Toivonen", "Vesterinen", "Laitinen", "Halonen", "Manninen", "Savolainen",
    "Ranta", "Sirola", "Kauppinen", "Nurmi", "Lappalainen", "Eskola",
]  # fmt: skip

STREETS = ["Esimerkkitie", "Harjoituskatu", "Demokuja", "Mallipolku"]

NOTES = [
    "Avain avainboksissa",
    "Koira kotona, ystävällinen",
    "Ei hajusteita, allergia",
    "Ovikoodi tekstiviestillä aamulla",
    "Imuri asiakkaan oma",
    "",
    "",
]

# (service, minutes). Repeated entries make the common case more likely.
SERVICES = [
    ("Ylläpitosiivous", 120),
    ("Ylläpitosiivous", 120),
    ("Ylläpitosiivous", 150),
    ("Perussiivous", 180),
    ("Suursiivous", 240),
]

CUSTOMERS_PER_CLEANER = 6
DAY_START = time(8, 0)
LATEST_END = time(16, 30)
TRAVEL_MIN = (30, 45)


def working_days(start: date, count: int) -> list[date]:
    """The next `count` weekdays starting from `start` (Saturdays and Sundays skipped)."""
    days, day = [], start
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


def build_demo_data(
    start: date, days: int = 15, seed: int = 42
) -> tuple[list[Cleaner], list[Customer], list[Visit]]:
    """Builds (but does not save) cleaners, customers and their planned visits."""
    rng = random.Random(seed)
    cleaners = [Cleaner(name=n, area=a, weekly_hours_max=h) for n, a, h in CLEANERS]

    customers: list[Customer] = []
    regulars: dict[int, list[Customer]] = {}
    names = iter(FAMILY_NAMES)
    for index, cleaner in enumerate(cleaners):
        same_area = [c for c in cleaners if c.area == cleaner.area and c is not cleaner]
        own = []
        for _ in range(CUSTOMERS_PER_CLEANER):
            district = rng.choice(DISTRICTS[cleaner.area])
            customer = Customer(
                name=f"Perhe {next(names)}",
                area=cleaner.area,
                address=f"{rng.choice(STREETS)} {rng.randint(1, 60)}, {district}",
                notes=rng.choice(NOTES),
            )
            customer.familiar_cleaners.append(cleaner)
            if same_area and rng.random() < 0.5:
                customer.familiar_cleaners.append(same_area[0])
            own.append(customer)
        customers.extend(own)
        regulars[index] = own

    visits: list[Visit] = []
    rotation = {index: 0 for index in range(len(cleaners))}
    for day in working_days(start, days):
        for index, cleaner in enumerate(cleaners):
            daily_capacity = cleaner.weekly_hours_max * 60 // 5
            worked = 0
            moment = datetime.combine(day, DAY_START)
            while True:
                service, minutes = rng.choice(SERVICES)
                end = moment + timedelta(minutes=minutes)
                if worked + minutes > daily_capacity or end.time() > LATEST_END:
                    break
                own = regulars[index]
                customer = own[rotation[index] % len(own)]
                rotation[index] += 1
                visits.append(
                    Visit(
                        customer=customer,
                        cleaner=cleaner,
                        day=day,
                        start=moment.time(),
                        duration_min=minutes,
                        service=service,
                        status=VisitStatus.PLANNED,
                    )
                )
                worked += minutes
                moment = end + timedelta(minutes=rng.choice(TRAVEL_MIN))
    return cleaners, customers, visits


def clear_demo_data() -> None:
    """Deletes every row from every table, children first, so foreign keys hold.

    Uses the model metadata, so tables added later are cleared too without changes here.
    """
    for table in reversed(db.metadata.sorted_tables):
        db.session.execute(table.delete())


def reset_demo_data(start: date, days: int = 15) -> dict[str, int]:
    """Replaces all data with a fresh fictional schedule starting on `start`."""
    clear_demo_data()
    cleaners, customers, visits = build_demo_data(start, days)
    db.session.add_all(cleaners + customers + visits)
    db.session.commit()
    return {"cleaners": len(cleaners), "customers": len(customers), "visits": len(visits)}
