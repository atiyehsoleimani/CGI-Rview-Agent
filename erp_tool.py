"""Read-only, relationship-aware retrieval over the fictional hotel ERP snapshot."""

from datetime import date
import json
from pathlib import Path
import re

from vector_store import ROOT


# Query terms identify relevant tables/assets; they never establish a guest link.
ISSUES = {
    "shuttle": ("shuttle", "airport", "taxi", "pickup", "pick-up"),
    "luggage": ("luggage", "baggage", "bellboy", "suitcase"),
    "gym": ("gym", "fitness", "treadmill", "workout"),
    "pool": ("pool", "swimming", "filtration"),
    "elevator": ("elevator", "lift", "10th floor"),
    "wifi": ("wi-fi", "wifi", "internet", "network"),
    "tv": ("tv", "television"),
    "keycard": ("keycard", "key card", "door", "reader"),
    "ac": ("air conditioning", "air conditioner", "ac", "cooling"),
    "housekeeping": ("housekeeping", "clean", "cleaning", "dirty"),
    "room_service": ("room service", "meal delivery"),
    "billing": ("charged", "charge", "refund", "fee", "minibar", "breakfast was included", "bill", "invoice"),
    "noise": ("noise", "noisy", "walls", "soundproof", "hear"),
}
ASSET_CATEGORIES = {"gym": "gym_equipment", "pool": "pool", "elevator": "elevator", "wifi": "network", "tv": "guest_tv", "keycard": "access_control", "ac": "hvac"}


def contains(text, term):
    return re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I) is not None


class ERPTool:
    def __init__(self, root=ROOT):
        self.root = Path(root)

    def __call__(self, review):
        tables = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((self.root / "erp").glob("*.json"))}
        if not tables:
            return {"sources": [], "warnings": ["ERP snapshot is missing."], "booking_match": "none"}
        indices = {name: {row["id"]: row for row in rows} for name, rows in tables.items()}
        text = review["review_text"].casefold()
        issues = {key for key, terms in ISSUES.items() if any(contains(text, term) for term in terms)}
        guest_ids = {g["id"] for g in tables.get("guests", []) if g["name"].casefold() == str(review.get("customer_name", "")).strip().casefold()}
        day = str(review.get("date", ""))[:10]
        try:
            date.fromisoformat(day)
        except ValueError:
            day = ""
        room_numbers = re.findall(r"\broom\s+(\d+)\b", text)
        room_ids = {r["id"] for r in tables.get("rooms", []) if r["number"] in room_numbers}
        candidates = [b for b in tables.get("bookings", []) if day and b["guest_id"] in guest_ids and b["check_in"] <= day <= b["check_out"] and (not room_numbers or b["room_id"] in room_ids)]
        incident_tables = [table for issue, table in (("shuttle", "transport_trips"), ("luggage", "luggage_log"), ("room_service", "room_service_orders"), ("billing", "billing_charges")) if issue in issues]
        if len(candidates) > 1 and incident_tables:
            linked = {row["booking_id"] for table in incident_tables for row in tables.get(table, [])}
            narrowed = [b for b in candidates if b["id"] in linked]
            if narrowed:
                candidates = narrowed
        unique = len(candidates) == 1
        booking_ids = {b["id"] for b in candidates}
        stay_rooms = {b["room_id"] for b in candidates}
        sources, seen, warnings = [], set(), []
        if not candidates:
            warnings.append("No booking matched the supplied guest, review date and room context; no private guest records were inferred.")
        elif not unique:
            warnings.append(f"{len(candidates)} bookings match this guest/date. Candidate records are ambiguous; confirm the booking before acting.")

        def add(table, row, scope, reason):
            if row is None or (table, row["id"]) in seen:
                return
            seen.add((table, row["id"]))
            # Contact data is unnecessary for a review recommendation.
            record = {key: value for key, value in row.items() if key not in {"email", "phone", "phone_ext"}}
            sources.append({"source_id": f"ERP:{table}:{row['id']}", "kind": "erp", "label": f"ERP {table}, row {row['id']}", "path": f"erp/{table}.json", "table": table, "row_id": row["id"], "scope": scope, "match_reason": reason, "record": record})

        scope = "matched_booking" if unique else "candidate_booking"
        for table in incident_tables:
            for row in tables.get(table, []):
                if row["booking_id"] in booking_ids:
                    add(table, row, scope, "Foreign key to a guest/date booking candidate.")
        for row in tables.get("housekeeping_tasks", []):
            if "housekeeping" in issues and row["room_id"] in stay_rooms and row["date"] == day:
                add("housekeeping_tasks", row, scope, "Booking room and exact review date.")

        assets = [a for a in tables.get("assets", []) if a.get("category") in {ASSET_CATEGORIES[i] for i in issues if i in ASSET_CATEGORIES}]
        if "wifi" in issues and "tv" not in issues:
            assets = [a for a in assets if a["category"] != "network" or "tv" not in a["name"].casefold()]
        # The actual snapshot uses category 'entertainment' for televisions.
        if "tv" in issues:
            assets += [a for a in tables.get("assets", []) if "tv" in a["name"].casefold() and a not in assets]
        asset_ids = {a["id"] for a in assets}
        for row in tables.get("maintenance_orders", []):
            if row["asset_id"] not in asset_ids or not day or row["created_at"][:10] > day:
                continue
            if row.get("room_id"):
                if row["room_id"] not in stay_rooms | room_ids or row["created_at"][:10] != day:
                    continue
                match_scope = "room_date_match"
            else:
                if row.get("resolved_at") and row["resolved_at"][:10] < day:
                    continue
                match_scope = "facility_context"
            add("maintenance_orders", row, match_scope, "Relevant asset and room/date or shared facility; snapshot status, not a verified cause.")

        # Limit repeated facility work orders before adding their dependencies.
        sources = sources[:8]
        for asset in assets:
            add("assets", asset, "facility_context", "Relevant shared asset from current fictional snapshot; not historical proof.")
        for booking in candidates[:3]:
            add("bookings", booking, scope, "Guest name, stay date, optional room and incident foreign keys.")
            if "noise" in issues:
                add("rooms", indices.get("rooms", {}).get(booking["room_id"]), scope, "Room linked by booking; soundproofing is context, not proof of a noise incident.")

        dependencies = {"vehicle_id": "vehicles", "assigned_staff_id": "staff", "driver_staff_id": "staff", "handled_by_staff_id": "staff", "delivered_by_staff_id": "staff", "department_id": "departments"}
        for source in list(sources):
            for key, table in dependencies.items():
                if source["record"].get(key):
                    add(table, indices.get(table, {}).get(source["record"][key]), source["scope"], f"Joined from {source['source_id']} via {key}.")
        categories = {asset["category"] for asset in assets}
        supplier_ids = {s["id"] for s in tables.get("suppliers", []) if s["category"] in categories}
        for row in tables.get("purchase_orders", []):
            if row["supplier_id"] in supplier_ids and day and row["ordered_at"] <= day:
                add("purchase_orders", row, "procurement_context", "Relevant supplier category; no direct work-order link, so a dependency is unconfirmed.")
        for row in tables.get("inventory", []):
            if any(contains(row["item"], term) for issue in issues - {"billing"} for term in ISSUES[issue]):
                add("inventory", row, "inventory_context", "Relevant item in current snapshot; not historical stock or a confirmed repair dependency.")
        return {"sources": sources, "warnings": warnings, "booking_match": "unique" if unique else ("ambiguous" if candidates else "none"), "issues": sorted(issues), "data_notice": "Fictional generated ERP snapshot; statuses may differ from the review date. No current-world verification."}
