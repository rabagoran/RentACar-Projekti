// Faqja e rezervimit: 1) udhëtimi  2) vetura  3) konfirmimi.
// Gjendja ruhet në URL (book.html?start=...&end=...&location=...&car=...), që pas kyçjes
// klienti të kthehet pikërisht aty ku ishte.

const params = new URLSearchParams(location.search);
const tripForm = document.querySelector("#trip-form");
const startInput = document.querySelector("#trip-start");
const endInput = document.querySelector("#trip-end");
const locationSelect = document.querySelector("#trip-location");
const pickList = document.querySelector("#pick-list");
const carNotice = document.querySelector("#car-notice");

const TRANSMISSION = { MANUAL: "Manual", AUTOMATIC: "Automatic" };
const FUEL = { PETROL: "Petrol", DIESEL: "Diesel", HYBRID: "Hybrid", ELECTRIC: "Electric" };

let locations = [];
let available = [];
let category = "";
let selectedId = Number(params.get("car")) || null;

const toInputDate = (date) => new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const addDays = (iso, n) => {
    const d = new Date(iso);
    d.setDate(d.getDate() + n);
    return toInputDate(d);
};
const days = () => Math.round((new Date(endInput.value) - new Date(startInput.value)) / 86400000);
const longDate = (iso) => new Date(iso).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });

// ---------- Hapi 1 ----------

function initDates() {
    const today = toInputDate(new Date());
    startInput.min = today;
    startInput.value = params.get("start") >= today ? params.get("start") : today;
    endInput.value = params.get("end") > startInput.value ? params.get("end") : addDays(startInput.value, 3);
    endInput.min = addDays(startInput.value, 1);
}

function saveState() {
    const state = new URLSearchParams({ start: startInput.value, end: endInput.value });
    if (locationSelect.value) state.set("location", locationSelect.value);
    if (selectedId) state.set("car", selectedId);
    history.replaceState(null, "", `book.html?${state}`);
}

tripForm.addEventListener("change", (event) => {
    if (event.target === startInput) {
        endInput.min = addDays(startInput.value, 1);
        if (endInput.value <= startInput.value) endInput.value = addDays(startInput.value, 3);
    }
    if (event.target === locationSelect) {
        renderSummary();
        saveState();
        return;
    }
    loadAvailable();
});

// ---------- Hapi 2 ----------

async function loadAvailable() {
    const error = document.querySelector("#trip-error");
    error.hidden = true;
    if (!startInput.value || !endInput.value || days() < 1) {
        error.textContent = "The return date must be after the pick-up date.";
        error.hidden = false;
        return;
    }
    document.querySelector("#step-trip").classList.add("is-done");
    pickList.innerHTML = '<p class="muted">Checking availability…</p>';
    try {
        available = await api(`/api/cars?start_date=${startInput.value}&end_date=${endInput.value}`);
    } catch (e) {
        pickList.innerHTML = `<p class="form-error">${escapeHtml(e.message)}</p>`;
        return;
    }
    document.querySelector("#car-step-text").textContent =
        `${available.length} cars free from ${longDate(startInput.value)} to ${longDate(endInput.value)}.`;

    carNotice.hidden = true;
    if (selectedId && !available.some((c) => c.id === selectedId)) {
        carNotice.textContent = "The car you chose is already booked for these dates. Pick other dates or another car below.";
        carNotice.hidden = false;
        selectedId = null;
    }
    renderCars();
    renderSummary();
    saveState();
}

function renderCars() {
    const sort = document.querySelector("#book-sort").value;
    const list = available
        .filter((c) => !category || String(c.category_id) === category)
        .sort((a, b) => sort === "price-desc" ? b.price_per_day - a.price_per_day
            : sort === "rating" ? (b.rating || 0) - (a.rating || 0) : a.price_per_day - b.price_per_day);
    if (!list.length) {
        pickList.innerHTML = '<p class="empty-state">No free cars in this category for these dates.</p>';
        return;
    }
    pickList.innerHTML = list.map((c) => `
        <button class="pick-car" type="button" data-car="${c.id}" aria-pressed="${c.id === selectedId}">
            <img src="${escapeHtml(mediaUrl(c.image_url))}" alt="" loading="lazy">
            <div>
                <span class="car-type">${escapeHtml(c.category)}</span>
                <h3>${escapeHtml(c.brand)} ${escapeHtml(c.model)}</h3>
                <p class="meta">${c.seats} seats · ${TRANSMISSION[c.transmission]} · ${FUEL[c.fuel_type]}${c.review_count ? ` · <span class="stars">★</span> ${c.rating}` : ""}</p>
            </div>
            <div class="price">
                <strong>${money(c.price_per_day)}</strong><span>per day · ${money(c.price_per_day * days())} total</span>
                <span class="check">${c.id === selectedId ? "✓ Selected" : "Select"}</span>
            </div>
        </button>`).join("");
}

