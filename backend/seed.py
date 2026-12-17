"""
Përgatit bazën e të dhënave për punë dhe prezantim:
  1. krijon databazën RentACar nëse nuk ekziston,
  2. ekzekuton database/schema-sqlserver.sql (nëse tabelat mungojnë) dhe database/02-inspektimi-demtimet.sql,
  3. shton të dhënat demo (kategori, lokacione, 28 vetura, përdorues, rezervime, një inspektim).

    python seed.py            # shton të dhënat vetëm nëse baza është bosh
    python seed.py --reset    # fshin të dhënat ekzistuese dhe i shton nga fillimi
"""
import shutil
import sys
from datetime import date, timedelta

import pyodbc

from app import config, db
from app.routes.inspections import _analyze_angle, _folder, recompute_charge
from app.security import hash_password

ADMIN_EMAIL, ADMIN_PASSWORD = "admin@example.com", "Admin123!"
CLIENT_EMAIL, CLIENT_PASSWORD = "klient@example.com", "Klient123!"

CATEGORIES = [
    ("Mini", "Small city cars that are easy to park."),
    ("Economy", "Fuel-efficient cars, ideal for everyday trips."),
    ("Compact", "Compact hatchbacks with good room for 5 people."),
    ("Comfort", "Comfortable sedans and estates for long journeys."),
    ("SUV", "High seating position and plenty of luggage space."),
    ("Premium", "Luxury cars with full equipment."),
    ("Premium SUV", "Luxury SUVs for business and family."),
    ("Electric", "Fully electric cars with zero emissions."),
    ("Sports", "High performance for a memorable drive."),
]

LOCATIONS = [
    ("Zyra Qendrore", "Prishtinë", "Rr. Nëna Terezë 12", "+383 44 100 200"),
    ("Aeroporti Adem Jashari", "Prishtinë", "Sllatinë e Madhe", "+383 44 100 201"),
    ("Zyra Prizren", "Prizren", "Rr. Remzi Ademaj 5", "+383 44 100 202"),
    ("Zyra Pejë", "Pejë", "Rr. Mbretëresha Teutë 20", "+383 44 100 203"),
]

