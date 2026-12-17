// Faqja kryesore: flota me filtra, detajet e veturës, gjetësi i veturës dhe vlerësimet e klientëve.
// Rezervimi bëhet në faqen e veçantë book.html.

const carGrid = document.querySelector("#car-grid");
const showMoreButton = document.querySelector("#show-more");
const fleetCount = document.querySelector("#fleet-count");
const VISIBLE_CARS = 6;

const filters = {
    transmission: document.querySelector("#filter-transmission"),
    price: document.querySelector("#filter-price"),
    seats: document.querySelector("#filter-seats"),
};
const pickupDate = document.querySelector("#date-from-input");
const dropoffDate = document.querySelector("#date-to-input");
const locationInput = document.querySelector("#location-input");

let online = true;          // a është backend-i i qasshëm
let cars = [];
let category = "";
let expanded = false;

const TRANSMISSION = { MANUAL: "Manual", AUTOMATIC: "Automatic" };
const FUEL = { PETROL: "Petrol", DIESEL: "Diesel", HYBRID: "Hybrid", ELECTRIC: "Electric" };
const ICONS = {
    seats: '<svg viewBox="0 0 24 24"><circle cx="12" cy="7" r="3.2"/><path d="M5.5 20c.6-3.6 3.2-6 6.5-6s5.9 2.4 6.5 6"/></svg>',
    gear: '<svg viewBox="0 0 24 24"><circle cx="6" cy="6" r="2"/><circle cx="12" cy="6" r="2"/><circle cx="18" cy="6" r="2"/><circle cx="6" cy="18" r="2"/><circle cx="12" cy="18" r="2"/><path d="M6 8v8m6-8v8m6-8v4H6"/></svg>',
    fuel: '<svg viewBox="0 0 24 24"><path d="M5 20V5a1 1 0 0 1 1-1h7a1 1 0 0 1 1 1v15M3.5 20h12M5 10h9m0 1h2.5a1.5 1.5 0 0 1 1.5 1.5V16a1.5 1.5 0 0 0 3 0V8l-3-3"/></svg>',
};

// ---------- Ngarkimi i të dhënave ----------

async function loadReferenceData() {
    let categories;
    let locations;
    try {
        [categories, locations] = await Promise.all([api("/api/categories"), api("/api/locations")]);
    } catch {
        online = false;
        categories = STATIC_CATEGORIES;
        locations = STATIC_LOCATIONS;
        document.querySelector("#offline-notice").hidden = false;
    }
    const pills = document.querySelector("#category-pills");
    pills.insertAdjacentHTML("beforeend", categories.map((c) =>
        `<button class="pill" type="button" data-category="${c.id}" aria-pressed="false">${escapeHtml(c.name)}</button>`).join(""));
    pills.addEventListener("click", (event) => {
        const pill = event.target.closest("[data-category]");
        if (!pill) return;
        category = pill.dataset.category;
        pills.querySelectorAll(".pill").forEach((p) => p.setAttribute("aria-pressed", String(p === pill)));
        loadCars();
    });
    document.querySelector("#recommend-form [name=category]").insertAdjacentHTML("beforeend",
        categories.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join(""));
    locationInput.insertAdjacentHTML("beforeend",
        locations.map((l) => `<option value="${l.id}">${escapeHtml(l.name)} · ${escapeHtml(l.city)}</option>`).join(""));
    document.querySelector("#stat-locations").textContent = locations.length;
}

function currentQuery() {
    const params = new URLSearchParams();
    if (category) params.set("category_id", category);
    if (filters.transmission.value) params.set("transmission", filters.transmission.value);
    if (filters.price.value) params.set("max_price", filters.price.value);
    if (filters.seats.value) params.set("min_seats", filters.seats.value);
    return params;
}

async function loadCars() {
    carGrid.setAttribute("aria-busy", "true");
    if (online) {
        try {
            cars = await api(`/api/cars?${currentQuery()}`);
        } catch {
            online = false;
            document.querySelector("#offline-notice").hidden = false;
        }
    }
    if (!online) cars = filterStatic();
    carGrid.removeAttribute("aria-busy");
    renderCars();
}

// Pa server: filtrimi bëhet këtu, me të njëjtat rregulla si API.
function filterStatic() {
    const q = currentQuery();
    return STATIC_CARS.filter((c) =>
        (!q.get("category_id") || c.category_id === Number(q.get("category_id"))) &&
        (!q.get("transmission") || c.transmission === q.get("transmission")) &&
        (!q.get("max_price") || c.price_per_day <= Number(q.get("max_price"))) &&
        (!q.get("min_seats") || c.seats >= Number(q.get("min_seats"))))
        .map((c) => ({ ...c, badge: ["ELECTRIC", "HYBRID"].includes(c.fuel_type) ? FUEL[c.fuel_type] : null }))
        .sort((a, b) => a.price_per_day - b.price_per_day);
}

// ---------- Kartelat e veturave ----------