pickList.addEventListener("click", (event) => {
    const button = event.target.closest("[data-car]");
    if (!button) return;
    selectedId = Number(button.dataset.car);
    carNotice.hidden = true;
    renderCars();
    renderSummary();
    saveState();
    if (window.innerWidth < 1100) document.querySelector("#step-confirm").scrollIntoView({ behavior: "smooth" });
});

document.querySelector("#book-categories").addEventListener("click", (event) => {
    const pill = event.target.closest("[data-category]");
    if (!pill) return;
    category = pill.dataset.category;
    document.querySelectorAll("#book-categories .pill").forEach((p) => p.setAttribute("aria-pressed", String(p === pill)));
    renderCars();
});
document.querySelector("#book-sort").addEventListener("change", renderCars);

// ---------- Hapi 3 dhe përmbledhja ----------

function renderAccount() {
    const box = document.querySelector("#account-box");
    const next = encodeURIComponent(location.pathname.split("/").pop() + location.search);
    if (Auth.user) {
        box.innerHTML = `<p class="notice success">Reserving as <b>${escapeHtml(Auth.user.full_name)}</b> (${escapeHtml(Auth.user.email)}).
            Not you? <a class="inline-link" href="#" id="switch-account">Log out</a></p>`;
        box.querySelector("#switch-account").addEventListener("click", (e) => {
            e.preventDefault();
            Auth.logout();
        });
    } else {
        box.innerHTML = `<p class="notice">Log in or create a free account to confirm – your choices are kept.</p>
            <div style="display:flex;gap:12px;flex-wrap:wrap">
                <a class="button button-dark" href="login.html?next=${next}">Log in</a>
                <a class="button button-outline" href="signup.html?next=${next}">Create account</a>
            </div>`;
    }
}

function renderSummary() {
    saveState();   // URL-ja duhet të jetë e saktë para se të ndërtohen linqet "Log in" / "Create account"
    const car = available.find((c) => c.id === selectedId);
    document.querySelector("#summary").hidden = !car;
    document.querySelector("#summary-empty").hidden = Boolean(car);
    document.querySelector("#step-car").classList.toggle("is-done", Boolean(car));
    document.querySelector("#step-confirm").classList.toggle("is-locked", !car);
    if (!car) return;

    const loc = locations.find((l) => String(l.id) === locationSelect.value);
    const n = days();
    document.querySelector("#summary-image").src = mediaUrl(car.image_url);
    document.querySelector("#summary-category").textContent = `${car.category} · ${car.year}`;
    document.querySelector("#summary-title").textContent = `${car.brand} ${car.model}`;
    document.querySelector("#summary-pickup").textContent = longDate(startInput.value);
    document.querySelector("#summary-return").textContent = longDate(endInput.value);
    document.querySelector("#summary-location").textContent = loc ? `${loc.name}` : car.location;
    document.querySelector("#summary-day").textContent = money(car.price_per_day);
    document.querySelector("#summary-days").textContent = n;
    document.querySelector("#summary-deposit").textContent = money(car.deposit);
    document.querySelector("#summary-total").textContent = money(n * car.price_per_day);
    renderAccount();
}

document.querySelector("#confirm-button").addEventListener("click", async () => {
    const button = document.querySelector("#confirm-button");
    const error = document.querySelector("#confirm-error");
    error.hidden = true;
    if (!Auth.token) {
        location.href = `login.html?next=${encodeURIComponent(location.pathname.split("/").pop() + location.search)}`;
        return;
    }
    button.disabled = true;
    button.textContent = "Sending…";
    try {
        await api("/api/reservations", {
            method: "POST",
            body: {
                car_id: selectedId,
                start_date: startInput.value,
                end_date: endInput.value,
                pickup_location_id: Number(locationSelect.value) || null,
            },
        });
        location.href = "dashboard.html?booked=1";
    } catch (e) {
        error.textContent = e.message;
        error.hidden = false;
        button.disabled = false;
        button.textContent = "Confirm reservation";
    }
});

// ---------- Nisja ----------

(async function init() {
    initDates();
    try {
        const [locs, categories] = await Promise.all([api("/api/locations"), api("/api/categories")]);
        locations = locs;
        locationSelect.innerHTML = locs.map((l) => `<option value="${l.id}">${escapeHtml(l.name)} · ${escapeHtml(l.city)}</option>`).join("");
        if (params.get("location")) locationSelect.value = params.get("location");
        document.querySelector("#book-categories").insertAdjacentHTML("beforeend", categories.map((c) =>
            `<button class="pill" type="button" data-category="${c.id}" aria-pressed="false">${escapeHtml(c.name)}</button>`).join(""));
    } catch (e) {
        pickList.innerHTML = `<p class="form-error">${escapeHtml(e.message)}</p>`;
        return;
    }
    await loadAvailable();
    // vetura e zgjedhur nga faqja kryesore shfaqet në krye të listës (pa lëvizur faqen)
    const chosen = document.querySelector(`[data-car="${selectedId}"]`);
    if (chosen) pickList.scrollTop = chosen.offsetTop - pickList.offsetTop - 8;
})();
