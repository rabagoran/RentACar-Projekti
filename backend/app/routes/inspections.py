"""
Inspektimi me foto dhe detektimi i dëmtimeve.

Rrjedha:
  1. Rezervimi CONFIRMED  -> administratori bën inspektimin PICKUP (fotot para marrjes) -> ACTIVE
  2. Rezervimi ACTIVE     -> administratori bën inspektimin RETURN (fotot pas kthimit)
                             -> sistemi krahason çdo kënd me OpenCV (+ AI opsionale)
                             -> dëmtimet ruhen si DETECTED -> COMPLETED
  3. Administratori i shqyrton: CONFIRMED (i ngarkohet klientit) ose REJECTED.
"""
import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .. import config, db
from ..damage import ai_verifier, detector, model_detector
from ..security import admin_user, current_user
from .public import RES_SELECT

router = APIRouter(prefix="/api")

ANGLES = ("FRONT", "REAR", "LEFT", "RIGHT")
AI_TYPE_TO_SEVERITY_FLOOR = {"crack": "MODERATE", "broken_part": "SEVERE"}


def _folder(res_id: int) -> Path:
    path = config.UPLOAD_DIR / "reservations" / str(res_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _url(path: str | Path) -> str:
    return "/uploads/" + Path(path).relative_to(config.UPLOAD_DIR).as_posix()


async def _save_photo(upload: UploadFile, target: Path) -> None:
    if not (upload.content_type or "").startswith("image/"):
        raise HTTPException(400, f"{upload.filename} is not an image.")
    data = await upload.read()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(400, "The photo is larger than 15 MB.")
    target.write_bytes(data)


def recompute_charge(res_id: int) -> None:
    db.execute(
        """UPDATE reservations SET damage_charge =
               (SELECT ISNULL(SUM(estimated_cost), 0) FROM damages WHERE reservation_id = ? AND status = 'CONFIRMED')
           WHERE id = ?""",
        res_id, res_id,
    )


def _analyze_angle(res_id: int, angle: str, before: Path, after: Path) -> dict:
    prefix = _folder(res_id) / f"analysis_{angle}"
    model = model_detector.detect if model_detector.enabled() else None
    result = detector.analyze(before, after, prefix, model=model)

    for region in result.regions:
        verdict = None
        if config.AI_VERIFICATION:
            before_crop, after_crop = detector.crop_pair(result.before_path, result.aligned_path, region)
            verdict = ai_verifier.verify(before_crop, after_crop)
        severity, damage_type, ai_text, confidence = region.severity, region.damage_type, None, region.confidence
        if verdict:
            damage_type = verdict["damage_type"] or damage_type
            ai_text = verdict["explanation"][:400]
            if verdict["is_new_damage"]:
                severity = verdict["severity"]
                confidence = min(0.99, confidence + 0.1)
            else:
                confidence = round(confidence * 0.4, 3)   # AI thotë që s'është dëm -> besueshmëri e ulët
        db.insert(
            """INSERT INTO damages (reservation_id, angle, box_x, box_y, box_w, box_h, area_percent, confidence,
                                    severity, damage_type, ai_verdict, estimated_cost, detected_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            res_id, angle, region.x, region.y, region.w, region.h, region.area_percent, confidence,
            severity, damage_type, ai_text, detector.REPAIR_COST_EUR[severity], region.source,
        )
    summary = {
        "angle": angle,
        "regions": len(result.regions),
        "alignment_quality": result.alignment_quality,
        "warnings": result.warnings,
    }
    # ruhet pranë fotove që raporti t'i tregojë paralajmërimet edhe më vonë
    (prefix.parent / f"analysis_{angle}.json").write_text(json.dumps(summary), encoding="utf-8")
    return summary


@router.post("/admin/reservations/{res_id}/inspections")
async def create_inspection(
    res_id: int,
    type: str = Form(..., pattern="^(PICKUP|RETURN)$"),
    mileage_km: int | None = Form(None, ge=0),
    fuel_level: int | None = Form(None, ge=0, le=100),
    notes: str | None = Form(None, max_length=500),
    front: UploadFile | None = File(None),
    rear: UploadFile | None = File(None),
    left: UploadFile | None = File(None),
    right: UploadFile | None = File(None),
    admin: dict = Depends(admin_user),
):
    res = db.query_one("SELECT id, status FROM reservations WHERE id = ?", res_id)
    if not res:
        raise HTTPException(404, "Reservation not found.")
    expected = "CONFIRMED" if type == "PICKUP" else "ACTIVE"
    if res["status"] != expected:
        raise HTTPException(400, f"A {type} inspection needs a {expected} reservation (current status: {res['status']}).")

    uploads = {a: f for a, f in zip(ANGLES, (front, rear, left, right)) if f is not None and f.filename}
    if not uploads:
        raise HTTPException(400, "Upload at least one photo (front, rear, left or right).")

    pickup_photos = {}
    if type == "RETURN":
        pickup_photos = {
            r["angle"]: r["file_path"] for r in db.query(
                """SELECT p.angle, p.file_path FROM inspection_photos p
                   JOIN inspections i ON i.id = p.inspection_id
                   WHERE i.reservation_id = ? AND i.type = 'PICKUP'""", res_id)
        }
        if not set(uploads) & set(pickup_photos):
            raise HTTPException(400, "Return photos must use the same angles as the pick-up photos: "
                                     + ", ".join(pickup_photos) + ".")

    saved = {}
    for angle, upload in uploads.items():
        target = _folder(res_id) / f"{type}_{angle}.jpg"
        await _save_photo(upload, target)
        saved[angle] = target

    inspection_id = db.insert(
        """INSERT INTO inspections (reservation_id, type, performed_by, mileage_km, fuel_level, notes)
           VALUES (?, ?, ?, ?, ?, ?)""",
        res_id, type, admin["id"], mileage_km, fuel_level, notes,
    )
    if mileage_km is not None:
        # kilometrat e veturës rifreskohen nga inspektimi (për kujtesat e servisit)
        db.execute("""UPDATE cars SET mileage_km = ? WHERE id = (SELECT car_id FROM reservations WHERE id = ?)
                      AND (mileage_km IS NULL OR mileage_km < ?)""", mileage_km, res_id, mileage_km)
    for angle, path in saved.items():
        db.insert("INSERT INTO inspection_photos (inspection_id, angle, file_path) VALUES (?, ?, ?)",
                  inspection_id, angle, str(path.relative_to(config.UPLOAD_DIR).as_posix()))

    analysis = []
    if type == "PICKUP":
        db.execute("UPDATE reservations SET status = 'ACTIVE' WHERE id = ?", res_id)
    else:
        for angle, after in saved.items():
            if angle in pickup_photos:
                before = config.UPLOAD_DIR / pickup_photos[angle]
                # analiza zgjat 1–3 sekonda; ekzekutohet jashtë event-loop-it
                analysis.append(await asyncio.to_thread(_analyze_angle, res_id, angle, before, after))
        db.execute("UPDATE reservations SET status = 'COMPLETED' WHERE id = ?", res_id)

    return {"inspection_id": inspection_id, "analysis": analysis, "ai_verification": config.AI_VERIFICATION}


@router.get("/reservations/{res_id}/report")
def inspection_report(res_id: int, user: dict = Depends(current_user)):
    res = db.query_one(RES_SELECT + " WHERE r.id = ?", res_id)
    if not res or (res["user_id"] != user["id"] and user["role"] != "ADMIN"):
        raise HTTPException(404, "Reservation not found.")

    inspections = db.query(
        """SELECT i.id, i.type, i.mileage_km, i.fuel_level, i.notes, i.created_at, u.full_name AS performed_by
           FROM inspections i JOIN users u ON u.id = i.performed_by
           WHERE i.reservation_id = ? ORDER BY i.created_at""", res_id)
    for insp in inspections:
        insp["photos"] = {
            p["angle"]: "/uploads/" + p["file_path"]
            for p in db.query("SELECT angle, file_path FROM inspection_photos WHERE inspection_id = ?", insp["id"])
        }

    damages = db.query(
        """SELECT id, angle, box_x, box_y, box_w, box_h, area_percent, confidence, severity, damage_type,
                  ai_verdict, estimated_cost, status, detected_by FROM damages WHERE reservation_id = ? ORDER BY angle, id""", res_id)

    analysis = {}
    folder = config.UPLOAD_DIR / "reservations" / str(res_id)
    for angle in ANGLES:
        annotated = folder / f"analysis_{angle}_annotated.jpg"
        if annotated.exists():
            meta_file = folder / f"analysis_{angle}.json"
            meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
            analysis[angle] = {
                "before": _url(folder / f"analysis_{angle}_before.jpg"),
                "annotated": _url(annotated),
                "aligned": _url(folder / f"analysis_{angle}_aligned.jpg"),
                "heatmap": _url(folder / f"analysis_{angle}_heatmap.jpg"),
                "alignment_quality": meta.get("alignment_quality"),
                "warnings": meta.get("warnings", []),
            }

    confirmed = sum(d["estimated_cost"] for d in damages if d["status"] == "CONFIRMED")
    pending = sum(d["estimated_cost"] for d in damages if d["status"] == "DETECTED")
    return {
        "reservation": res,
        "inspections": inspections,
        "damages": damages,
        "analysis": analysis,
        "summary": {
            "confirmed_cost": confirmed,
            "pending_review_cost": pending,
            "deducted_from_deposit": min(confirmed, res["deposit"]),
            "extra_to_pay": max(0, confirmed - res["deposit"]),
            "deposit_refund": max(0, res["deposit"] - confirmed),
        },
    }


class DamageReviewIn(BaseModel):
    status: str = Field(pattern="^(CONFIRMED|REJECTED)$")
    estimated_cost: float | None = Field(default=None, ge=0)


@router.patch("/admin/damages/{damage_id}")
def review_damage(damage_id: int, body: DamageReviewIn, admin: dict = Depends(admin_user)):
    damage = db.query_one("SELECT reservation_id FROM damages WHERE id = ?", damage_id)
    if not damage:
        raise HTTPException(404, "Damage not found.")
    db.execute("UPDATE damages SET status = ?, reviewed_by = ? WHERE id = ?", body.status, admin["id"], damage_id)
    if body.estimated_cost is not None:
        db.execute("UPDATE damages SET estimated_cost = ? WHERE id = ?", body.estimated_cost, damage_id)
    recompute_charge(damage["reservation_id"])
    return {"ok": True}


@router.get("/admin/damages")
def damages_to_review(admin: dict = Depends(admin_user)):
    return db.query(
        """SELECT d.id, d.reservation_id, d.angle, d.severity, d.damage_type, d.confidence, d.estimated_cost,
                  d.status, d.created_at, c.brand + ' ' + c.model AS car, u.full_name AS client
           FROM damages d JOIN reservations r ON r.id = d.reservation_id
           JOIN cars c ON c.id = r.car_id JOIN users u ON u.id = r.user_id
           ORDER BY CASE d.status WHEN 'DETECTED' THEN 0 ELSE 1 END, d.created_at DESC""")
