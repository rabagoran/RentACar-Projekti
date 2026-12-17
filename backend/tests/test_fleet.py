"""Mirëmbajtja e flotës: kujtesat e servisit, regjistrimit dhe sigurimit."""
from datetime import date, timedelta

import pytest

from app.routes.fleet import with_reminders


def car_data(**overrides) -> dict:
    """Një veturë "në rregull": servisi i bërë, regjistrimi dhe sigurimi larg afatit."""
    today = date.today()
    car = {
        "mileage_km": 50000, "last_service_km": 48000, "service_interval_km": 15000,
        "last_service_date": (today - timedelta(days=60)).isoformat(),
        "registration_expiry": (today + timedelta(days=200)).isoformat(),
        "insurance_expiry": (today + timedelta(days=200)).isoformat(),
    }
    return {**car, **overrides}


def kinds(car: dict) -> dict:
    return {a["kind"]: a["level"] for a in with_reminders(car)["alerts"]}


def test_car_in_order_has_no_reminders():
    assert kinds(car_data()) == {}


@pytest.mark.parametrize("mileage, expected", [(61500, None), (62200, "soon"), (63000, "overdue"), (64000, "overdue")])
def test_service_by_mileage(mileage, expected):
    # servisi i fundit në 48 000 km + 15 000 = servisi i radhës në 63 000 km; kujtesa 1000 km para
    assert kinds(car_data(mileage_km=mileage)).get("SERVICE") == expected


def test_yearly_service_even_with_few_kilometres():
    old = (date.today() - timedelta(days=370)).isoformat()
    assert kinds(car_data(last_service_date=old))["SERVICE"] == "overdue"


@pytest.mark.parametrize("days, expected", [(45, None), (20, "soon"), (0, "soon"), (-3, "overdue")])
def test_registration_and_insurance_expiry(days, expected):
    day = (date.today() + timedelta(days=days)).isoformat()
    assert kinds(car_data(registration_expiry=day)).get("REGISTRATION") == expected
    assert kinds(car_data(insurance_expiry=day)).get("INSURANCE") == expected


def test_missing_dates_are_reported():
    assert kinds(car_data(registration_expiry=None))["REGISTRATION"] == "soon"


def test_recording_a_service_clears_the_reminder(client, admin):
    car_id = client.get("/api/admin/maintenance", headers=admin).json()[0]["id"]
    expiry = (date.today() + timedelta(days=365)).isoformat()
    client.put(f"/api/admin/cars/{car_id}/fleet-info", headers=admin, json={
        "mileage_km": 90000, "service_interval_km": 15000, "last_service_km": 70000,
        "last_service_date": (date.today() - timedelta(days=30)).isoformat(),
        "registration_expiry": expiry, "insurance_expiry": expiry,
    })
    before = client.get("/api/admin/maintenance", headers=admin).json()
    assert any(a["kind"] == "SERVICE" for a in next(c for c in before if c["id"] == car_id)["alerts"])

    response = client.post(f"/api/admin/cars/{car_id}/maintenance", headers=admin, json={
        "type": "SERVICE", "service_date": date.today().isoformat(), "mileage_km": 90100, "cost": 150})
    assert response.status_code == 200
    car = response.json()["car"]
    assert car["last_service_km"] == 90100 and car["mileage_km"] == 90100
    assert not any(a["kind"] == "SERVICE" for a in car["alerts"])


def test_insurance_renewal_needs_the_new_expiry_date(client, admin):
    car_id = client.get("/api/admin/maintenance", headers=admin).json()[1]["id"]
    today = date.today().isoformat()
    assert client.post(f"/api/admin/cars/{car_id}/maintenance", headers=admin,
                       json={"type": "INSURANCE", "service_date": today}).status_code == 400
    until = (date.today() + timedelta(days=365)).isoformat()
    response = client.post(f"/api/admin/cars/{car_id}/maintenance", headers=admin,
                           json={"type": "INSURANCE", "service_date": today, "valid_until": until, "cost": 400})
    assert response.json()["car"]["insurance_expiry"] == until


def test_future_maintenance_date_is_rejected(client, admin):
    car_id = client.get("/api/admin/maintenance", headers=admin).json()[0]["id"]
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    response = client.post(f"/api/admin/cars/{car_id}/maintenance", headers=admin,
                           json={"type": "REPAIR", "service_date": tomorrow})
    assert response.status_code == 400
