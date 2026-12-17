"""Llogaria: regjistrimi, kyçja, token-at, rolet dhe bllokimi i përdoruesve."""
from conftest import ADMIN, CLIENT, auth, login


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_register_and_me(client, new_user):
    me = client.get("/api/auth/me", headers=new_user["headers"])
    assert me.status_code == 200
    assert me.json()["email"] == new_user["email"]
    assert me.json()["role"] == "CLIENT"


def test_register_same_email_twice_is_rejected(client, new_user):
    response = client.post("/api/auth/register",
                           json={"full_name": "Kopje", "email": new_user["email"], "password": "Testim123!"})
    assert response.status_code == 409


def test_register_needs_a_strong_enough_password(client):
    response = client.post("/api/auth/register",
                           json={"full_name": "Test", "email": "short@example.com", "password": "123"})
    assert response.status_code == 422


def test_login_with_wrong_password_fails(client):
    response = client.post("/api/auth/login", json={"email": CLIENT[0], "password": "gabim-gabim"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Wrong email or password."


def test_login_unknown_email_gives_the_same_error(client):
    response = client.post("/api/auth/login", json={"email": "nuk-ekziston@example.com", "password": "Testim123!"})
    assert response.status_code == 401


def test_protected_route_needs_a_token(client):
    assert client.get("/api/me/reservations").status_code == 401


def test_forged_token_is_rejected(client):
    """Një token i nënshkruar me çelës tjetër (p.sh. sulmuesi e di çelësin e paracaktuar) nuk pranohet."""
    import jwt
    fake = jwt.encode({"sub": "1", "role": "ADMIN", "exp": 9999999999}, "ndrysho-kete-celes-ne-prodhim", algorithm="HS256")
    assert client.get("/api/admin/stats", headers=auth(fake)).status_code == 401


def test_client_cannot_open_admin_routes(client, demo_client):
    for path in ("/api/admin/stats", "/api/admin/users", "/api/admin/reservations", "/api/admin/maintenance"):
        assert client.get(path, headers=demo_client).status_code == 403, path


def test_admin_can_open_admin_routes(client, admin):
    stats = client.get("/api/admin/stats", headers=admin)
    assert stats.status_code == 200
    assert {"revenue", "reservations", "reminders", "unread_messages"} <= stats.json().keys()


def test_blocked_user_cannot_log_in_and_old_token_stops_working(client, admin, new_user):
    assert client.patch(f"/api/admin/users/{new_user['id']}", headers=admin, json={"is_active": False}).status_code == 200
    assert client.post("/api/auth/login", json={"email": new_user["email"], "password": new_user["password"]}).status_code == 403
    assert client.get("/api/auth/me", headers=new_user["headers"]).status_code == 401

    assert client.patch(f"/api/admin/users/{new_user['id']}", headers=admin, json={"is_active": True}).status_code == 200
    assert login(client, new_user["email"], new_user["password"])


def test_admin_cannot_block_themselves(client, admin):
    me = client.get("/api/auth/me", headers=admin).json()
    assert client.patch(f"/api/admin/users/{me['id']}", headers=admin, json={"is_active": False}).status_code == 400
    assert login(client, *ADMIN)