// ★★★★☆ – yjet sipas notës mesatare
function stars(rating) {
    const full = Math.round(Number(rating) || 0);
    return `<span class="stars" aria-hidden="true">${"★".repeat(full)}<span>${"★".repeat(5 - full)}</span></span>`;
}

function bookingUrl(car) {
    const params = new URLSearchParams({ car: car.id });
    if (pickupDate.value) params.set("start", pickupDate.value);
    if (dropoffDate.value) params.set("end", dropoffDate.value);
    if (locationInput.value) params.set("location", locationInput.value);
    return `book.html?${params}`;
}

function createCarCard(car, index) {
    const card = document.createElement("article");
    card.className = "car-card";
    if (index >= VISIBLE_CARS) {
        card.classList.add("extra-car");
        card.hidden = !expanded;
    }
    const name = `${car.brand} ${car.model}`;
    card.innerHTML = `
        <div class="car-image-wrap">
            <img class="car-image" src="${escapeHtml(mediaUrl(car.image_url))}" alt="${escapeHtml(name)} ${car.year}"
                 width="900" height="560" loading="${index < VISIBLE_CARS ? "eager" : "lazy"}">
            ${car.badge ? `<span class="car-badge badge-${car.badge.toLowerCase().replace(/\s+/g, "-")}">${escapeHtml(car.badge)}</span>` : ""}
        </div>
        <div class="car-details">
            <div class="car-topline">
                <span class="car-type">${escapeHtml(car.category)}</span>
                <span class="car-year">${car.year}</span>
            </div>
            <h3 class="car-name">${escapeHtml(name)}</h3>
            ${car.review_count ? `<button class="car-rating" type="button" aria-label="Rated ${car.rating} out of 5 – read reviews">
                ${stars(car.rating)} <b>${car.rating}</b> <span>· ${car.review_count} review${car.review_count > 1 ? "s" : ""}</span></button>` : ""}
            <ul class="car-specs">
                <li>${ICONS.seats}${car.seats} seats</li>
                <li>${ICONS.gear}${TRANSMISSION[car.transmission]}</li>
                <li>${ICONS.fuel}${FUEL[car.fuel_type]}</li>
            </ul>
            <div class="car-bottomline">
                <p class="car-price"><strong>${money(car.price_per_day)}</strong> / day</p>
                <div class="car-actions">
                    <button class="details-link" type="button">Details</button>
                    <a class="button button-dark" href="${bookingUrl(car)}">Reserve</a>
                </div>
            </div>
        </div>`;
    card.querySelector(".details-link").addEventListener("click", () => openCar(car));
    card.querySelector(".car-rating")?.addEventListener("click", () => openCar(car, true));
    return card;
}

function renderCars() {
    carGrid.replaceChildren(...cars.map(createCarCard));
    if (!cars.length) {
        carGrid.innerHTML = '<p class="empty-state">No cars match these filters. Try another category or price.</p>';
    }
    showMoreButton.hidden = cars.length <= VISIBLE_CARS;
    updateCount();
}

function updateCount() {
    const shown = expanded ? cars.length : Math.min(cars.length, VISIBLE_CARS);
    fleetCount.textContent = `Showing ${shown} of ${cars.length} cars`;
}

showMoreButton.addEventListener("click", () => {
    expanded = !expanded;
    carGrid.querySelectorAll(".extra-car").forEach((card) => { card.hidden = !expanded; });
    showMoreButton.setAttribute("aria-expanded", String(expanded));
    showMoreButton.textContent = expanded ? "Show fewer cars" : "Show more cars";
    updateCount();
});

Object.values(filters).forEach((select) => select.addEventListener("change", loadCars));
document.querySelector("#filter-reset").addEventListener("click", () => {
    Object.values(filters).forEach((select) => { select.value = ""; });
    document.querySelector('#category-pills [data-category=""]').click();
});

// Kërkimi në hero të dërgon te faqja e rezervimit me datat e zgjedhura.
document.querySelector("#search-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const params = new URLSearchParams({ start: pickupDate.value, end: dropoffDate.value });
    if (locationInput.value) params.set("location", locationInput.value);
    location.href = `book.html?${params}`;
});

// ---------- Detajet e veturës ----------

const carModal = document.querySelector("#car-modal");
let openedCar = null;

function openCar(car, scrollToReviews = false) {
    openedCar = car;
    document.querySelector("#car-modal-image").src = mediaUrl(car.image_url);
    document.querySelector("#car-modal-image").alt = `${car.brand} ${car.model}`;
    document.querySelector("#car-modal-category").textContent = `${car.category} · ${car.year}`;
    document.querySelector("#car-modal-title").textContent = `${car.brand} ${car.model}`;
    document.querySelector("#car-modal-description").textContent = car.description || "";
    const specs = [
        ["Seats", car.seats], ["Gearbox", TRANSMISSION[car.transmission]], ["Fuel", FUEL[car.fuel_type]],
        ["Price", `${money(car.price_per_day)} / day`], ["Deposit", money(car.deposit ?? 300)], ["Location", car.location || "–"],
    ];
    document.querySelector("#car-modal-specs").innerHTML = specs.map(([k, v]) => `<div><dt>${k}</dt><dd>${escapeHtml(v)}</dd></div>`).join("");
    document.querySelector("#car-modal-book").href = bookingUrl(car);
    carModal.showModal();
    loadReviews(car, scrollToReviews);
}