# brand, model, year, category, transmission, seats, price, fuel, image, description
CARS = [
    ("Fiat", "Panda", 2021, "Mini", "MANUAL", 4, 27, "PETROL", "fiat-panda", "The most affordable car in the fleet – small, simple and very easy to park in town."),
    ("Fiat", "500", 2020, "Mini", "MANUAL", 4, 29, "PETROL", "fiat-500", "The Italian city icon, with a panoramic roof and low fuel consumption."),
    ("Mini", "Cooper", 2024, "Mini", "AUTOMATIC", 4, 52, "PETROL", "mini-cooper", "British style and a sporty drive in a compact size, with automatic gearbox."),
    ("Citroën", "C3", 2024, "Economy", "MANUAL", 5, 31, "PETROL", "citroen-c3", "Economical hatchback with very comfortable seats and soft suspension."),
    ("Toyota", "Yaris", 2021, "Economy", "AUTOMATIC", 5, 32, "HYBRID", "toyota-yaris", "Hybrid that uses about 4 l/100 km – the ideal choice for city driving."),
    ("Opel", "Corsa", 2021, "Economy", "MANUAL", 5, 33, "PETROL", "opel-corsa", "Small outside, roomy inside; a dependable everyday car."),
    ("Renault", "Clio", 2023, "Economy", "MANUAL", 5, 34, "DIESEL", "renault-clio", "Economical diesel with a touchscreen and Apple CarPlay/Android Auto."),
    ("Peugeot", "208", 2022, "Economy", "AUTOMATIC", 5, 36, "PETROL", "peugeot-208", "Modern design with i-Cockpit and an 8-speed automatic gearbox."),
    ("Volkswagen", "Golf", 2021, "Compact", "MANUAL", 5, 42, "DIESEL", "volkswagen-golf", "The benchmark compact – quiet, safe and economical on long trips."),
    ("Audi", "A3", 2022, "Compact", "AUTOMATIC", 5, 72, "PETROL", "audi-a3", "Premium compact sedan with a quality interior and driver assistance."),
    ("Mercedes-Benz", "A-Class", 2021, "Compact", "AUTOMATIC", 5, 79, "PETROL", "mercedes-benz-a-class", "Luxury compact with the MBUX system and ambient lighting."),
    ("Toyota", "Corolla", 2022, "Comfort", "AUTOMATIC", 5, 46, "HYBRID", "toyota-corolla", "Reliable hybrid sedan, quiet and very economical on the motorway."),
    ("Škoda", "Octavia", 2022, "Comfort", "MANUAL", 5, 49, "DIESEL", "skoda-octavia", "Huge 600 l boot – perfect for families and long journeys."),
    ("Dacia", "Duster", 2024, "SUV", "MANUAL", 5, 48, "PETROL", "dacia-duster", "Practical, tough SUV that also handles mountain roads."),
    ("Kia", "Sportage", 2025, "SUV", "AUTOMATIC", 5, 61, "HYBRID", "kia-sportage", "Hybrid family SUV with a curved display and lots of space."),
    ("Nissan", "Qashqai", 2024, "SUV", "AUTOMATIC", 5, 62, "HYBRID", "nissan-qashqai", "Crossover with e-Power – drives like an EV, never needs charging."),
    ("Hyundai", "Tucson", 2024, "SUV", "AUTOMATIC", 5, 64, "HYBRID", "hyundai-tucson", "Plug-in hybrid SUV with a rich set of safety features."),
    ("Peugeot", "3008", 2024, "SUV", "AUTOMATIC", 5, 65, "HYBRID", "peugeot-3008", "New generation with a 21-inch panoramic display and fastback design."),
    ("Mazda", "CX-5", 2024, "SUV", "AUTOMATIC", 5, 67, "PETROL", "mazda-cx-5", "Elegant SUV with precise handling and a high-quality cabin."),
    ("Jeep", "Compass", 2019, "SUV", "AUTOMATIC", 5, 68, "PETROL", "jeep-compass", "Compact SUV with off-road character and 4x4 traction."),
    ("Volkswagen", "Tiguan", 2024, "SUV", "AUTOMATIC", 5, 70, "DIESEL", "volkswagen-tiguan", "New-generation SUV, quiet and comfortable on long drives."),
    ("BMW", "3 Series", 2022, "Premium", "AUTOMATIC", 5, 74, "DIESEL", "bmw-3-series", "The sporty mid-size sedan – dynamic and economical."),
    ("BMW", "5 Series", 2024, "Premium", "AUTOMATIC", 5, 105, "PETROL", "bmw-5-series", "Latest-generation business sedan with advanced technology."),
    ("Volvo", "XC40", 2019, "Premium SUV", "AUTOMATIC", 5, 86, "PETROL", "volvo-xc40", "Scandinavian compact SUV with a very high safety rating."),
    ("Audi", "Q5", 2025, "Premium SUV", "AUTOMATIC", 5, 98, "DIESEL", "audi-q5", "Premium SUV with quattro all-wheel drive, ideal for business and winter."),
    ("Land Rover", "Range Rover Evoque", 2019, "Premium SUV", "AUTOMATIC", 5, 119, "PETROL", "range-rover-evoque", "British luxury in a compact format, with 4x4 traction."),
    ("Tesla", "Model 3", 2023, "Electric", "AUTOMATIC", 5, 89, "ELECTRIC", "tesla-model-3", "Electric with around 500 km of range and Supercharger access."),
    ("Ford", "Mustang", 2025, "Sports", "AUTOMATIC", 4, 110, "PETROL", "ford-mustang", "American muscle car with a V8 engine – an unforgettable drive."),
]

CLIENTS = [
    ("Arta Krasniqi", CLIENT_EMAIL, "+383 44 111 222"),
    ("Blerim Gashi", "blerim@example.com", "+383 45 333 444"),
    ("Dua Berisha", "dua@example.com", "+383 49 555 666"),
    ("Liridon Hoxha", "liridon@example.com", "+383 44 777 888"),
    ("Era Morina", "era@example.com", "+383 45 999 000"),
]


def run_sql_file(conn, path) -> None:
    batch: list[str] = []
    cur = conn.cursor()
    for line in path.read_text(encoding="utf-8").splitlines() + ["GO"]:
        if line.strip().upper() == "GO":
            sql = "\n".join(batch).strip()
            if sql:
                cur.execute(sql)
            batch = []
        else:
            batch.append(line)


