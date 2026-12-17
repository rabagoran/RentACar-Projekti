"""
Përgatitja e testeve.

Testet punojnë me një databazë TË VEÇANTË (RentACar_Test) dhe me një dosje të përkohshme për fotot,
që të mos prekin kurrë të dhënat demo ose fotot e vërteta. Databaza krijohet në fillim (me seed.py)
dhe fshihet në fund.

    cd backend
    .venv\\Scripts\\python.exe -m pytest            # të gjitha testet
    .venv\\Scripts\\python.exe -m pytest -k review  # vetëm testet që kanë "review" në emër
"""
import itertools
import os
import shutil
import sys
import tempfile
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="rentacar-test-"))

# Duhet të vendosen PARA se të importohet app (config i lexon një herë).
os.environ["DB_NAME"] = "RentACar_Test"
os.environ["UPLOAD_DIR"] = str(TMP / "uploads")
os.environ["JWT_SECRET"] = "test-secret-" + "x" * 60
os.environ["SHOW_RESET_LINK"] = "on"
os.environ["AI_VERIFICATION"] = "off"
os.environ["SMTP_HOST"] = ""
os.environ["DAMAGE_MODEL"] = "off"
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

DEMO = BACKEND / "demo"
ADMIN = ("admin@example.com", "Admin123!")
CLIENT = ("klient@example.com", "Klient123!")


@pytest.fixture(scope="session", autouse=True)
def database():
    import pyodbc
    import seed
    from app import config, db

    # mbrojtje: testet nuk lejohen kurrë mbi bazën e vërtetë
    assert config.DB_NAME.endswith("_Test"), config.DB_NAME
    seed.ensure_schema()
    seed.reset()
    seed.seed()
    yield
    master = pyodbc.connect(db.connection_string("master"), autocommit=True)
    master.cursor().execute(f"ALTER DATABASE [{config.DB_NAME}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
                            f"DROP DATABASE [{config.DB_NAME}]")
    master.close()
    shutil.rmtree(TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def client(database):
    from app.main import app
    return TestClient(app)


def login(client, email, password) -> str:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def admin(client):
    return auth(login(client, *ADMIN))


@pytest.fixture(scope="session")
def demo_client(client):
    return auth(login(client, *CLIENT))


@pytest.fixture
def new_user(client):
    """Regjistron një klient të ri (email unik) dhe kthen {headers, id, email, password}."""
    email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    password = "Testim123!"
    response = client.post("/api/auth/register", json={"full_name": "Test Klient", "email": email, "password": password})
    assert response.status_code == 200, response.text
    data = response.json()
    return {"headers": auth(data["token"]), "id": data["user"]["id"], "email": email, "password": password}


# Çdo test merr një periudhë të vetën në të ardhmen, që rezervimet e testeve të mos mbivendosen.
_windows = itertools.count()


@pytest.fixture
def trip():
    n = next(_windows)
    start = date.today() + timedelta(days=60 + n * 9)
    return start.isoformat(), (start + timedelta(days=3)).isoformat()


def free_car(client, start, end) -> dict:
    cars = client.get("/api/cars", params={"start_date": start, "end_date": end}).json()
    assert cars, "no free car for the test dates"
    return cars[0]


def photo(name: str, folder: str = "para") -> tuple:
    return (f"{name}.jpg", (DEMO / folder / f"{name}.jpg").read_bytes(), "image/jpeg")


@pytest.fixture
def completed_reservation(client, admin, new_user, trip):
    """Rrjedha e plotë: rezervimi -> konfirmimi -> inspektimi i marrjes -> inspektimi i kthimit."""
    car = free_car(client, *trip)
    res = client.post("/api/reservations", headers=new_user["headers"],
                      json={"car_id": car["id"], "start_date": trip[0], "end_date": trip[1]})
    assert res.status_code == 200, res.text
    res_id = res.json()["id"]
    assert client.patch(f"/api/admin/reservations/{res_id}", headers=admin, json={"status": "CONFIRMED"}).status_code == 200
    pickup = client.post(f"/api/admin/reservations/{res_id}/inspections", headers=admin,
                         data={"type": "PICKUP", "mileage_km": "50000"}, files={"front": photo("FRONT")})
    assert pickup.status_code == 200, pickup.text
    ret = client.post(f"/api/admin/reservations/{res_id}/inspections", headers=admin,
                      data={"type": "RETURN", "mileage_km": "50400"}, files={"front": photo("FRONT", "pas")})
    assert ret.status_code == 200, ret.text
    return {"id": res_id, "car": car, "user": new_user, "return": ret.json()}
