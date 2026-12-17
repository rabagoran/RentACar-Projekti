"""Veturat, disponueshmëria dhe rezervimet."""
from datetime import date, timedelta

from conftest import free_car


def test_cars_list_has_the_demo_fleet(client):
    cars = client.get("/api/cars").json()
    assert len(cars) >= 25
    assert {"brand", "model", "price_per_day", "rating", "review_count", "badge"} <= cars[0].keys()


def test_filters_by_transmission_and_price(client):
    cars = client.get("/api/cars", params={"transmission": "AUTOMATIC", "max_price": 50}).json()
    assert cars
    assert all(c["transmission"] == "AUTOMATIC" and c["price_per_day"] <= 50 for c in cars)


def test_create_reservation_calculates_the_price(client, new_user, trip):
    car = free_car(client, *trip)
    response = client.post("/api/reservations", headers=new_user["headers"],
                           json={"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]})
    assert response.status_code == 200, response.text
    res = response.json()
    assert res["status"] == "PENDING"
    assert res["total_price"] == 3 * car["price_per_day"]


def test_booked_car_disappears_from_availability(client, new_user, trip):
    car = free_car(client, *trip)
    client.post("/api/reservations", headers=new_user["headers"],
                json={"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]})
    free_ids = {c["id"] for c in client.get("/api/cars", params={"start_date": trip[0], "end_date": trip[1]}).json()}
    assert car["id"] not in free_ids


def test_double_booking_is_blocked_by_the_database_trigger(client, new_user, demo_client, trip):
    car = free_car(client, *trip)
    body = {"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]}
    assert client.post("/api/reservations", headers=new_user["headers"], json=body).status_code == 200
    second = client.post("/api/reservations", headers=demo_client, json=body)
    assert second.status_code == 409
    assert "already booked" in second.json()["detail"]


def test_past_dates_are_rejected(client, new_user):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    response = client.post("/api/reservations", headers=new_user["headers"],
                           json={"car_id": 1, "start_date": yesterday, "end_date": date.today().isoformat()})
    assert response.status_code == 400


def test_return_must_be_after_pick_up(client, new_user, trip):
    response = client.post("/api/reservations", headers=new_user["headers"],
                           json={"car_id": 1, "start_date": trip[0], "end_date": trip[0]})
    assert response.status_code == 400


def test_client_sees_only_their_own_reservations(client, new_user, trip):
    car = free_car(client, *trip)
    client.post("/api/reservations", headers=new_user["headers"],
                json={"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]})
    mine = client.get("/api/me/reservations", headers=new_user["headers"]).json()
    assert len(mine) == 1 and mine[0]["user_id"] == new_user["id"]


def test_client_can_cancel_own_but_not_others(client, new_user, demo_client, trip):
    car = free_car(client, *trip)
    res_id = client.post("/api/reservations", headers=new_user["headers"],
                         json={"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]}).json()["id"]
    assert client.post(f"/api/reservations/{res_id}/cancel", headers=demo_client).status_code == 404
    assert client.post(f"/api/reservations/{res_id}/cancel", headers=new_user["headers"]).status_code == 200
    # pas anulimit vetura është përsëri e lirë
    free_ids = {c["id"] for c in client.get("/api/cars", params={"start_date": trip[0], "end_date": trip[1]}).json()}
    assert car["id"] in free_ids


def test_recommendations_respect_the_budget(client):
    picks = client.post("/api/recommendations", json={"max_budget_per_day": 40, "transmission": "MANUAL"}).json()
    assert picks
    best = picks[0]
    assert best["price_per_day"] <= 40 and best["transmission"] == "MANUAL"
    assert 0 <= best["match"] <= 100 and best["reasons"]
