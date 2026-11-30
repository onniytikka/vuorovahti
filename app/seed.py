"""Fictional demo data: cleaners, customers and a few weeks of planned visits.

Everything here is made up (names, addresses, notes). The generator is deterministic for a
given start day and seed, so tests and demos see the same schedule every time.
"""

import random
from datetime import date, datetime, time, timedelta

from app.extensions import db
from app.models import Cleaner, Customer, DemoInfo, KeyAccess, Visit, VisitStatus
from app.services.times import working_days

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

# Key access is its own field (Customer.key_access), so notes don't mention keys.
NOTES = [
    "Kengät pois eteisessä",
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

# Weighted: most homes have a key box; a few keep their only key with the regular cleaner.
KEY_ACCESS = [
    KeyAccess.KEY_BOX,
    KeyAccess.KEY_BOX,
    KeyAccess.KEY_BOX,
    KeyAccess.CUSTOMER_OPENS,
    KeyAccess.OFFICE,
    KeyAccess.REGULAR_CLEANER,
]

CUSTOMERS_PER_CLEANER = 6
DAY_START = time(8, 0)
# Part-timers (under 30 h a week) start at noon every other day. Real schedules have gaps
# like this, and they are where substitutes come from.
PART_TIME_LATE_START = time(12, 0)
LATEST_END = time(16, 30)
TRAVEL_MIN = (30, 45)

# The demo day is the first scheduled day, written by hand so the two-minute demo
# (docs/PLAN.md) always works. When Aino is marked sick:
# - 8:30: Mikko knows the home and is free in the morning -> familiar substitute;
# - 11:30: only Aino knows the home; Jussi is free around midday -> a stranger;
# - 14:30: the only key is with Aino -> nobody can go, call the customer.
# Each entry: (start, index into that cleaner's own customers).
DEMO_DAY = {
    "Aino Korhonen": [(time(8, 30), 0), (time(11, 30), 1), (time(14, 30), 2)],
    "Mikko Virtanen": [(time(11, 30), 0), (time(14, 0), 1)],
    "Jussi Mäkelä": [(time(8, 0), 0)],
}
DEMO_SERVICE = ("Ylläpitosiivous", 120)

# A week before the demo day, so the continuity guard has history to read. When Mikko is
# marked sick, his 14:00 customer (only Mikko knows them) had a stranger last time, so
# only a familiar cleaner may go: nobody is free -> call. Aino's 11:30 customer had Aino
# herself, so the guard lets a stranger substitute in Aino's story.
# Each entry: (regular cleaner, index into their own customers, start, done by).
PAST_VISITS = [
    ("Mikko Virtanen", 1, time(14, 0), "Elina Laine"),
    ("Aino Korhonen", 1, time(11, 30), "Aino Korhonen"),
]


def build_demo_data(
    start: date, days: int = 15, seed: int = 42
) -> tuple[list[Cleaner], list[Customer], list[Visit]]:
    """Builds (but does not save) cleaners, customers and their planned visits."""
    rng = random.Random(seed)
    # A separate generator, so adding key access didn't reshuffle the existing schedule.
    key_rng = random.Random(seed + 1)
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
                key_access=key_rng.choice(KEY_ACCESS),
            )
            customer.familiar_cleaners.append(cleaner)
            if same_area and rng.random() < 0.5:
                customer.familiar_cleaners.append(same_area[0])
            own.append(customer)
        customers.extend(own)
        regulars[index] = own
    set_up_demo_customers(cleaners, regulars)

    visits: list[Visit] = past_visits(cleaners, regulars, working_days(start, 1)[0])
    rotation = {index: 0 for index in range(len(cleaners))}
    for day_index, day in enumerate(working_days(start, days)):
        for index, cleaner in enumerate(cleaners):
            if day_index == 0 and cleaner.name in DEMO_DAY:
                visits.extend(demo_day_visits(cleaner, regulars[index], day))
                continue
            daily_capacity = cleaner.weekly_hours_max * 60 // 5
            worked = 0
            late = cleaner.weekly_hours_max < 30 and day_index % 2 == 1
            moment = datetime.combine(day, PART_TIME_LATE_START if late else DAY_START)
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


def set_up_demo_customers(cleaners: list[Cleaner], regulars: dict[int, list[Customer]]) -> None:
    """Fixes who knows Aino's first three customers and where their keys are (DEMO_DAY)."""
    by_name = {cleaner.name: cleaner for cleaner in cleaners}
    aino, mikko = by_name["Aino Korhonen"], by_name["Mikko Virtanen"]
    first, second, third = regulars[cleaners.index(aino)][:3]
    first.familiar_cleaners[:] = [aino, mikko]
    first.key_access = KeyAccess.KEY_BOX
    second.familiar_cleaners[:] = [aino]
    second.key_access = KeyAccess.CUSTOMER_OPENS
    third.familiar_cleaners[:] = [aino]
    third.key_access = KeyAccess.REGULAR_CLEANER
    # Mikko's demo day: strangers may take 11:30; the guard covers 14:00 (PAST_VISITS).
    mikkos_first, mikkos_second = regulars[cleaners.index(mikko)][:2]
    mikkos_first.key_access = KeyAccess.KEY_BOX
    mikkos_second.familiar_cleaners[:] = [mikko]
    mikkos_second.key_access = KeyAccess.KEY_BOX


def past_visits(
    cleaners: list[Cleaner], regulars: dict[int, list[Customer]], demo_day: date
) -> list[Visit]:
    """The PAST_VISITS, a week before the demo day."""
    by_name = {cleaner.name: cleaner for cleaner in cleaners}
    service, minutes = DEMO_SERVICE
    return [
        Visit(
            customer=regulars[cleaners.index(by_name[regular])][customer_index],
            cleaner=by_name[done_by],
            day=demo_day - timedelta(days=7),
            start=start,
            duration_min=minutes,
            service=service,
            status=VisitStatus.PLANNED,
        )
        for regular, customer_index, start, done_by in PAST_VISITS
    ]


def demo_day_visits(cleaner: Cleaner, own: list[Customer], day: date) -> list[Visit]:
    service, minutes = DEMO_SERVICE
    return [
        Visit(
            customer=own[customer_index],
            cleaner=cleaner,
            day=day,
            start=start,
            duration_min=minutes,
            service=service,
            status=VisitStatus.PLANNED,
        )
        for start, customer_index in DEMO_DAY[cleaner.name]
    ]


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
    db.session.add(DemoInfo(demo_day=working_days(start, 1)[0]))
    db.session.commit()
    return {"cleaners": len(cleaners), "customers": len(customers), "visits": len(visits)}
