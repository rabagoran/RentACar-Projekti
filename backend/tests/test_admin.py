"""Paneli i adminit: konfirmimi, veturat, inspektimet, dëmtimet, mesazhet."""
from conftest import free_car, photo

NEW_CAR = {"category_id": 1, "location_id": 1, "brand": "Test", "model": "Car", "year": 2024,
           "transmission": "MANUAL", "seats": 4, "price_per_day": 20}


def test_admin_confirms_and_rejects_reservations(client, admin, new_user, trip):
    car = free_car(client, *trip)
    res_id = client.post("/api/reservations", headers=new_user["headers"],
                         json={"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]}).json()["id"]
    assert client.patch(f"/api/admin/reservations/{res_id}", headers=admin, json={"status": "CONFIRMED"}).status_code == 200
    assert client.patch(f"/api/admin/reservations/{res_id}", headers=admin, json={"status": "DONE"}).status_code == 422


def test_create_and_delete_a_car_without_history(client, admin):
    car = client.post("/api/admin/cars", headers=admin, json=NEW_CAR).json()
    assert client.delete(f"/api/admin/cars/{car['id']}", headers=admin).status_code == 200
    assert client.get(f"/api/cars/{car['id']}").status_code == 404


def test_car_with_booking_history_cannot_be_deleted(client, admin):
    with_history = next(c for c in client.get("/api/admin/cars", headers=admin).json() if c["bookings"] > 0)
    response = client.delete(f"/api/admin/cars/{with_history['id']}", headers=admin)
    assert response.status_code == 409
    assert "Deactivate" in response.json()["detail"]


def test_car_with_open_bookings_cannot_be_deactivated(client, admin, new_user, trip):
    car = free_car(client, *trip)
    client.post("/api/reservations", headers=new_user["headers"],
                json={"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]})
    full = client.get(f"/api/cars/{car['id']}").json()
    body = {k: full[k] for k in ("category_id", "location_id", "brand", "model", "year", "transmission", "seats",
                                 "price_per_day", "fuel_type", "deposit", "plate_number", "description", "image_url")}
    response = client.put(f"/api/admin/cars/{car['id']}", headers=admin, json={**body, "status": "INACTIVE"})
    assert response.status_code == 409


def test_deactivated_car_is_hidden_from_clients(client, admin):
    car = client.post("/api/admin/cars", headers=admin, json=NEW_CAR).json()
    client.put(f"/api/admin/cars/{car['id']}", headers=admin, json={**NEW_CAR, "status": "INACTIVE"})
    assert car["id"] not in {c["id"] for c in client.get("/api/cars").json()}
    client.delete(f"/api/admin/cars/{car['id']}", headers=admin)


def test_pickup_inspection_needs_a_confirmed_reservation(client, admin, new_user, trip):
    car = free_car(client, *trip)
    res_id = client.post("/api/reservations", headers=new_user["headers"],
                         json={"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]}).json()["id"]
    response = client.post(f"/api/admin/reservations/{res_id}/inspections", headers=admin,
                           data={"type": "PICKUP"}, files={"front": photo("FRONT")})
    assert response.status_code == 400   # ende PENDING


def test_full_rental_flow_detects_damage(client, admin, completed_reservation):
    res_id = completed_reservation["id"]
    analysis = completed_reservation["return"]["analysis"]
    assert analysis and analysis[0]["angle"] == "FRONT"
    assert analysis[0]["regions"] >= 1, "the demo return photo has painted-on damage that must be found"

    report = client.get(f"/api/reservations/{res_id}/report", headers=completed_reservation["user"]["headers"]).json()
    assert report["reservation"]["status"] == "COMPLETED"
    assert {i["type"] for i in report["inspections"]} == {"PICKUP", "RETURN"}
    assert report["damages"] and all(d["status"] == "DETECTED" for d in report["damages"])

    # mileage nga inspektimi rifreskon kilometrat e veturës
    car = next(c for c in client.get("/api/admin/maintenance", headers=admin).json() if c["id"] == completed_reservation["car"]["id"])
    assert car["mileage_km"] >= 50400


def test_confirming_damage_is_charged_to_the_client(client, admin, completed_reservation):
    res_id = completed_reservation["id"]
    headers = completed_reservation["user"]["headers"]
    damage = client.get(f"/api/reservations/{res_id}/report", headers=headers).json()["damages"][0]
    assert client.patch(f"/api/admin/damages/{damage['id']}", headers=admin,
                        json={"status": "CONFIRMED", "estimated_cost": 150}).status_code == 200
    report = client.get(f"/api/reservations/{res_id}/report", headers=headers).json()
    assert report["summary"]["confirmed_cost"] == 150
    assert report["reservation"]["damage_charge"] == 150


def test_other_clients_cannot_see_a_report(client, demo_client, completed_reservation):
    assert client.get(f"/api/reservations/{completed_reservation['id']}/report", headers=demo_client).status_code == 404


def test_contact_message_reaches_the_admin(client, admin):
    sent = client.post("/api/contact", json={"name": "Testues", "email": "testues@example.com",
                                             "subject": "Pyetje testi", "message": "A keni karrige për fëmijë?"})
    assert sent.status_code == 200
    messages = client.get("/api/admin/messages", headers=admin).json()
    msg = next(m for m in messages if m["subject"] == "Pyetje testi")
    assert msg["is_read"] is False
    assert client.patch(f"/api/admin/messages/{msg['id']}", headers=admin, json={"is_read": True}).status_code == 200
    assert client.delete(f"/api/admin/messages/{msg['id']}", headers=admin).status_code == 200
