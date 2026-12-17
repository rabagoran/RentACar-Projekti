"""Mirëmbajtja e flotës: kilometrat, servisi i radhës, regjistrimi, sigurimi dhe kujtesat."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import config, db
from ..security import admin_user

router = APIRouter(prefix="/api/admin", dependencies=[Depends(admin_user)])

SERVICE_EVERY_DAYS = 365   # servisi bëhet çdo 15 000 km (sipas veturës) ose të paktën një herë në vit

FLEET_SELECT = """
SELECT c.id, c.brand, c.model, c.year, c.plate_number, c.image_url, c.status,
       c.mileage_km, c.last_service_date, c.last_service_km, c.service_interval_km,
       c.registration_expiry, c.insurance_expiry,
       (SELECT ISNULL(SUM(m.cost), 0) FROM maintenance_records m WHERE m.car_id = c.id) AS maintenance_cost
FROM cars c
"""


def _days_until(iso: str | None) -> int | None:
    return (date.fromisoformat(iso[:10]) - date.today()).days if iso else None


def with_reminders(car: dict) -> dict:
    """Llogarit servisin e radhës dhe kujtesat për një veturë. level: 'overdue' (afati ka kaluar) ose 'soon'."""
    alerts = []

    def add(level, kind, text):
        alerts.append({"level": level, "kind": kind, "text": text})

    # servisi sipas kilometrave
    car["next_service_km"] = car["km_to_service"] = None
    if car["last_service_km"] is not None:
        car["next_service_km"] = car["last_service_km"] + car["service_interval_km"]
        if car["mileage_km"] is not None:
            left = car["next_service_km"] - car["mileage_km"]
            car["km_to_service"] = left
            if left <= 0:
                add("overdue", "SERVICE", f"Service overdue by {-left:,} km")
            elif left <= config.REMINDER_KM:
                add("soon", "SERVICE", f"Service due in {left:,} km")

    # servisi sipas kohës (një herë në vit)
    car["next_service_date"] = None
    if car["last_service_date"]:
        next_date = date.fromisoformat(car["last_service_date"]) + timedelta(days=SERVICE_EVERY_DAYS)
        car["next_service_date"] = next_date.isoformat()
        days = (next_date - date.today()).days
        if not any(a["kind"] == "SERVICE" for a in alerts):
            if days < 0:
                add("overdue", "SERVICE", f"Yearly service overdue by {-days} days")
            elif days <= config.REMINDER_DAYS:
                add("soon", "SERVICE", f"Yearly service due in {days} days")
    elif car["last_service_km"] is None:
        add("soon", "SERVICE", "No service recorded yet")

    for kind, field, label in (("REGISTRATION", "registration_expiry", "Registration"),
                               ("INSURANCE", "insurance_expiry", "Insurance")):
        days = _days_until(car[field])
        if days is None:
            add("soon", kind, f"{label} expiry date missing")
        elif days < 0:
            add("overdue", kind, f"{label} expired {-days} days ago")
        elif days <= config.REMINDER_DAYS:
            add("soon", kind, f"{label} expires in {days} days")

    car["alerts"] = alerts
    return car


def fleet_reminders() -> list[dict]:
    """Të gjitha kujtesat e flotës (pa veturat e çaktivizuara), më të ngutshmet së pari."""
    out = []
    for car in db.query(FLEET_SELECT + " WHERE c.status <> 'INACTIVE'"):
        for alert in with_reminders(car)["alerts"]:
            out.append({**alert, "car_id": car["id"], "car": f"{car['brand']} {car['model']}",
                        "plate_number": car["plate_number"]})
    return sorted(out, key=lambda a: (a["level"] != "overdue", a["car"]))


@router.get("/maintenance")
def maintenance_overview():
    return [with_reminders(c) for c in db.query(FLEET_SELECT + " ORDER BY c.brand, c.model")]


@router.get("/maintenance/reminders")
def reminders():
    return fleet_reminders()


class FleetInfoIn(BaseModel):
    mileage_km: int | None = Field(default=None, ge=0)
    service_interval_km: int = Field(default=15000, ge=1000, le=100000)
    last_service_date: date | None = None
    last_service_km: int | None = Field(default=None, ge=0)
    registration_expiry: date | None = None
    insurance_expiry: date | None = None


@router.put("/cars/{car_id}/fleet-info")
def update_fleet_info(car_id: int, body: FleetInfoIn):
    if not db.execute(
        """UPDATE cars SET mileage_km = ?, service_interval_km = ?, last_service_date = ?, last_service_km = ?,
                  registration_expiry = ?, insurance_expiry = ? WHERE id = ?""",
        body.mileage_km, body.service_interval_km, body.last_service_date, body.last_service_km,
        body.registration_expiry, body.insurance_expiry, car_id,
    ):
        raise HTTPException(404, "Car not found.")
    return with_reminders(db.query_one(FLEET_SELECT + " WHERE c.id = ?", car_id))


@router.get("/cars/{car_id}/maintenance")
def maintenance_history(car_id: int):
    return db.query(
        """SELECT m.id, m.type, m.service_date, m.mileage_km, m.cost, m.notes, m.created_at, u.full_name AS created_by
           FROM maintenance_records m LEFT JOIN users u ON u.id = m.created_by
           WHERE m.car_id = ? ORDER BY m.service_date DESC, m.id DESC""", car_id)


class MaintenanceIn(BaseModel):
    type: str = Field(pattern="^(SERVICE|REPAIR|TIRES|REGISTRATION|INSURANCE|OTHER)$")
    service_date: date
    mileage_km: int | None = Field(default=None, ge=0)
    cost: float = Field(default=0, ge=0)
    notes: str | None = Field(default=None, max_length=500)
    # për REGISTRATION / INSURANCE: deri kur vlen regjistrimi ose sigurimi i ri
    valid_until: date | None = None


@router.post("/cars/{car_id}/maintenance")
def add_maintenance(car_id: int, body: MaintenanceIn, admin: dict = Depends(admin_user)):
    car = db.query_one("SELECT id FROM cars WHERE id = ?", car_id)
    if not car:
        raise HTTPException(404, "Car not found.")
    if body.service_date > date.today():
        raise HTTPException(400, "The date cannot be in the future.")
    if body.type in ("REGISTRATION", "INSURANCE") and not body.valid_until:
        raise HTTPException(400, "Enter the date until which the new registration/insurance is valid.")

    record_id = db.insert(
        """INSERT INTO maintenance_records (car_id, type, service_date, mileage_km, cost, notes, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        car_id, body.type, body.service_date, body.mileage_km, body.cost, body.notes, admin["id"])

    # rifreskohen të dhënat e veturës, që kujtesat të llogariten nga e reja
    if body.mileage_km is not None:
        db.execute("UPDATE cars SET mileage_km = ? WHERE id = ? AND (mileage_km IS NULL OR mileage_km < ?)",
                   body.mileage_km, car_id, body.mileage_km)
    if body.type == "SERVICE":
        db.execute("UPDATE cars SET last_service_date = ?, last_service_km = COALESCE(?, mileage_km) WHERE id = ?",
                   body.service_date, body.mileage_km, car_id)
    elif body.type == "REGISTRATION":
        db.execute("UPDATE cars SET registration_expiry = ? WHERE id = ?", body.valid_until, car_id)
    elif body.type == "INSURANCE":
        db.execute("UPDATE cars SET insurance_expiry = ? WHERE id = ?", body.valid_until, car_id)
    return {"id": record_id, "car": with_reminders(db.query_one(FLEET_SELECT + " WHERE c.id = ?", car_id))}


@router.delete("/maintenance/{record_id}")
def delete_maintenance(record_id: int):
    if not db.execute("DELETE FROM maintenance_records WHERE id = ?", record_id):
        raise HTTPException(404, "Record not found.")
    return {"ok": True}
