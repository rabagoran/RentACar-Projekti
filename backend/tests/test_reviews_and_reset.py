"""Vlerësimet e klientëve dhe rivendosja e fjalëkalimit."""
from conftest import free_car, login


# ---------- Vlerësimet ----------

def test_review_only_after_the_car_is_returned(client, new_user, trip):
    car = free_car(client, *trip)
    res_id = client.post("/api/reservations", headers=new_user["headers"],
                         json={"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]}).json()["id"]
    response = client.post(f"/api/reservations/{res_id}/review", headers=new_user["headers"], json={"rating": 5})
    assert response.status_code == 400


def test_review_a_completed_rental_once(client, completed_reservation):
    res_id = completed_reservation["id"]
    headers = completed_reservation["user"]["headers"]
    body = {"rating": 4, "comment": "Vetura ishte e pastër dhe e rehatshme."}
    assert client.post(f"/api/reservations/{res_id}/review", headers=headers, json=body).status_code == 200
    assert client.post(f"/api/reservations/{res_id}/review", headers=headers, json=body).status_code == 409

    reviews = client.get(f"/api/cars/{completed_reservation['car']['id']}/reviews").json()
    mine = next(r for r in reviews if r["comment"] == body["comment"])
    assert mine["rating"] == 4
    assert mine["author"] == "Test K."          # mbiemri nuk shfaqet publikisht

    booking = next(r for r in client.get("/api/me/reservations", headers=headers).json() if r["id"] == res_id)
    assert booking["review_rating"] == 4


def test_cannot_review_someone_elses_rental(client, demo_client, completed_reservation):
    response = client.post(f"/api/reservations/{completed_reservation['id']}/review", headers=demo_client, json={"rating": 1})
    assert response.status_code == 404


def test_rating_must_be_between_1_and_5(client, completed_reservation):
    headers = completed_reservation["user"]["headers"]
    for rating in (0, 6):
        response = client.post(f"/api/reservations/{completed_reservation['id']}/review", headers=headers, json={"rating": rating})
        assert response.status_code == 422


def test_featured_reviews_have_no_duplicates(client):
    data = client.get("/api/reviews/featured").json()
    assert data["count"] > 0 and 1 <= data["average"] <= 5
    comments = [r["comment"] for r in data["items"]]
    assert len(comments) == len(set(comments))


# ---------- Rivendosja e fjalëkalimit ----------

def _reset_token(client, email: str) -> str:
    reply = client.post("/api/auth/forgot-password", json={"email": email}).json()
    return reply["demo_link"].split("token=")[1]


def test_reset_password_flow(client, new_user):
    token = _reset_token(client, new_user["email"])
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "FjalekalimIRi1!"}).status_code == 200
    assert login(client, new_user["email"], "FjalekalimIRi1!")
    old = client.post("/api/auth/login", json={"email": new_user["email"], "password": new_user["password"]})
    assert old.status_code == 401


def test_reset_link_works_only_once(client, new_user):
    token = _reset_token(client, new_user["email"])
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "Pare12345!"}).status_code == 200
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "Dyte12345!"}).status_code == 400


def test_new_reset_link_cancels_the_old_one(client, new_user):
    first = _reset_token(client, new_user["email"])
    _reset_token(client, new_user["email"])
    assert client.post("/api/auth/reset-password", json={"token": first, "password": "Testim999!"}).status_code == 400


def test_unknown_email_gets_the_same_answer_without_a_link(client, new_user):
    known = client.post("/api/auth/forgot-password", json={"email": new_user["email"]}).json()
    unknown = client.post("/api/auth/forgot-password", json={"email": "askush@example.com"}).json()
    assert known["message"] == unknown["message"]   # nuk zbulohet kush ka llogari
    assert "demo_link" not in unknown


def test_invalid_token_is_rejected(client):
    response = client.post("/api/auth/reset-password", json={"token": "x" * 43, "password": "Testim123!"})
    assert response.status_code == 400