def ensure_schema() -> None:
    master = pyodbc.connect(db.connection_string("master"), autocommit=True)
    if not master.cursor().execute("SELECT 1 FROM sys.databases WHERE name = ?", config.DB_NAME).fetchone():
        print(f"Krijohet databaza {config.DB_NAME} ...")
        master.cursor().execute(f"CREATE DATABASE [{config.DB_NAME}]")
    master.close()

    with db.connect(autocommit=True) as conn:
        if not conn.cursor().execute("SELECT OBJECT_ID('cars')").fetchone()[0]:
            print("Krijohen tabelat (schema-sqlserver.sql) ...")
            run_sql_file(conn, config.DB_DIR / "schema-sqlserver.sql")
        run_sql_file(conn, config.DB_DIR / "02-inspektimi-demtimet.sql")
        run_sql_file(conn, config.DB_DIR / "03-vecorite-shtese.sql")


def reset() -> None:
    with db.connect() as conn:
        cur = conn.cursor()
        for table in ("reviews", "maintenance_records", "contact_messages", "password_resets",
                      "damages", "inspection_photos", "inspections", "reservations", "user_preferences",
                      "cars", "users", "locations", "categories"):
            cur.execute(f"DELETE FROM {table}")
            if table != "user_preferences":
                cur.execute(f"DBCC CHECKIDENT ('{table}', RESEED, 0) WITH NO_INFOMSGS")
    shutil.rmtree(config.UPLOAD_DIR / "reservations", ignore_errors=True)


