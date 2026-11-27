"""Generate mock hotel ERP tables as JSON files, linked to hotel_reviews.csv.

Every review gets a booking for its guest that covers the review date, plus
evidence rows in the table that matches the complaint (a missed shuttle trip,
a late luggage delivery, a broken asset, a disputed charge, ...).

Run from the project folder:  python erp/generate_erp.py
"""

import csv
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

random.seed(42)

ERP_DIR = Path(__file__).parent
REVIEWS_CSV = ERP_DIR.parent / "hotel_reviews.csv"


def iso(dt) -> str:
    return dt.isoformat(timespec="minutes") if isinstance(dt, datetime) else dt.isoformat()


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute)


# --- Static reference data -------------------------------------------------

departments = [
    {"id": 1, "name": "Front Desk", "manager_staff_id": 1, "phone_ext": "100"},
    {"id": 2, "name": "Housekeeping", "manager_staff_id": 4, "phone_ext": "200"},
    {"id": 3, "name": "Maintenance", "manager_staff_id": 7, "phone_ext": "300"},
    {"id": 4, "name": "IT", "manager_staff_id": 10, "phone_ext": "310"},
    {"id": 5, "name": "Transport", "manager_staff_id": 12, "phone_ext": "400"},
    {"id": 6, "name": "Concierge & Bell", "manager_staff_id": 15, "phone_ext": "150"},
    {"id": 7, "name": "Food & Beverage", "manager_staff_id": 18, "phone_ext": "500"},
    {"id": 8, "name": "Finance", "manager_staff_id": 21, "phone_ext": "600"},
    {"id": 9, "name": "Spa & Leisure", "manager_staff_id": 23, "phone_ext": "700"},
]

staff_spec = [
    ("Maria Keller", 1, "Front Office Manager"), ("Jonas Weber", 1, "Receptionist"), ("Lea Fischer", 1, "Receptionist"),
    ("Sofia Rossi", 2, "Executive Housekeeper"), ("Ali Demir", 2, "Room Attendant"), ("Anna Novak", 2, "Room Attendant"),
    ("Thomas Braun", 3, "Chief Engineer"), ("Lukas Hoffmann", 3, "Maintenance Technician"), ("Emre Yilmaz", 3, "Maintenance Technician"),
    ("Sarah Klein", 4, "IT Manager"), ("David Schulz", 4, "IT Support Technician"),
    ("Markus Wolf", 5, "Transport Supervisor"), ("Peter Lang", 5, "Shuttle Driver"), ("Omar Haddad", 5, "Shuttle Driver"),
    ("Julia Becker", 6, "Head Concierge"), ("Felix Schmitt", 6, "Bellboy"), ("Noah Richter", 6, "Bellboy"),
    ("Clara Neumann", 7, "F&B Manager"), ("Paul Zimmer", 7, "Room Service Attendant"), ("Mia Krause", 7, "Chef de Partie"),
    ("Hannah Koch", 8, "Finance Manager"), ("Tim Bauer", 8, "Billing Clerk"),
    ("Elena Popescu", 9, "Spa & Leisure Manager"), ("Ben Lehmann", 9, "Fitness Attendant"),
]
staff = [
    {
        "id": i,
        "name": name,
        "department_id": dept,
        "role": role,
        "email": name.lower().replace(" ", ".") + "@hotel.example",
        "phone_ext": f"{departments[dept - 1]['phone_ext']}{i:02d}",
        "active": True,
    }
    for i, (name, dept, role) in enumerate(staff_spec, start=1)
]


def staff_in(dept_id: int, exclude_manager: bool = True) -> list[dict]:
    manager = departments[dept_id - 1]["manager_staff_id"]
    return [s for s in staff if s["department_id"] == dept_id and not (exclude_manager and s["id"] == manager)]


rooms = []
for floor in range(1, 11):
    for n in range(1, 9):
        number = floor * 100 + n
        rooms.append({
            "id": len(rooms) + 1,
            "number": str(number),
            "floor": floor,
            "type": "Suite" if n == 8 else ("Double" if n % 2 else "Twin"),
            "status": "available",
            "soundproofing": "standard" if floor in (2, 3, 6) else "enhanced",
        })
room_by_number = {r["number"]: r for r in rooms}

