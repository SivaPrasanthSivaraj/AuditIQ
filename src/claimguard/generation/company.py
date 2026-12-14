"""Synthetic company master generation from stable RNG streams."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
try:
    from faker import Faker
except ImportError:  # Offline verification fallback; pinned Faker remains the primary path.
    Faker = None  # type: ignore[assignment]

from claimguard.contracts import Category, Grade
from claimguard.generation.records import Employee, Trip, Vendor
from claimguard.generation.rng import derived_seed, opaque_id, stream_rng


IST = timezone(timedelta(hours=5, minutes=30))
CITIES = ("Bengaluru", "Chennai", "Coimbatore", "Hyderabad", "Kochi", "Mumbai", "Pune", "Delhi")
PURPOSES = ("Client meeting", "Project workshop", "Site review", "Training", "Sales planning", "Local client visit")
SYNTHETIC_GIVEN_NAMES = ("Aarav", "Diya", "Ishaan", "Kavya", "Mira", "Neel", "Riya", "Samar", "Tara", "Vihaan")
SYNTHETIC_FAMILY_NAMES = ("Anand", "Bose", "Das", "Iyer", "Khan", "Mehta", "Nair", "Rao", "Sen", "Varma")


def generate_employees(root_seed: int, count: int = 1_000) -> list[Employee]:
    rng = stream_rng(root_seed, "employees")
    fake = Faker("en_IN") if Faker is not None else None
    if fake is not None:
        fake.seed_instance(derived_seed(root_seed, "employee-faker"))
    employees: list[Employee] = []
    grade_pool = [Grade.G1] * 55 + [Grade.G2] * 35 + [Grade.G3] * 10
    rng.shuffle(grade_pool)
    for index in range(count):
        manager_id = None if index == 0 else employees[rng.randrange(min(index, 100))].employee_id
        employees.append(
            Employee(
                employee_id=opaque_id("employee", root_seed, index),
                name=(fake.name() if fake is not None else f"{SYNTHETIC_GIVEN_NAMES[index % 10]} {SYNTHETIC_FAMILY_NAMES[(index // 10) % 10]} S{index:04d}"),
                grade=grade_pool[index % len(grade_pool)],
                base_city=CITIES[rng.randrange(len(CITIES))],
                manager_id=manager_id,
            )
        )
    return employees


def _test_gstin(index: int, city_index: int) -> str | None:
    if index % 7 == 0:
        return None
    state = (city_index + 20) % 37 + 1
    # Syntactically GSTIN-shaped but unmistakably synthetic: the PAN-like body
    # always starts with TSTAA and is not assigned to a real entity.
    pan_like = f"TSTAA{index % 10_000:04d}X"
    return f"{state:02d}{pan_like}1Z{index % 10}"


def generate_vendors(root_seed: int, count: int = 500) -> list[Vendor]:
    if count != 500:
        raise ValueError("Phase 1 vendor contract fixes count at 500")
    rng = stream_rng(root_seed, "vendors")
    quotas = {
        Category.FOOD: 225,
        Category.CAB: 125,
        Category.HOTEL: 100,
        Category.TRAIN: 50,
    }
    tokens = {
        Category.FOOD: ("Cafe", "Kitchen", "Bistro", "Meals"),
        Category.CAB: ("Mobility", "City Cabs", "Transit", "Taxi"),
        Category.HOTEL: ("Residency", "Suites", "Hotel", "Lodge"),
        Category.TRAIN: ("Rail Desk", "Travel Desk", "Rail Tickets", "Journey Desk"),
    }
    adjectives = ("Aster", "Blue", "Cedar", "Delta", "Elm", "Kaveri", "Lotus", "Metro", "Nova", "Urban")
    vendors: list[Vendor] = []
    index = 0
    for category, quota in quotas.items():
        for local_index in range(quota):
            city_index = rng.randrange(len(CITIES))
            # Similar tokens and numbered branches deliberately create legitimate lookalikes.
            name = f"{adjectives[local_index % len(adjectives)]} {tokens[category][(local_index // len(adjectives)) % 4]} {local_index + 1:03d}"
            vendors.append(
                Vendor(
                    vendor_id=opaque_id("vendor", root_seed, index),
                    name=name,
                    city=CITIES[city_index],
                    category=category,
                    test_gstin=_test_gstin(index, city_index),
                    invoice_prefix=f"{category.value[:2]}{index:03d}",
                )
            )
            index += 1
    return vendors


def generate_trips(root_seed: int, employees: list[Employee], count: int = 10_000) -> list[Trip]:
    rng = stream_rng(root_seed, "trips")
    start_bound = date(2026, 1, 1)
    end_bound = date(2026, 11, 30)
    span_days = (end_bound - start_bound).days
    trips: list[Trip] = []
    for index in range(count):
        employee = employees[rng.randrange(len(employees))]
        kind = "LOCAL" if rng.random() < 0.20 else "BUSINESS_TRIP"
        duration = 0 if kind == "LOCAL" else rng.randint(1, 5)
        trip_start = start_bound + timedelta(days=rng.randint(0, span_days - duration))
        trip_end = trip_start + timedelta(days=duration)
        origin = employee.base_city
        destination = origin if kind == "LOCAL" else rng.choice([city for city in CITIES if city != origin])
        status_roll = rng.random()
        status = "APPROVED" if status_roll < 0.85 else ("PENDING" if status_roll < 0.95 else "DENIED")
        approved_at = None
        if status == "APPROVED":
            approved_at = datetime.combine(trip_start - timedelta(days=rng.randint(1, 20)), time(10), IST)
        participants = [employee.employee_id]
        if rng.random() < 0.08:
            candidates = [item.employee_id for item in rng.sample(employees, rng.randint(1, 3)) if item.employee_id != employee.employee_id]
            participants.extend(candidates)
        trips.append(
            Trip(
                trip_id=opaque_id("trip", root_seed, index),
                employee_id=employee.employee_id,
                kind=kind,
                origin=origin,
                destination=destination,
                start=trip_start,
                end=trip_end,
                purpose=PURPOSES[index % len(PURPOSES)],
                approval_status=status,
                approved_at=approved_at,
                participant_ids=tuple(dict.fromkeys(participants)),
            )
        )
    return trips
