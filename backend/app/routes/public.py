"""Rrugët publike dhe të klientit: llogaria, veturat, rekomandimet, rezervimet."""
from datetime import date

import pyodbc
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from .. import db, recommender
from ..security import create_token, current_user, hash_password, verify_password

router = APIRouter(prefix="/api")

CAR_SELECT = """
SELECT c.id, c.brand, c.model, c.year, c.transmission, c.seats, c.price_per_day, c.image_url,
       c.status, c.description, c.fuel_type, c.deposit, c.plate_number,
       c.category_id, cat.name AS category, c.location_id, l.name AS location, l.city,
       c.mileage_km,
       (SELECT COUNT(*) FROM reservations r WHERE r.car_id = c.id AND r.status <> 'CANCELLED') AS bookings,
       (SELECT CAST(AVG(CAST(rv.rating AS DECIMAL(4,2))) AS DECIMAL(3,1)) FROM reviews rv WHERE rv.car_id = c.id) AS rating,
       (SELECT COUNT(*) FROM reviews rv WHERE rv.car_id = c.id) AS review_count
FROM cars c
JOIN categories cat ON cat.id = c.category_id
JOIN locations l ON l.id = c.location_id
"""


def add_badges(cars: list[dict]) -> list[dict]:
    """Etiketa të vërteta (jo 'Top pick' te të gjitha): më e rezervuara, vlera më e mirë, eko."""
    popular = sorted((c for c in cars if c["bookings"] > 0), key=lambda c: -c["bookings"])[:3]
    popular_ids = {c["id"] for c in popular}
    cheapest: dict[int, dict] = {}
    count: dict[int, int] = {}
    for c in cars:
        count[c["category_id"]] = count.get(c["category_id"], 0) + 1
        if c["category_id"] not in cheapest or c["price_per_day"] < cheapest[c["category_id"]]["price_per_day"]:
            cheapest[c["category_id"]] = c
    for c in cars:
        c["badge"] = None
        if c["id"] in popular_ids:
            c["badge"] = "Most booked"
        elif count[c["category_id"]] > 1 and cheapest[c["category_id"]]["id"] == c["id"]:
            c["badge"] = "Best value"
        elif c["fuel_type"] in ("ELECTRIC", "HYBRID"):
            c["badge"] = c["fuel_type"].title()
    return cars


# ---------- Llogaria ----------

class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=100)
    phone: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


@router.post("/auth/register")
def register(body: RegisterIn):
    if db.query_one("SELECT id FROM users WHERE email = ?", body.email.lower()):
        raise HTTPException(409, "This email is already registered.")
    user_id = db.insert(
        "INSERT INTO users (full_name, email, password_hash, phone) VALUES (?, ?, ?, ?)",
        body.full_name.strip(), body.email.lower(), hash_password(body.password), body.phone,
    )
    user = db.query_one("SELECT id, full_name, email, phone, role FROM users WHERE id = ?", user_id)
    return {"token": create_token(user), "user": user}


@router.post("/auth/login")
def login(body: LoginIn):
    row = db.query_one("SELECT id, full_name, email, phone, role, is_active, password_hash FROM users WHERE email = ?",
                       body.email.lower())
    if not row or not verify_password(body.password, row.pop("password_hash")):
        raise HTTPException(401, "Wrong email or password.")
    if not row.pop("is_active"):
        raise HTTPException(403, "Your account has been deactivated. Please contact us.")
    return {"token": create_token(row), "user": row}


@router.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return user


# ---------- Veturat ----------

@router.get("/categories")
def categories():
    return db.query("SELECT id, name, description FROM categories ORDER BY name")


@router.get("/locations")
def locations():
    return db.query("SELECT id, name, city, address, phone FROM locations ORDER BY id")


@router.get("/cars")
def list_cars(
    category_id: int | None = None,
    transmission: str | None = None,
    min_seats: int | None = None,
    max_price: float | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
):
    where, params = ["c.status = 'AVAILABLE'"], []
    if category_id:
        where.append("c.category_id = ?"); params.append(category_id)
    if transmission:
        where.append("c.transmission = ?"); params.append(transmission.upper())
    if min_seats:
        where.append("c.seats >= ?"); params.append(min_seats)
    if max_price:
        where.append("c.price_per_day <= ?"); params.append(max_price)
    if start_date and end_date:
        where.append("""NOT EXISTS (SELECT 1 FROM reservations r WHERE r.car_id = c.id
                        AND r.status <> 'CANCELLED' AND r.start_date < ? AND ? < r.end_date)""")
        params += [end_date, start_date]
    cars = db.query(CAR_SELECT + " WHERE " + " AND ".join(where) + " ORDER BY c.price_per_day", *params)
    all_cars = add_badges(db.query(CAR_SELECT + " WHERE c.status = 'AVAILABLE'"))
    badges = {c["id"]: c["badge"] for c in all_cars}
    for c in cars:
        c["badge"] = badges.get(c["id"])
    return cars