vehicles = [
    {"id": 1, "plate": "M-HT 101", "type": "Shuttle bus", "capacity": 14, "status": "in_service"},
    {"id": 2, "plate": "M-HT 102", "type": "Shuttle bus", "capacity": 14, "status": "in_repair"},
    {"id": 3, "plate": "M-HT 203", "type": "Van", "capacity": 7, "status": "in_service"},
]

assets = [
    {"id": 1, "name": "Treadmill TX-500 (x4)", "category": "gym_equipment", "location": "Gym, floor 0", "installed": "2014-03-01", "status": "faulty", "department_id": 9},
    {"id": 2, "name": "Weight machine set", "category": "gym_equipment", "location": "Gym, floor 0", "installed": "2013-09-15", "status": "faulty", "department_id": 9},
    {"id": 3, "name": "Outdoor pool filtration system", "category": "pool", "location": "Pool area", "installed": "2016-05-20", "status": "under_maintenance", "department_id": 3},
    {"id": 4, "name": "Passenger elevator A", "category": "elevator", "location": "Main lobby", "installed": "2010-01-10", "status": "intermittent_faults", "department_id": 3},
    {"id": 5, "name": "Passenger elevator B", "category": "elevator", "location": "Main lobby", "installed": "2010-01-10", "status": "operational", "department_id": 3},
    {"id": 6, "name": "Wi-Fi access point AP-4F", "category": "network", "location": "Floor 4 corridor (covers 401-408)", "installed": "2019-02-11", "status": "faulty", "department_id": 4},
    {"id": 7, "name": "IPTV / smart TV gateway", "category": "network", "location": "Server room", "installed": "2020-06-30", "status": "degraded", "department_id": 4},
    {"id": 8, "name": "Door keycard system (RFID readers)", "category": "access_control", "location": "All guest floors", "installed": "2015-11-03", "status": "degraded", "department_id": 4},
    {"id": 9, "name": "Central AC chiller", "category": "hvac", "location": "Roof", "installed": "2012-07-22", "status": "intermittent_faults", "department_id": 3},
]


# --- Helpers that create evidence rows ---------------------------------------

guests: dict[str, dict] = {}
bookings, shifts, transport_trips, luggage_log = [], [], [], []
maintenance_orders, housekeeping_tasks, room_service_orders, billing_charges = [], [], [], []


def get_guest(name: str) -> dict:
    if name not in guests:
        guests[name] = {
            "id": len(guests) + 1,
            "name": name,
            "email": f"{name.lower()}@guest.example",
            "phone": f"+49 151 {random.randint(1000000, 9999999)}",
            "loyalty_tier": random.choice(["none", "none", "silver", "gold", "platinum"]),
        }
    return guests[name]


def add_shift(staff_id: int, day: date, start: int, end: int):
    key = (staff_id, day.isoformat())
    if not any((s["staff_id"], s["date"]) == key for s in shifts):
        shifts.append({"id": len(shifts) + 1, "staff_id": staff_id, "date": day.isoformat(),
                       "start": f"{start:02d}:00", "end": f"{end:02d}:00"})


def add_maintenance(asset_id, room_id, issue, day, status, dept_id=3, priority="high"):
    tech = random.choice(staff_in(dept_id))
    add_shift(tech["id"], day, 7, 15)
    order = {
        "id": len(maintenance_orders) + 1,
        "asset_id": asset_id,
        "room_id": room_id,
        "issue": issue,
        "priority": priority,
        "assigned_staff_id": tech["id"],
        "created_at": iso(at(day, random.randint(7, 20), random.choice([0, 15, 30, 45]))),
        "status": status,
        "resolved_at": iso(at(day + timedelta(days=random.randint(1, 4)), 12)) if status == "resolved" else None,
    }
    maintenance_orders.append(order)
    return order


def add_charge(booking, description, amount, status, day):
    billing_charges.append({
        "id": len(billing_charges) + 1,
        "booking_id": booking["id"],
        "description": description,
        "amount_eur": amount,
        "charged_at": iso(at(day, random.randint(8, 12), random.choice([5, 20, 40]))),
        "charged_by_staff_id": random.choice([2, 3, 22]),
        "status": status,
    })


