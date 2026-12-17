"""Vlerësimet dhe komentet e klientëve për veturat."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..security import admin_user, current_user

router = APIRouter(prefix="/api")


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


def _public_name(full_name: str) -> str:
    """'Arta Krasniqi' -> 'Arta K.' – mbiemri nuk shfaqet publikisht."""
    parts = (full_name or "").split()
    if not parts:
        return "Client"
    return parts[0] + (f" {parts[-1][0]}." if len(parts) > 1 else "")


@router.get("/cars/{car_id}/reviews")
def car_reviews(car_id: int):
    rows = db.query(
        """SELECT rv.id, rv.rating, rv.comment, rv.created_at, u.full_name
           FROM reviews rv JOIN users u ON u.id = rv.user_id
           WHERE rv.car_id = ? ORDER BY rv.created_at DESC""", car_id)
    for r in rows:
        r["author"] = _public_name(r.pop("full_name"))
    return rows


@router.get("/reviews/featured")
def featured_reviews():
    """Për faqen kryesore: nota mesatare e të gjitha vlerësimeve dhe disa komente të mira me tekst."""
    summary = db.query_one("""SELECT COUNT(*) AS count,
                                     CAST(AVG(CAST(rating AS DECIMAL(4,2))) AS DECIMAL(3,1)) AS average FROM reviews""")
    items = db.query(
        """SELECT TOP 20 rv.rating, rv.comment, rv.created_at, u.full_name, c.brand + ' ' + c.model AS car
           FROM reviews rv JOIN users u ON u.id = rv.user_id JOIN cars c ON c.id = rv.car_id
           WHERE rv.rating >= 4 AND rv.comment IS NOT NULL AND LEN(rv.comment) >= 20
           ORDER BY rv.rating DESC, rv.created_at DESC""")
    unique, seen = [], set()
    for r in items:                       # pa komente të përsëritura
        if r["comment"] in seen:
            continue
        seen.add(r["comment"])
        r["author"] = _public_name(r.pop("full_name"))
        unique.append(r)
    return {**summary, "items": unique[:3]}


@router.post("/reservations/{res_id}/review")
def create_review(res_id: int, body: ReviewIn, user: dict = Depends(current_user)):
    res = db.query_one("SELECT user_id, car_id, status FROM reservations WHERE id = ?", res_id)
    if not res or res["user_id"] != user["id"]:
        raise HTTPException(404, "Reservation not found.")
    if res["status"] != "COMPLETED":
        raise HTTPException(400, "You can review a car after you have returned it.")
    if db.query_one("SELECT id FROM reviews WHERE reservation_id = ?", res_id):
        raise HTTPException(409, "You have already reviewed this booking.")
    comment = (body.comment or "").strip() or None
    review_id = db.insert(
        "INSERT INTO reviews (reservation_id, car_id, user_id, rating, comment) VALUES (?, ?, ?, ?, ?)",
        res_id, res["car_id"], user["id"], body.rating, comment)
    return {"id": review_id, "rating": body.rating, "comment": comment}


# ---------- Administratori ----------

@router.get("/admin/reviews", dependencies=[Depends(admin_user)])
def all_reviews():
    return db.query(
        """SELECT rv.id, rv.reservation_id, rv.rating, rv.comment, rv.created_at,
                  c.brand + ' ' + c.model AS car, u.full_name AS client, u.email
           FROM reviews rv JOIN cars c ON c.id = rv.car_id JOIN users u ON u.id = rv.user_id
           ORDER BY rv.created_at DESC""")


@router.delete("/admin/reviews/{review_id}", dependencies=[Depends(admin_user)])
def delete_review(review_id: int):
    """P.sh. për komente fyese ose spam."""
    if not db.execute("DELETE FROM reviews WHERE id = ?", review_id):
        raise HTTPException(404, "Review not found.")
    return {"ok": True}