def seed() -> None:
    today = date.today()
    cat_ids = {name: db.insert("INSERT INTO categories (name, description) VALUES (?, ?)", name, desc)
               for name, desc in CATEGORIES}
    loc_ids = [db.insert("INSERT INTO locations (name, city, address, phone) VALUES (?, ?, ?, ?)", *loc)
               for loc in LOCATIONS]

    car_ids = {}
    for i, (brand, model, year, cat, trans, seats, price, fuel, image, desc) in enumerate(CARS):
        deposit = 200 if price < 40 else 300 if price < 70 else 500
        car_ids[f"{brand} {model}"] = db.insert(
            """INSERT INTO cars (category_id, location_id, brand, model, year, transmission, seats, price_per_day,
                                 image_url, description, fuel_type, deposit, plate_number)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            cat_ids[cat], loc_ids[i % 3], brand, model, year, trans, seats, price,
            f"images/cars/{image}.jpg", desc, fuel, deposit, f"0{i % 7 + 1}-{300 + i * 17}-{'ABCDEFGHJK'[i % 10]}{'KLMNPRST'[i % 8]}",
        )
    price = {name: CARS[i][6] for i, name in enumerate(car_ids)}

    admin_id = db.insert("INSERT INTO users (full_name, email, password_hash, phone, role) VALUES (?, ?, ?, ?, 'ADMIN')",
                         "Administratori", ADMIN_EMAIL, hash_password(ADMIN_PASSWORD), "+383 44 100 200")
    client_ids = [db.insert("INSERT INTO users (full_name, email, password_hash, phone) VALUES (?, ?, ?, ?)",
                            name, email, hash_password(CLIENT_PASSWORD), phone) for name, email, phone in CLIENTS]
    db.execute("""INSERT INTO user_preferences (user_id, max_budget_per_day, preferred_category_id, transmission, min_seats)
                  VALUES (?, 60, ?, 'AUTOMATIC', 5)""", client_ids[0], cat_ids["SUV"])

    def reserve(client, car, start_offset, days, status):
        start = today + timedelta(days=start_offset)
        return db.insert(
            """INSERT INTO reservations (user_id, car_id, start_date, end_date, total_price, status, pickup_location_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            client_ids[client], car_ids[car], start, start + timedelta(days=days), days * price[car], status, loc_ids[0],
        )

    # historia e 5 muajve të fundit (për grafikët e dashboard-it)
    history = [
        (1, "Volkswagen Golf", -150, 4), (2, "Toyota Yaris", -140, 3), (3, "Kia Sportage", -128, 6),
        (4, "BMW 3 Series", -118, 2), (0, "Nissan Qashqai", -105, 5), (1, "Dacia Duster", -96, 7),
        (2, "Toyota Yaris", -88, 4), (3, "Volkswagen Golf", -75, 3), (4, "Tesla Model 3", -66, 3),
        (0, "Kia Sportage", -58, 5), (1, "Škoda Octavia", -49, 6), (2, "Volkswagen Golf", -41, 2),
        (3, "Toyota Yaris", -33, 5), (4, "Audi Q5", -27, 3), (0, "Nissan Qashqai", -20, 4),
        (2, "Kia Sportage", -12, 3),
    ]
    for client, car, offset, days in history:
        reserve(client, car, offset, days, "COMPLETED")
    reserve(1, "Peugeot 208", -15, 3, "CANCELLED")

    reserve(0, "Mazda CX-5", 4, 5, "CONFIRMED")
    reserve(3, "Mercedes-Benz A-Class", 2, 3, "CONFIRMED")
    reserve(1, "BMW 5 Series", 6, 2, "PENDING")
    reserve(4, "Hyundai Tucson", 9, 7, "PENDING")
    reserve(2, "Toyota Corolla", 1, 4, "PENDING")

    # Fiat 500 – i kthyer muajin e kaluar, me dëmtime të detektuara (shembull në raport)
    demo = config.DEMO_DIR
    past = reserve(4, "Fiat 500", -30, 4, "COMPLETED")
    _inspection(past, "PICKUP", admin_id, demo / "para", 42150, 100)
    _inspection(past, "RETURN", admin_id, demo / "pas", 42610, 75)
    for angle in ("FRONT", "RIGHT"):
        _analyze_angle(past, angle, _folder(past) / f"PICKUP_{angle}.jpg", _folder(past) / f"RETURN_{angle}.jpg")
    ids = [d["id"] for d in db.query("SELECT id FROM damages WHERE reservation_id = ? ORDER BY id", past)]
    for damage_id in ids[:2]:
        db.execute("UPDATE damages SET status = 'CONFIRMED', reviewed_by = ? WHERE id = ?", admin_id, damage_id)
    recompute_charge(past)

    # Fiat 500 – tani te klienti (ACTIVE): gati për demonstrimin live të kthimit
    active = reserve(0, "Fiat 500", -2, 5, "ACTIVE")
    _inspection(active, "PICKUP", admin_id, demo / "para", 42980, 100)
    print(f"Rezervimi #{active} (Fiat 500) është ACTIVE – për demo, bëni kthimin me fotot në backend/demo/pas/")
    seed_extras()


REVIEW_TEXTS = [
    (5, "Very clean car and the pick-up took five minutes. Will book again."),
    (4, "Comfortable and economical. The fuel was not completely full at pick-up."),
    (5, "Perfect for a family trip to the mountains – lots of space."),
    (3, "The car was fine but I had to wait a bit at the airport office."),
    (5, None),
    (4, "Good value for money, staff were helpful."),
    (5, "Smooth automatic gearbox and great sound system."),
    (2, "There was a strange noise from the brakes. The office replaced the car quickly though."),
]


def seed_extras() -> None:
    """Të dhënat demo për veçoritë shtesë: kilometrat, servisi, regjistrimi, sigurimi, vlerësimet, mesazhet.
    Ekzekutohet edhe mbi një bazë ekzistuese – shton vetëm atë që mungon."""
    today = date.today()
    admin = db.query_one("SELECT TOP 1 id FROM users WHERE role = 'ADMIN' ORDER BY id")
    admin_id = admin["id"] if admin else None

    if not db.query_one("SELECT COUNT(*) AS n FROM maintenance_records")["n"]:
        for i, car in enumerate(db.query("SELECT id, year FROM cars WHERE mileage_km IS NULL ORDER BY id")):
            age = max(1, today.year - car["year"])
            km = age * 17000 + (i * 2350) % 9000
            last_service_km = km - (i * 1900) % 14500
            # disa vetura me afat të afërt/të kaluar – që kujtesat të duken në prezantim
            service_km = km - 15200 if i == 3 else km - 14400 if i == 7 else last_service_km
            last_service = today - timedelta(days=30 + (i * 37) % 300)
            registration = today + timedelta(days=12 if i == 5 else -4 if i == 11 else 60 + (i * 41) % 300)
            insurance = today + timedelta(days=20 if i == 9 else 90 + (i * 53) % 270)
            db.execute(
                """UPDATE cars SET mileage_km = ?, last_service_km = ?, last_service_date = ?,
                          registration_expiry = ?, insurance_expiry = ? WHERE id = ?""",
                km, service_km, last_service, registration, insurance, car["id"])
            db.insert("""INSERT INTO maintenance_records (car_id, type, service_date, mileage_km, cost, notes, created_by)
                         VALUES (?, 'SERVICE', ?, ?, ?, ?, ?)""",
                      car["id"], last_service, service_km, 120 + (i * 17) % 160,
                      "Oil, oil filter, air filter, general check", admin_id)
            if i % 4 == 0:
                db.insert("""INSERT INTO maintenance_records (car_id, type, service_date, mileage_km, cost, notes, created_by)
                             VALUES (?, 'TIRES', ?, ?, ?, 'Winter tyres fitted', ?)""",
                          car["id"], today - timedelta(days=20 + i), km - 300, 80, admin_id)
        # Fiat 500 i kthyer me dëmtime: riparimi i regjistruar
        fiat = db.query_one("SELECT id FROM cars WHERE brand = 'Fiat' AND model = '500'")
        if fiat:
            db.insert("""INSERT INTO maintenance_records (car_id, type, service_date, cost, notes, created_by)
                         VALUES (?, 'REPAIR', ?, 180, 'Door scratch and front bumper paint repaired', ?)""",
                      fiat["id"], today - timedelta(days=24), admin_id)

    if not db.query_one("SELECT COUNT(*) AS n FROM reviews")["n"]:
        done = db.query("""SELECT r.id, r.car_id, r.user_id, r.end_date FROM reservations r
                           WHERE r.status = 'COMPLETED' ORDER BY r.start_date""")
        for i, res in enumerate(done):
            if i % 5 == 4:       # jo çdo klient lë vlerësim
                continue
            rating, comment = REVIEW_TEXTS[i % len(REVIEW_TEXTS)]
            db.execute("""INSERT INTO reviews (reservation_id, car_id, user_id, rating, comment, created_at)
                          VALUES (?, ?, ?, ?, ?, ?)""",
                       res["id"], res["car_id"], res["user_id"], rating, comment, res["end_date"])

    if not db.query_one("SELECT COUNT(*) AS n FROM contact_messages")["n"]:
        db.execute("""INSERT INTO contact_messages (name, email, subject, message, is_read, created_at) VALUES
            (N'Besnik Rexhepi', 'besnik@example.com', N'Child seat', N'Hello, can I add a child seat to my booking for next week? Is there an extra cost?', 0, DATEADD(HOUR, -5, SYSUTCDATETIME())),
            (N'Lena Müller', 'lena@example.com', N'One-way rental to Skopje', N'Is it possible to pick up the car in Prishtina and return it at Skopje airport?', 0, DATEADD(DAY, -1, SYSUTCDATETIME())),
            (N'Driton Shala', 'driton@example.com', N'Invoice for my company', N'Please send me an invoice with my company name for booking #12.', 1, DATEADD(DAY, -6, SYSUTCDATETIME()))""")


def _inspection(res_id, kind, admin_id, source_dir, km, fuel) -> None:
    insp = db.insert("""INSERT INTO inspections (reservation_id, type, performed_by, mileage_km, fuel_level)
                        VALUES (?, ?, ?, ?, ?)""", res_id, kind, admin_id, km, fuel)
    for photo in source_dir.glob("*.jpg"):
        target = _folder(res_id) / f"{kind}_{photo.stem}.jpg"
        shutil.copy(photo, target)
        db.insert("INSERT INTO inspection_photos (inspection_id, angle, file_path) VALUES (?, ?, ?)",
                  insp, photo.stem, target.relative_to(config.UPLOAD_DIR).as_posix())


def main() -> None:
    ensure_schema()
    if "--reset" in sys.argv:
        reset()
    if db.query_one("SELECT COUNT(*) AS n FROM cars")["n"]:
        seed_extras()
        print("Baza ka tashmë të dhëna. Përdorni --reset për t'i rikrijuar.")
        return
    if not (config.DEMO_DIR / "para" / "FRONT.jpg").exists():
        import make_demo_photos
        make_demo_photos.main()
    seed()
    print("Gati! Llogaritë demo:")
    print(f"  Admin:  {ADMIN_EMAIL} / {ADMIN_PASSWORD}")
    print(f"  Klient: {CLIENT_EMAIL} / {CLIENT_PASSWORD}")


if __name__ == "__main__":
    main()