@router.get("/cars/{car_id}")
def get_car(car_id: int):
    car = db.query_one(CAR_SELECT + " WHERE c.id = ?", car_id)
    if not car:
        raise HTTPException(404, "Car not found.")
    return car


# ---------- Preferencat dhe rekomandimet ----------

class PreferencesIn(BaseModel):
    max_budget_per_day: float | None = Field(default=None, gt=0)
    preferred_category_id: int | None = None
    transmission: str | None = Field(default=None, pattern="^(MANUAL|AUTOMATIC)$")
    min_seats: int | None = Field(default=None, ge=2, le=9)


@router.get("/me/preferences")
def get_preferences(user: dict = Depends(current_user)):
    return db.query_one(
        "SELECT max_budget_per_day, preferred_category_id, transmission, min_seats FROM user_preferences WHERE user_id = ?",
        user["id"],
    ) or {}


@router.put("/me/preferences")
def save_preferences(body: PreferencesIn, user: dict = Depends(current_user)):
    db.execute(
        """MERGE user_preferences AS t USING (SELECT ? AS user_id) AS s ON t.user_id = s.user_id
           WHEN MATCHED THEN UPDATE SET max_budget_per_day = ?, preferred_category_id = ?, transmission = ?,
                min_seats = ?, updated_at = SYSUTCDATETIME()
           WHEN NOT MATCHED THEN INSERT (user_id, max_budget_per_day, preferred_category_id, transmission, min_seats)
                VALUES (?, ?, ?, ?, ?);""",
        user["id"], body.max_budget_per_day, body.preferred_category_id, body.transmission, body.min_seats,
        user["id"], body.max_budget_per_day, body.preferred_category_id, body.transmission, body.min_seats,
    )
    return {"ok": True}


@router.post("/recommendations")
def recommendations(body: PreferencesIn):
    prefs = body.model_dump()
    if body.preferred_category_id:
        cat = db.query_one("SELECT name FROM categories WHERE id = ?", body.preferred_category_id)
        prefs["preferred_category_name"] = cat["name"] if cat else None
    cars = add_badges(db.query(CAR_SELECT + " WHERE c.status = 'AVAILABLE'"))
    return recommender.recommend(cars, prefs)


# ---------- Rezervimet e klientit ----------

class ReservationIn(BaseModel):
    car_id: int
    start_date: date
    end_date: date
    pickup_location_id: int | None = None


RES_SELECT = """
SELECT r.id, r.start_date, r.end_date, r.total_price, r.status, r.damage_charge, r.created_at,
       r.car_id, c.brand, c.model, c.image_url, c.deposit, c.plate_number,
       u.id AS user_id, u.full_name, u.email, u.phone,
       l.name AS pickup_location,
       (SELECT COUNT(*) FROM damages d WHERE d.reservation_id = r.id AND d.status <> 'REJECTED') AS damage_count,
       (SELECT rv.rating FROM reviews rv WHERE rv.reservation_id = r.id) AS review_rating
FROM reservations r
JOIN cars c ON c.id = r.car_id
JOIN users u ON u.id = r.user_id
LEFT JOIN locations l ON l.id = r.pickup_location_id
"""


@router.post("/reservations")
def create_reservation(body: ReservationIn, user: dict = Depends(current_user)):
    if body.start_date < date.today():
        raise HTTPException(400, "The pick-up date cannot be in the past.")
    if body.end_date <= body.start_date:
        raise HTTPException(400, "The drop-off date must be after the pick-up date.")
    car = db.query_one("SELECT id, price_per_day, status, location_id FROM cars WHERE id = ?", body.car_id)
    if not car or car["status"] != "AVAILABLE":
        raise HTTPException(404, "This car is not available.")
    days = (body.end_date - body.start_date).days
    try:
        res_id = db.insert(
            """INSERT INTO reservations (user_id, car_id, start_date, end_date, total_price, pickup_location_id)
               VALUES (?, ?, ?, ?, ?, ?)""",
            user["id"], body.car_id, body.start_date, body.end_date, days * car["price_per_day"],
            body.pickup_location_id or car["location_id"],
        )
    except pyodbc.Error as e:
        if "rezervuar" in str(e):
            raise HTTPException(409, "This car is already booked for these dates. Please choose other dates.")
        raise
    return db.query_one(RES_SELECT + " WHERE r.id = ?", res_id)


@router.get("/me/reservations")
def my_reservations(user: dict = Depends(current_user)):
    return db.query(RES_SELECT + " WHERE r.user_id = ? ORDER BY r.start_date DESC", user["id"])


@router.post("/reservations/{res_id}/cancel")
def cancel_reservation(res_id: int, user: dict = Depends(current_user)):
    res = db.query_one("SELECT user_id, status FROM reservations WHERE id = ?", res_id)
    if not res or (res["user_id"] != user["id"] and user["role"] != "ADMIN"):
        raise HTTPException(404, "Reservation not found.")
    if res["status"] not in ("PENDING", "CONFIRMED"):
        raise HTTPException(400, "This reservation can no longer be cancelled.")
    db.execute("UPDATE reservations SET status = 'CANCELLED' WHERE id = ?", res_id)
    return {"ok": True}