def pick_room(text: str) -> dict:
    if "402" in text:
        return room_by_number["402"]
    if "10th floor" in text or "elevator" in text:
        return random.choice([r for r in rooms if r["floor"] == 10])
    if "walls are paper thin" in text:
        return random.choice([r for r in rooms if r["soundproofing"] == "standard"])
    return random.choice(rooms)


# --- Build bookings and evidence from the reviews ---------------------------

with open(REVIEWS_CSV, newline="", encoding="utf-8") as f:
    reviews = list(csv.DictReader(f))

for review in reviews:
    text = review["review_text"].lower()
    day = date.fromisoformat(review["date"])
    guest = get_guest(review["customer_name"])
    room = pick_room(text)
    check_in = day - timedelta(days=random.randint(1, 3))
    check_out = day + timedelta(days=random.randint(0, 2))
    booking = {
        "id": len(bookings) + 1,
        "booking_ref": f"BK-{26000 + len(bookings) + 1}",
        "guest_id": guest["id"],
        "room_id": room["id"],
        "check_in": iso(check_in),
        "check_out": iso(check_out),
        "channel": random.choice(["direct", "booking_site", "travel_agent"]),
        "rate_plan": random.choice(["room_only", "room_only", "breakfast_included"]),
        "status": "checked_out" if check_out < date(2026, 11, 27) else "in_house",
    }
    bookings.append(booking)

    if "shuttle" in text:
        driver = random.choice(staff_in(5))
        add_shift(driver["id"], check_in, 6, 14)
        transport_trips.append({
            "id": len(transport_trips) + 1, "booking_id": booking["id"], "type": "airport_pickup",
            "vehicle_id": 2, "driver_staff_id": driver["id"],
            "scheduled_at": iso(at(check_in, random.randint(9, 18), 30)),
            "status": "missed",
            "note": "Assigned vehicle M-HT 102 was in repair; no replacement dispatched.",
        })
    elif "luggage" in text:
        bellboy = random.choice(staff_in(6))
        add_shift(bellboy["id"], check_in, 12, 20)
        received = at(check_in, random.randint(13, 16), 10)
        luggage_log.append({
            "id": len(luggage_log) + 1, "booking_id": booking["id"],
            "tag_no": f"LG-{random.randint(10000, 99999)}", "pieces": random.randint(1, 3),
            "handled_by_staff_id": bellboy["id"],
            "received_at": iso(received), "delivered_at": iso(received + timedelta(hours=3, minutes=5)),
            "status": "delayed", "note": "Bag sent to wrong floor; found in storage room.",
        })
    elif "gym" in text:
        add_maintenance(random.choice([1, 2]), None, "Gym equipment broken / outdated", day, "open", dept_id=3, priority="medium")
    elif "pool" in text:
        add_maintenance(3, None, "Pool closed: filtration system repair", day, "in_progress")
    elif "elevator" in text:
        add_maintenance(4, None, "Elevator A out of order", day, "resolved", priority="critical")
    elif "wi-fi" in text:
        add_maintenance(6, room["id"], "No Wi-Fi in room 402", day, "open", dept_id=4)
    elif "smart tv" in text:
        add_maintenance(7, room["id"], "Smart TV cannot connect to network", day, "open", dept_id=4, priority="medium")
    elif "keycard" in text:
        add_maintenance(8, room["id"], "Door keycard reader failing repeatedly", day, "open", dept_id=4)
    elif "air conditioning" in text:
        add_maintenance(9, room["id"], "AC failure at night", day, "resolved", priority="critical")
    elif "housekeeping" in text:
        attendant = random.choice(staff_in(2))
        add_shift(attendant["id"], day, 8, 16)
        housekeeping_tasks.append({
            "id": len(housekeeping_tasks) + 1, "room_id": room["id"], "date": iso(day),
            "assigned_staff_id": attendant["id"], "scheduled_by": "12:00",
            "completed_at": iso(at(day, 17, random.randint(0, 20))), "status": "late",
            "note": "Attendant covering two floors due to sick leave.",
        })
    elif "room service" in text:
        waiter = random.choice(staff_in(7))
        add_shift(waiter["id"], day, 16, 23)
        ordered = at(day, random.randint(18, 21), 15)
        room_service_orders.append({
            "id": len(room_service_orders) + 1, "booking_id": booking["id"], "room_id": room["id"],
            "items": random.choice([["Club sandwich", "Fries"], ["Pasta carbonara"], ["Burger", "Salad"]]),
            "ordered_at": iso(ordered), "delivered_at": iso(ordered + timedelta(hours=2, minutes=5)),
            "delivered_by_staff_id": waiter["id"], "status": "delivered_late",
        })
    elif "late checkout" in text:
        add_charge(booking, "Late checkout fee", 50.0, "disputed", check_out)
    elif "breakfast was included" in text:
        booking["rate_plan"] = "breakfast_included"
        booking["channel"] = "booking_site"
        add_charge(booking, "Breakfast", 20.0, "disputed", day)
    elif "resort fee" in text:
        add_charge(booking, "Resort fee", 35.0, "disputed", check_out)
    elif "minibar" in text:
        add_charge(booking, "Minibar", 28.5, "disputed", day)
        add_charge(booking, "Minibar", 28.5, "disputed_duplicate", day)
    # Positive reviews and "walls are paper thin" only get a booking;
    # the room's soundproofing field is the evidence for noise complaints.

