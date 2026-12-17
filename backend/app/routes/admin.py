"""Rrugët e administratorit: statistikat (dashboard), rezervimet, veturat dhe dëmtimet."""
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .. import config, db
from ..security import admin_user
from .fleet import fleet_reminders
from .public import CAR_SELECT, RES_SELECT

router = APIRouter(prefix="/api/admin", dependencies=[Depends(admin_user)])


@router.get("/stats")
def stats():
    fleet = db.query_one("""SELECT COUNT(*) AS total,
                                   SUM(CASE WHEN status = 'AVAILABLE' THEN 1 ELSE 0 END) AS available,
                                   SUM(CASE WHEN status = 'MAINTENANCE' THEN 1 ELSE 0 END) AS maintenance
                            FROM cars""")
    by_status = {r["status"]: r["n"] for r in db.query("SELECT status, COUNT(*) AS n FROM reservations GROUP BY status")}
    money = db.query_one("""SELECT ISNULL(SUM(total_price), 0) AS revenue, ISNULL(SUM(damage_charge), 0) AS damage_charges
                            FROM reservations WHERE status IN ('CONFIRMED', 'ACTIVE', 'COMPLETED')""")
    damages = db.query_one("""SELECT COUNT(*) AS detected,
                                     SUM(CASE WHEN status = 'CONFIRMED' THEN 1 ELSE 0 END) AS confirmed,
                                     SUM(CASE WHEN status = 'DETECTED' THEN 1 ELSE 0 END) AS to_review
                              FROM damages""")
    monthly = db.query("""SELECT FORMAT(start_date, 'yyyy-MM') AS month, SUM(total_price) AS revenue, COUNT(*) AS bookings
                          FROM reservations
                          WHERE status IN ('CONFIRMED', 'ACTIVE', 'COMPLETED')
                            AND start_date >= DATEADD(MONTH, -5, DATEFROMPARTS(YEAR(GETDATE()), MONTH(GETDATE()), 1))
                          GROUP BY FORMAT(start_date, 'yyyy-MM') ORDER BY month""")
    top_cars = db.query("""SELECT TOP 5 c.brand + ' ' + c.model AS car, COUNT(*) AS bookings, SUM(r.total_price) AS revenue
                           FROM reservations r JOIN cars c ON c.id = r.car_id
                           WHERE r.status <> 'CANCELLED'
                           GROUP BY c.brand, c.model ORDER BY bookings DESC, revenue DESC""")
    on_rent_today = db.query_one("""SELECT COUNT(*) AS n FROM reservations
                                    WHERE status = 'ACTIVE' OR (status = 'CONFIRMED' AND start_date <= CAST(GETDATE() AS DATE) AND end_date > CAST(GETDATE() AS DATE))""")
    return {
        "fleet": fleet,
        "reservations": by_status,
        "revenue": money["revenue"],
        "damage_charges": money["damage_charges"],
        "damages": {k: v or 0 for k, v in damages.items()},
        "monthly": monthly,
        "top_cars": top_cars,
        "on_rent": on_rent_today["n"],
        "users": db.query_one("SELECT COUNT(*) AS n FROM users WHERE role = 'CLIENT'")["n"],
        "unread_messages": db.query_one("SELECT COUNT(*) AS n FROM contact_messages WHERE is_read = 0")["n"],
        "reviews": db.query_one("""SELECT COUNT(*) AS n, CAST(AVG(CAST(rating AS DECIMAL(4,2))) AS DECIMAL(3,1)) AS avg
                                   FROM reviews"""),
        "reminders": fleet_reminders(),
    }


# ---------- Rezervimet ----------

@router.get("/reservations")
def all_reservations(status: str | None = None):
    if status:
        return db.query(RES_SELECT + " WHERE r.status = ? ORDER BY r.start_date DESC", status.upper())
    return db.query(RES_SELECT + """ ORDER BY CASE r.status WHEN 'PENDING' THEN 0 WHEN 'ACTIVE' THEN 1
                                   WHEN 'CONFIRMED' THEN 2 ELSE 3 END, r.start_date DESC""")


class StatusIn(BaseModel):
    status: str = Field(pattern="^(CONFIRMED|CANCELLED)$")


@router.patch("/reservations/{res_id}")
def set_reservation_status(res_id: int, body: StatusIn):
    res = db.query_one("SELECT status FROM reservations WHERE id = ?", res_id)
    if not res:
        raise HTTPException(404, "Reservation not found.")
    if res["status"] not in ("PENDING", "CONFIRMED"):
        raise HTTPException(400, f"The reservation is {res['status']} and cannot be changed.")
    db.execute("UPDATE reservations SET status = ? WHERE id = ?", body.status, res_id)
    return {"ok": True}


# ---------- Veturat ----------

class CarIn(BaseModel):
    category_id: int
    location_id: int
    brand: str = Field(min_length=1, max_length=50)
    model: str = Field(min_length=1, max_length=50)
    year: int = Field(ge=1990, le=2100)
    transmission: str = Field(pattern="^(MANUAL|AUTOMATIC)$")
    seats: int = Field(ge=2, le=9)
    price_per_day: float = Field(gt=0)
    fuel_type: str = Field(default="PETROL", pattern="^(PETROL|DIESEL|HYBRID|ELECTRIC)$")
    deposit: float = Field(default=300, ge=0)
    plate_number: str | None = None
    description: str | None = Field(default=None, max_length=400)
    image_url: str | None = None
    status: str = Field(default="AVAILABLE", pattern="^(AVAILABLE|MAINTENANCE|INACTIVE)$")