async function loadReviews(car, scrollTo) {
    const box = document.querySelector("#car-modal-reviews");
    box.hidden = true;
    if (!online || !car.review_count) return;
    const reviews = await api(`/api/cars/${car.id}/reviews`).catch(() => []);
    if (openedCar !== car || !reviews.length) return;
    box.innerHTML = `
        <h3>${stars(car.rating)} ${car.rating} <span class="muted" style="font:14px var(--font-body)">· ${reviews.length} review${reviews.length > 1 ? "s" : ""}</span></h3>
        <ul>${reviews.slice(0, 6).map((r) => `
            <li>
                <div>${stars(r.rating)} <b>${escapeHtml(r.author)}</b> <span class="muted">· ${formatDate(r.created_at)}</span></div>
                ${r.comment ? `<p>“${escapeHtml(r.comment)}”</p>` : ""}
            </li>`).join("")}</ul>`;
    box.hidden = false;
    if (scrollTo) box.scrollIntoView({ block: "start", behavior: "smooth" });
}

carModal.querySelector("[data-close]").addEventListener("click", () => carModal.close());
carModal.addEventListener("click", (event) => { if (event.target === carModal) carModal.close(); });

// ---------- Gjetësi i veturës ----------

const recommendForm = document.querySelector("#recommend-form");
const recommendResults = document.querySelector("#recommend-results");

recommendForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(recommendForm);
    const body = {
        max_budget_per_day: Number(data.get("budget")) || null,
        preferred_category_id: Number(data.get("category")) || null,
        transmission: data.get("transmission") || null,
        min_seats: Number(data.get("seats")) || null,
    };
    recommendResults.innerHTML = '<p class="muted">Scoring the fleet…</p>';
    try {
        const picks = await api("/api/recommendations", { method: "POST", body });
        recommendResults.innerHTML = "";
        picks.slice(0, 3).forEach((car) => recommendResults.append(createRecommendation(car)));
        if (!picks.length) recommendResults.innerHTML = '<p class="muted">No car fits all of these wishes – try a higher budget.</p>';
    } catch (error) {
        recommendResults.innerHTML = `<p class="notice">${escapeHtml(error.message)}</p>`;
    }
});

function createRecommendation(car) {
    const item = document.createElement("article");
    item.className = "recommendation";
    item.innerHTML = `
        <img src="${escapeHtml(mediaUrl(car.image_url))}" alt="${escapeHtml(car.brand)} ${escapeHtml(car.model)}">
        <div>
            <div class="match-row">
                <span class="match-score">${car.match}% match</span>
                <strong>${money(car.price_per_day)}<span class="muted" style="font:13px var(--font-body)"> / day</span></strong>
            </div>
            <h3>${escapeHtml(car.brand)} ${escapeHtml(car.model)}</h3>
            <ul>${car.reasons.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul>
            <a class="button button-dark button-block" href="${bookingUrl(car)}">Reserve</a>
        </div>`;
    return item;
}

// ---------- Vlerësimet e klientëve dhe shifrat ----------

async function loadTestimonials() {
    if (!online) return;
    const data = await api("/api/reviews/featured").catch(() => null);
    if (!data || !data.count) return;
    document.querySelector("#stat-rating").innerHTML = `${data.average}<small>★</small>`;
    document.querySelector("#stat-rating-label").textContent = `Average from ${data.count} reviews`;
    document.querySelector("#reviews-summary").innerHTML = `${stars(data.average)} &nbsp;${data.average} out of 5 · ${data.count} verified rentals`;
    document.querySelector("#testimonials").innerHTML = data.items.map((r) => `
        <article class="testimonial">
            ${stars(r.rating)}
            <blockquote>“${escapeHtml(r.comment)}”</blockquote>
            <footer><div><b>${escapeHtml(r.author)}</b><span>${escapeHtml(r.car)}</span></div><span>${formatDate(r.created_at)}</span></footer>
        </article>`).join("");
    document.querySelector("#reviews").hidden = false;
}

// ---------- Datat ----------

const toInputDate = (date) => new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const today = new Date();
const weekLater = new Date(today);
weekLater.setDate(weekLater.getDate() + 3);
pickupDate.min = dropoffDate.min = pickupDate.value = toInputDate(today);
dropoffDate.value = toInputDate(weekLater);
pickupDate.addEventListener("change", () => {
    dropoffDate.min = pickupDate.value;
    if (dropoffDate.value <= pickupDate.value) {
        const next = new Date(pickupDate.value);
        next.setDate(next.getDate() + 1);
        dropoffDate.value = toInputDate(next);
    }
});

loadReferenceData().then(async () => {
    await loadCars();
    if (online) {
        const all = await api("/api/cars").catch(() => null);
        if (all) document.querySelector("#stat-cars").textContent = all.length;
    }
    loadTestimonials();
});