inventory = [
    {"id": 1, "item": "Bath towels", "location": "Housekeeping store", "quantity": 420, "reorder_level": 300},
    {"id": 2, "item": "Minibar snack packs", "location": "F&B store", "quantity": 95, "reorder_level": 120},
    {"id": 3, "item": "RFID keycards", "location": "Front desk", "quantity": 140, "reorder_level": 200},
    {"id": 4, "item": "Treadmill drive belts", "location": "Maintenance store", "quantity": 0, "reorder_level": 2},
    {"id": 5, "item": "Wi-Fi access points (spare)", "location": "IT store", "quantity": 0, "reorder_level": 2},
    {"id": 6, "item": "Pool chlorine (kg)", "location": "Pool plant room", "quantity": 60, "reorder_level": 40},
]

suppliers = [
    {"id": 1, "name": "FitPro Equipment GmbH", "category": "gym_equipment", "contact": "sales@fitpro.example"},
    {"id": 2, "name": "NetWave Solutions", "category": "network", "contact": "support@netwave.example"},
    {"id": 3, "name": "AquaTech Pools", "category": "pool", "contact": "service@aquatech.example"},
    {"id": 4, "name": "LiftCare Service AG", "category": "elevator", "contact": "dispatch@liftcare.example"},
    {"id": 5, "name": "SecureAccess Systems", "category": "access_control", "contact": "help@secureaccess.example"},
]

purchase_orders = [
    {"id": 1, "supplier_id": 1, "item": "Treadmill drive belts", "quantity": 4, "ordered_at": "2026-10-10", "eta": "2026-12-05", "status": "ordered"},
    {"id": 2, "supplier_id": 2, "item": "Wi-Fi access points", "quantity": 2, "ordered_at": "2026-10-28", "eta": "2026-11-30", "status": "ordered"},
    {"id": 3, "supplier_id": 3, "item": "Filtration pump", "quantity": 1, "ordered_at": "2026-10-02", "eta": "2026-11-25", "status": "delayed"},
    {"id": 4, "supplier_id": 5, "item": "RFID door readers", "quantity": 12, "ordered_at": "2026-11-05", "eta": "2026-12-15", "status": "pending_approval"},
]

# --- Write one JSON file per table -------------------------------------------

tables = {
    "departments": departments,
    "staff": staff,
    "shifts": sorted(shifts, key=lambda s: (s["date"], s["staff_id"])),
    "guests": list(guests.values()),
    "rooms": rooms,
    "bookings": bookings,
    "vehicles": vehicles,
    "transport_trips": transport_trips,
    "luggage_log": luggage_log,
    "assets": assets,
    "maintenance_orders": maintenance_orders,
    "housekeeping_tasks": housekeeping_tasks,
    "room_service_orders": room_service_orders,
    "billing_charges": billing_charges,
    "inventory": inventory,
    "suppliers": suppliers,
    "purchase_orders": purchase_orders,
}

for name, rows in tables.items():
    (ERP_DIR / f"{name}.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{name}.json: {len(rows)} rows")
