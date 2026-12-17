"""
Rekomandimi i veturave (pjesa "AI" nga Java 1): pikëzim i kritereve.

Çdo veturë merr 0–100 pikë sipas përputhjes me preferencat e klientit:
  buxheti 35 · kategoria 25 · transmisioni 20 · numri i ulëseve 15 · popullariteti 5
dhe kthehet lista e renditur me arsyet përse u rekomandua.
"""


def score_car(car: dict, prefs: dict, max_bookings: int) -> tuple[int, list[str]]:
    points, reasons = 0.0, []

    budget = prefs.get("max_budget_per_day")
    price = car["price_per_day"]
    if budget:
        if price <= budget:
            points += 35 - 8 * (price / budget)          # nën buxhet; pak më shumë pikë për më lirë
            reasons.append(f"Within your budget (€{price:g} ≤ €{budget:g}/day)")
        elif price <= budget * 1.3:
            points += 35 * (1 - (price - budget) / (budget * 0.3)) * 0.5
            reasons.append(f"Slightly over budget (€{price:g}/day)")
    else:
        points += 30

    category_id = prefs.get("preferred_category_id")
    if category_id:
        if car["category_id"] == category_id:
            points += 25
            reasons.append(f"Matches your preferred category ({car['category']})")
        elif prefs.get("preferred_category_name") and prefs["preferred_category_name"].split()[-1] in car["category"]:
            points += 12
    else:
        points += 20

    transmission = prefs.get("transmission")
    if not transmission or car["transmission"] == transmission:
        points += 20
        if transmission:
            reasons.append(f"{transmission.title()} transmission, as you prefer")

    min_seats = prefs.get("min_seats")
    if not min_seats or car["seats"] >= min_seats:
        points += 15
        if min_seats:
            reasons.append(f"{car['seats']} seats (you need at least {min_seats})")

    if max_bookings:
        points += 5 * car.get("bookings", 0) / max_bookings

    return round(min(points, 100)), reasons


def recommend(cars: list[dict], prefs: dict, limit: int = 6) -> list[dict]:
    max_bookings = max((c.get("bookings", 0) for c in cars), default=0)
    ranked = []
    for car in cars:
        if car["status"] != "AVAILABLE":
            continue
        match, reasons = score_car(car, prefs, max_bookings)
        ranked.append({**car, "match": match, "reasons": reasons})
    ranked.sort(key=lambda c: (-c["match"], c["price_per_day"]))
    return ranked[:limit]