CAR_FIELDS = list(CarIn.model_fields)


@router.get("/cars")
def admin_cars():
    return db.query(CAR_SELECT + " ORDER BY c.brand, c.model")


@router.post("/cars")
def create_car(body: CarIn):
    values = body.model_dump()
    car_id = db.insert(
        f"INSERT INTO cars ({', '.join(CAR_FIELDS)}) VALUES ({', '.join('?' * len(CAR_FIELDS))})",
        *[values[f] for f in CAR_FIELDS],
    )
    return db.query_one(CAR_SELECT + " WHERE c.id = ?", car_id)


@router.put("/cars/{car_id}")
def update_car(car_id: int, body: CarIn):
    values = body.model_dump()
    if body.status == "INACTIVE":
        _ensure_no_open_bookings(car_id, "deactivate")
    count = db.execute(
        f"UPDATE cars SET {', '.join(f + ' = ?' for f in CAR_FIELDS)} WHERE id = ?",
        *[values[f] for f in CAR_FIELDS], car_id,
    )
    if not count:
        raise HTTPException(404, "Car not found.")
    return db.query_one(CAR_SELECT + " WHERE c.id = ?", car_id)


def _ensure_no_open_bookings(car_id: int, action: str) -> None:
    open_bookings = db.query_one("""SELECT COUNT(*) AS n FROM reservations
                                    WHERE car_id = ? AND status IN ('PENDING', 'CONFIRMED', 'ACTIVE')""", car_id)["n"]
    if open_bookings:
        raise HTTPException(409, f"This car has {open_bookings} open booking(s). Finish or cancel them before you {action} it.")


@router.delete("/cars/{car_id}")
def delete_car(car_id: int):
    """Fshihet vetëm vetura pa asnjë rezervim. Veturat me histori çaktivizohen (status INACTIVE),
    që rezervimet, faturat dhe raportet e dëmtimeve të mbeten të sakta."""
    if not db.query_one("SELECT id FROM cars WHERE id = ?", car_id):
        raise HTTPException(404, "Car not found.")
    if db.query_one("SELECT COUNT(*) AS n FROM reservations WHERE car_id = ?", car_id)["n"]:
        raise HTTPException(409, "This car has booking history and cannot be deleted. Deactivate it instead.")
    db.execute("DELETE FROM cars WHERE id = ?", car_id)
    image = config.UPLOAD_DIR / "cars" / f"car_{car_id}.jpg"
    image.unlink(missing_ok=True)
    return {"ok": True}


@router.post("/cars/{car_id}/image")
async def upload_car_image(car_id: int, file: UploadFile = File(...)):
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(400, "Please upload an image.")
    folder = config.UPLOAD_DIR / "cars"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"car_{car_id}.jpg"
    path.write_bytes(await file.read())
    url = f"/uploads/cars/{path.name}?v={date.today().isoformat()}"
    if not db.execute("UPDATE cars SET image_url = ? WHERE id = ?", url, car_id):
        raise HTTPException(404, "Car not found.")
    return {"image_url": url}


# ---------- Përdoruesit ----------

@router.get("/users")
def users():
    return db.query("""
        SELECT u.id, u.full_name, u.email, u.phone, u.role, u.is_active, u.created_at,
               COUNT(r.id) AS bookings,
               ISNULL(SUM(CASE WHEN r.status IN ('CONFIRMED', 'ACTIVE', 'COMPLETED')
                               THEN r.total_price + r.damage_charge ELSE 0 END), 0) AS total_spent,
               MAX(r.start_date) AS last_booking
        FROM users u LEFT JOIN reservations r ON r.user_id = u.id
        GROUP BY u.id, u.full_name, u.email, u.phone, u.role, u.is_active, u.created_at
        ORDER BY CASE u.role WHEN 'ADMIN' THEN 0 ELSE 1 END, u.created_at DESC""")


@router.get("/users/{user_id}/reservations")
def user_reservations(user_id: int):
    return db.query(RES_SELECT + " WHERE r.user_id = ? ORDER BY r.start_date DESC", user_id)


class UserStatusIn(BaseModel):
    is_active: bool


@router.patch("/users/{user_id}")
def set_user_active(user_id: int, body: UserStatusIn, admin: dict = Depends(admin_user)):
    if user_id == admin["id"]:
        raise HTTPException(400, "You cannot deactivate your own account.")
    if not db.execute("UPDATE users SET is_active = ? WHERE id = ?", body.is_active, user_id):
        raise HTTPException(404, "User not found.")
    return {"ok": True}


# ---------- Mesazhet e kontaktit ----------

@router.get("/messages")
def messages():
    return db.query("""SELECT id, name, email, subject, message, user_id, is_read, created_at
                       FROM contact_messages ORDER BY is_read, created_at DESC""")


class MessageIn(BaseModel):
    is_read: bool


@router.patch("/messages/{message_id}")
def mark_message(message_id: int, body: MessageIn):
    if not db.execute("UPDATE contact_messages SET is_read = ? WHERE id = ?", body.is_read, message_id):
        raise HTTPException(404, "Message not found.")
    return {"ok": True}


@router.delete("/messages/{message_id}")
def delete_message(message_id: int):
    if not db.execute("DELETE FROM contact_messages WHERE id = ?", message_id):
        raise HTTPException(404, "Message not found.")
    return {"ok": True}
