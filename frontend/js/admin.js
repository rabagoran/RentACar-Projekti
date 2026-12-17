// Paneli i administratorit: statistikat, rezervimet, inspektimet me foto, dëmtimet dhe flota.

if (requireLogin("ADMIN")) {
    setupTabs((tab) => {
        if (tab === "reservations") loadReservations();
        if (tab === "damages") loadDamages();
        if (tab === "fleet") loadFleet();
        if (tab === "maintenance") loadMaintenance();
        if (tab === "users") loadUsers();
        if (tab === "messages") loadMessages();
        if (tab === "reviews") loadReviews();
    });
    loadStats();
}

// ---------- Përmbledhja ----------

async function loadStats() {
    const s = await api("/api/admin/stats");
    const pending = s.reservations.PENDING || 0;
    document.querySelector("#stats").innerHTML = `
        <div class="stat"><span>Revenue</span><strong>${money(s.revenue)}</strong><small>+ ${money(s.damage_charges)} damage charges</small></div>
        <div class="stat"><span>Cars on rent</span><strong>${s.reservations.ACTIVE || 0}</strong><small>${s.fleet.available} of ${s.fleet.total} cars available</small></div>
        <div class="stat ${pending ? "alert" : ""}"><span>Requests to confirm</span><strong>${pending}</strong><small>${s.reservations.CONFIRMED || 0} confirmed, upcoming</small></div>
        <div class="stat ${s.damages.to_review ? "alert" : ""}"><span>Damages to review</span><strong>${s.damages.to_review}</strong><small>${s.damages.confirmed} confirmed so far</small></div>`;

    const max = Math.max(...s.monthly.map((m) => m.revenue), 1);
    document.querySelector("#revenue-chart").innerHTML = s.monthly.map((m) => `
        <div class="bar" title="${m.bookings} bookings">
            <b>${money(m.revenue)}</b>
            <div class="bar-fill" style="height:${(m.revenue / max) * 100}%"></div>
            <span>${new Date(m.month + "-01").toLocaleDateString("en", { month: "short" })}</span>
        </div>`).join("");

    document.querySelector("#top-cars").innerHTML = s.top_cars.map((c) => `
        <li><span>${escapeHtml(c.car)}</span><span class="muted">${c.bookings} bookings · ${money(c.revenue)}</span></li>`).join("");

    document.querySelector("#reminders").innerHTML = s.reminders.length ? s.reminders.map((r) => `
        <li>
            <span><b>${escapeHtml(r.car)}</b> <small class="muted">${escapeHtml(r.plate_number || "")}</small><br>${escapeHtml(r.text)}</span>
            <span>${reminderLabel(r.level)} <button class="btn-sm" data-manage="${r.car_id}">Manage</button></span>
        </li>`).join("") : '<li class="muted">Everything is up to date.</li>';
    document.querySelectorAll("#reminders [data-manage]").forEach((button) =>
        button.addEventListener("click", () => openMaintenance(Number(button.dataset.manage))));

    setCount("#reminder-count", s.reminders.length);
    setCount("#message-count", s.unread_messages);
}

function setCount(selector, n) {
    const badge = document.querySelector(selector);
    badge.textContent = n;
    badge.hidden = !n;
}

const reminderLabel = (level) =>
    `<span class="status status-${level}">${level === "overdue" ? "Overdue" : level === "soon" ? "Soon" : "OK"}</span>`;

// Gabimet e veprimeve të adminit (p.sh. "kjo veturë ka rezervime") shfaqen si njoftim.
async function run(action) {
    try {
        return await action();
    } catch (error) {
        alert(error.message);
        return null;
    }
}

// ---------- Rezervimet ----------

async function loadReservations() {
    const rows = await api("/api/admin/reservations");
    const actions = (r) => {
        if (r.status === "PENDING") return `<button class="btn-sm primary" data-status="CONFIRMED" data-id="${r.id}">Confirm</button><button class="btn-sm danger" data-status="CANCELLED" data-id="${r.id}">Reject</button>`;
        if (r.status === "CONFIRMED") return `<button class="btn-sm primary" data-inspect="PICKUP" data-id="${r.id}">Pick-up inspection</button>`;
        if (r.status === "ACTIVE") return `<button class="btn-sm primary" data-inspect="RETURN" data-id="${r.id}">Return inspection</button>`;
        if (r.status === "COMPLETED") return `<a class="btn-sm" href="report.html?id=${r.id}">Report${r.damage_count ? ` (${r.damage_count} damages)` : ""}</a>`;
        return "";
    };
    document.querySelector("#reservations").innerHTML = rows.map((r) => `
        <tr>
            <td>${r.id}</td>
            <td><img class="thumb" src="${escapeHtml(mediaUrl(r.image_url))}" alt=""> ${escapeHtml(r.brand)} ${escapeHtml(r.model)}</td>
            <td>${escapeHtml(r.full_name)}<br><small class="muted">${escapeHtml(r.phone || r.email)}</small></td>
            <td>${formatDate(r.start_date)} →<br>${formatDate(r.end_date)}</td>
            <td>${money(r.total_price)}</td>
            <td>${statusLabel(r.status)}</td>
            <td>${actions(r)}</td>
        </tr>`).join("");

    document.querySelectorAll("#reservations [data-status]").forEach((button) => {
        button.addEventListener("click", async () => {
            await api(`/api/admin/reservations/${button.dataset.id}`, { method: "PATCH", body: { status: button.dataset.status } });
            loadReservations();
            loadStats();
        });
    });
    document.querySelectorAll("#reservations [data-inspect]").forEach((button) => {
        const reservation = rows.find((r) => r.id === Number(button.dataset.id));
        button.addEventListener("click", () => openInspection(reservation, button.dataset.inspect));
    });
}

// ---------- Inspektimi me foto ----------

const inspectionModal = document.querySelector("#inspection-modal");
const inspectionForm = document.querySelector("#inspection-form");
let inspection = null;

function openInspection(reservation, type) {
    inspection = { reservation, type };
    inspectionForm.reset();
    inspectionForm.querySelectorAll(".angle-input").forEach((label) => {
        label.classList.remove("has-photo");
        label.style.backgroundImage = "";
    });
    document.querySelector("#inspection-error").hidden = true;
    document.querySelector("#inspection-type").textContent = type === "PICKUP" ? "PICK-UP INSPECTION" : "RETURN INSPECTION";
    document.querySelector("#inspection-title").textContent =
        `${reservation.brand} ${reservation.model} · ${reservation.plate_number || ""} · ${reservation.full_name}`;
    document.querySelector("#inspection-help").textContent = type === "PICKUP"
        ? "Photograph the car from each side before handing it to the client. These photos are the reference for the return."
        : "Photograph the car from the same sides and angles as at pick-up. The system will compare the photos and mark new damage.";
    document.querySelector("#inspection-submit").textContent = type === "PICKUP" ? "Save & hand over car" : "Save & analyse damage";
    inspectionModal.showModal();
}

// pamja paraprake e fotos në kutinë e këndit
inspectionForm.querySelectorAll(".angle-input input").forEach((input) => {
    input.addEventListener("change", () => {
        const label = input.closest(".angle-input");
        const file = input.files[0];
        label.classList.toggle("has-photo", Boolean(file));
        label.style.backgroundImage = file ? `url(${URL.createObjectURL(file)})` : "";
    });
});

inspectionModal.querySelector("[data-close]").addEventListener("click", () => inspectionModal.close());

inspectionForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = document.querySelector("#inspection-submit");
    const error = document.querySelector("#inspection-error");
    const form = new FormData(inspectionForm);
    form.append("type", inspection.type);
    for (const [key, value] of [...form.entries()]) {
        if (value === "" || (value instanceof File && !value.name)) form.delete(key);   // fushat bosh nuk dërgohen
    }

    submit.disabled = true;
    submit.textContent = inspection.type === "RETURN" ? "Analysing photos…" : "Saving…";
    error.hidden = true;
    try {
        await api(`/api/admin/reservations/${inspection.reservation.id}/inspections`, { method: "POST", form });
        if (inspection.type === "RETURN") {
            location.href = `report.html?id=${inspection.reservation.id}`;
            return;
        }
        inspectionModal.close();
        loadReservations();
        loadStats();
    } catch (e) {
        error.textContent = e.message;
        error.hidden = false;
    } finally {
        submit.disabled = false;
        submit.textContent = "Save inspection";
    }
});

// ---------- Dëmtimet ----------

async function loadDamages() {
    const rows = await api("/api/admin/damages");
    document.querySelector("#damages").innerHTML = rows.length ? rows.map((d) => `
        <tr>
            <td>#${d.reservation_id}</td>
            <td>${escapeHtml(d.car)}</td>
            <td>${escapeHtml(d.client)}</td>
            <td>${d.angle.toLowerCase()}</td>
            <td>${d.severity.toLowerCase()}${d.damage_type ? ` · ${escapeHtml(d.damage_type.replace(/_/g, " "))}` : ""}</td>
            <td>${Math.round(d.confidence * 100)}%</td>
            <td>${money(d.estimated_cost)}</td>
            <td>${statusLabel(d.status)}</td>
            <td><a class="btn-sm" href="report.html?id=${d.reservation_id}">Open report</a></td>
        </tr>`).join("") : '<tr><td colspan="9" class="muted">No damages detected yet.</td></tr>';
}

// ---------- Flota ----------

const carForm = document.querySelector("#car-form");
let fleet = [];

async function loadFleet() {
    if (!carForm.category_id.options.length) {
        const [categories, locations] = await Promise.all([api("/api/categories"), api("/api/locations")]);
        carForm.category_id.innerHTML = categories.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");
        carForm.location_id.innerHTML = locations.map((l) => `<option value="${l.id}">${escapeHtml(l.name)}</option>`).join("");
    }
    fleet = await api("/api/admin/cars");
    document.querySelector("#fleet").innerHTML = fleet.map((c) => `
        <tr>
            <td><img class="thumb" src="${escapeHtml(mediaUrl(c.image_url))}" alt=""></td>
            <td><b>${escapeHtml(c.brand)} ${escapeHtml(c.model)}</b> ${c.year}<br><small class="muted">${escapeHtml(c.plate_number || "")}</small></td>
            <td>${escapeHtml(c.category)}</td>
            <td><input class="price-input" type="number" min="1" step="0.5" value="${c.price_per_day}" data-price="${c.id}" style="width:80px"> €</td>
            <td>${c.bookings}</td>
            <td>${c.review_count ? `★ ${c.rating} <small class="muted">(${c.review_count})</small>` : '<span class="muted">–</span>'}</td>
            <td>${statusLabel(c.status)}</td>
            <td class="row-actions">${c.status === "INACTIVE"
                ? `<button class="btn-sm primary" data-activate="${c.id}">Reactivate</button>`
                : `<button class="btn-sm" data-toggle="${c.id}">${c.status === "AVAILABLE" ? "Send to maintenance" : "Make available"}</button><button class="btn-sm" data-deactivate="${c.id}">Deactivate</button>`}
                <button class="btn-sm danger" data-delete="${c.id}">Delete</button></td>
        </tr>`).join("");
    document.querySelectorAll("#fleet tr").forEach((row, i) => row.classList.toggle("row-inactive", fleet[i].status === "INACTIVE"));

    const byId = (id) => fleet.find((c) => c.id === Number(id));
    document.querySelectorAll("[data-deactivate]").forEach((button) => button.addEventListener("click", () => {
        const car = byId(button.dataset.deactivate);
        if (confirm(`Deactivate ${car.brand} ${car.model}? Clients will no longer see it. Its history is kept.`)) {
            saveCar(car, { status: "INACTIVE" });
        }
    }));
    document.querySelectorAll("[data-activate]").forEach((button) => button.addEventListener("click", () =>
        saveCar(byId(button.dataset.activate), { status: "AVAILABLE" })));
    document.querySelectorAll("[data-delete]").forEach((button) => button.addEventListener("click", async () => {
        const car = byId(button.dataset.delete);
        if (!confirm(`Delete ${car.brand} ${car.model} permanently? This cannot be undone.`)) return;
        if (await run(() => api(`/api/admin/cars/${car.id}`, { method: "DELETE" }))) loadFleet();
    }));

    document.querySelectorAll("[data-toggle]").forEach((button) => button.addEventListener("click", () => {
        const car = fleet.find((c) => c.id === Number(button.dataset.toggle));
        saveCar(car, { status: car.status === "AVAILABLE" ? "MAINTENANCE" : "AVAILABLE" });
    }));
    document.querySelectorAll("[data-price]").forEach((input) => input.addEventListener("change", () => {
        const car = fleet.find((c) => c.id === Number(input.dataset.price));
        saveCar(car, { price_per_day: Number(input.value) });
    }));
}

async function saveCar(car, changes) {
    const fields = ["category_id", "location_id", "brand", "model", "year", "transmission", "seats", "price_per_day",
        "fuel_type", "deposit", "plate_number", "description", "image_url", "status"];
    const body = Object.fromEntries(fields.map((f) => [f, car[f]]));
    await run(() => api(`/api/admin/cars/${car.id}`, { method: "PUT", body: { ...body, ...changes } }));
    loadFleet();
    loadStats();
}

carForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(carForm);
    const photo = data.get("photo");
    data.delete("photo");
    const body = Object.fromEntries(data);
    for (const key of ["year", "seats", "price_per_day", "deposit", "category_id", "location_id"]) body[key] = Number(body[key]);
    const car = await api("/api/admin/cars", { method: "POST", body });
    if (photo && photo.name) {
        const form = new FormData();
        form.append("file", photo);
        await api(`/api/admin/cars/${car.id}/image`, { method: "POST", form });
    }
    carForm.reset();
    loadFleet();
});

// ---------- Mirëmbajtja e flotës ----------

const maintenanceModal = document.querySelector("#maintenance-modal");
const fleetInfoForm = document.querySelector("#fleet-info-form");
const maintenanceForm = document.querySelector("#maintenance-form");
const maintenanceError = document.querySelector("#maintenance-error");
const RECORD_TYPES = { SERVICE: "Service", REPAIR: "Repair", TIRES: "Tyres", REGISTRATION: "Registration", INSURANCE: "Insurance", OTHER: "Other" };
let maintenanceCars = [];
let maintenanceCar = null;

const km = (value) => (value === null || value === undefined ? "–" : `${Number(value).toLocaleString("en")} km`);
const todayIso = () => {
    const now = new Date();
    return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

function expiryCell(iso) {
    if (!iso) return '<span class="muted">missing</span>';
    const days = Math.round((new Date(iso) - new Date(todayIso())) / 86400000);
    const level = days < 0 ? "overdue" : days <= 30 ? "soon" : "ok";
    return `${formatDate(iso)}<br>${level === "ok" ? `<small class="muted">${days} days left</small>` : reminderLabel(level)}`;
}

function nextServiceCell(c) {
    if (!c.next_service_km && !c.next_service_date) return '<span class="muted">no service recorded</span>';
    const parts = [];
    if (c.km_to_service !== null) parts.push(c.km_to_service > 0 ? `in ${km(c.km_to_service)}` : `${km(-c.km_to_service)} late`);
    if (c.next_service_date) parts.push(`by ${formatDate(c.next_service_date)}`);
    return `${c.next_service_km ? km(c.next_service_km) : ""}<br><small class="muted">${parts.join(" · ")}</small>`;
}

async function loadMaintenance() {
    maintenanceCars = await api("/api/admin/maintenance");
    document.querySelector("#maintenance").innerHTML = maintenanceCars.map((c) => `
        <tr class="${c.status === "INACTIVE" ? "row-inactive" : ""}">
            <td><b>${escapeHtml(c.brand)} ${escapeHtml(c.model)}</b><br><small class="muted">${escapeHtml(c.plate_number || "")}</small></td>
            <td>${km(c.mileage_km)}</td>
            <td>${nextServiceCell(c)}</td>
            <td>${expiryCell(c.registration_expiry)}</td>
            <td>${expiryCell(c.insurance_expiry)}</td>
            <td><div class="alert-chips">${c.alerts.length
                ? c.alerts.map((a) => `<span class="status status-${a.level}">${escapeHtml(a.text)}</span>`).join("")
                : reminderLabel("ok")}</div></td>
            <td>${money(c.maintenance_cost)}</td>
            <td><button class="btn-sm primary" data-manage="${c.id}">Manage</button></td>
        </tr>`).join("");
    document.querySelectorAll("#maintenance [data-manage]").forEach((button) =>
        button.addEventListener("click", () => openMaintenance(Number(button.dataset.manage))));
}

async function openMaintenance(carId) {
    if (!maintenanceCars.length) maintenanceCars = await api("/api/admin/maintenance");
    maintenanceCar = maintenanceCars.find((c) => c.id === carId);
    if (!maintenanceCar) return;
    const c = maintenanceCar;
    document.querySelector("#maintenance-title").textContent = `${c.brand} ${c.model} · ${c.plate_number || ""}`;
    document.querySelector("#maintenance-alerts").innerHTML = c.alerts.length
        ? c.alerts.map((a) => `<span class="status status-${a.level}">${escapeHtml(a.text)}</span>`).join("")
        : reminderLabel("ok");
    for (const field of ["mileage_km", "service_interval_km", "last_service_km", "last_service_date", "registration_expiry", "insurance_expiry"]) {
        fleetInfoForm[field].value = c[field] === null || c[field] === undefined ? "" : String(c[field]).slice(0, 10);
    }
    maintenanceForm.reset();
    maintenanceForm.service_date.value = maintenanceForm.service_date.max = todayIso();
    maintenanceForm.mileage_km.value = c.mileage_km ?? "";
    toggleValidUntil();
    maintenanceError.hidden = true;
    loadHistory();
    if (!maintenanceModal.open) maintenanceModal.showModal();
}

async function loadHistory() {
    const rows = await api(`/api/admin/cars/${maintenanceCar.id}/maintenance`);
    document.querySelector("#maintenance-history").innerHTML = rows.length ? rows.map((m) => `
        <li>
            <span><b>${RECORD_TYPES[m.type]}</b> · ${formatDate(m.service_date)}${m.mileage_km ? ` · ${km(m.mileage_km)}` : ""}<br>
                <span class="muted">${escapeHtml(m.notes || "")}</span></span>
            <span>${money(m.cost)} <button class="btn-sm danger" data-remove="${m.id}" aria-label="Delete record">×</button></span>
        </li>`).join("") : '<li class="muted">No records yet.</li>';
    document.querySelectorAll("#maintenance-history [data-remove]").forEach((button) => button.addEventListener("click", async () => {
        if (!confirm("Delete this record?")) return;
        await run(() => api(`/api/admin/maintenance/${button.dataset.remove}`, { method: "DELETE" }));
        refreshMaintenance();
    }));
}

async function refreshMaintenance() {
    await loadMaintenance();
    loadStats();
    openMaintenance(maintenanceCar.id);
}

function toggleValidUntil() {
    const needed = ["REGISTRATION", "INSURANCE"].includes(maintenanceForm.type.value);
    maintenanceForm.querySelector("[data-valid-until]").hidden = !needed;
    maintenanceForm.valid_until.required = needed;
}

maintenanceForm.type.addEventListener("change", toggleValidUntil);
maintenanceModal.querySelector("[data-close]").addEventListener("click", () => maintenanceModal.close());

const numberOrNull = (value) => (value === "" ? null : Number(value));

async function showMaintenanceError(action) {
    maintenanceError.hidden = true;
    try {
        return await action();
    } catch (error) {
        maintenanceError.textContent = error.message;
        maintenanceError.hidden = false;
        return null;
    }
}

fleetInfoForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const f = fleetInfoForm;
    const ok = await showMaintenanceError(() => api(`/api/admin/cars/${maintenanceCar.id}/fleet-info`, {
        method: "PUT",
        body: {
            mileage_km: numberOrNull(f.mileage_km.value),
            service_interval_km: Number(f.service_interval_km.value),
            last_service_km: numberOrNull(f.last_service_km.value),
            last_service_date: f.last_service_date.value || null,
            registration_expiry: f.registration_expiry.value || null,
            insurance_expiry: f.insurance_expiry.value || null,
        },
    }));
    if (ok) refreshMaintenance();
});

maintenanceForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const f = maintenanceForm;
    const ok = await showMaintenanceError(() => api(`/api/admin/cars/${maintenanceCar.id}/maintenance`, {
        method: "POST",
        body: {
            type: f.type.value,
            service_date: f.service_date.value,
            mileage_km: numberOrNull(f.mileage_km.value),
            cost: Number(f.cost.value) || 0,
            notes: f.notes.value || null,
            valid_until: f.valid_until.value || null,
        },
    }));
    if (ok) refreshMaintenance();
});

// ---------- Përdoruesit ----------

async function loadUsers() {
    const users = await api("/api/admin/users");
    const me = Auth.user?.id;
    document.querySelector("#users").innerHTML = users.map((u) => `
        <tr class="${u.is_active ? "" : "row-inactive"}">
            <td><b>${escapeHtml(u.full_name)}</b></td>
            <td>${escapeHtml(u.email)}<br><small class="muted">${escapeHtml(u.phone || "")}</small></td>
            <td>${u.role === "ADMIN" ? "Admin" : "Client"}</td>
            <td>${u.bookings}</td>
            <td>${money(u.total_spent)}</td>
            <td>${u.last_booking ? formatDate(u.last_booking) : "–"}</td>
            <td>${formatDate(u.created_at)}</td>
            <td><span class="status status-${u.is_active ? "AVAILABLE" : "INACTIVE"}">${u.is_active ? "Active" : "Blocked"}</span></td>
            <td>${u.id === me ? '<span class="muted">you</span>'
                : `<button class="btn-sm ${u.is_active ? "danger" : "primary"}" data-user="${u.id}" data-active="${u.is_active ? 0 : 1}">${u.is_active ? "Block" : "Unblock"}</button>`}</td>
        </tr>`).join("");
    document.querySelectorAll("#users [data-user]").forEach((button) => button.addEventListener("click", async () => {
        const activate = button.dataset.active === "1";
        if (!activate && !confirm("Block this user? They will not be able to log in or book until you unblock them.")) return;
        await run(() => api(`/api/admin/users/${button.dataset.user}`, { method: "PATCH", body: { is_active: activate } }));
        loadUsers();
    }));
}

// ---------- Mesazhet e kontaktit ----------

async function loadMessages() {
    const rows = await api("/api/admin/messages");
    document.querySelector("#messages").innerHTML = rows.length ? rows.map((m) => `
        <tr class="${m.is_read ? "" : "message-unread"}">
            <td>${new Date(m.created_at + "Z").toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td>
            <td>${escapeHtml(m.name)}<br><small class="muted">${escapeHtml(m.email)}</small></td>
            <td><b>${escapeHtml(m.subject)}</b><div class="message-body">${escapeHtml(m.message)}</div></td>
            <td class="row-actions">
                <a class="btn-sm primary" href="mailto:${encodeURIComponent(m.email)}?subject=${encodeURIComponent("Re: " + m.subject)}">Reply</a>
                <button class="btn-sm" data-read="${m.id}" data-value="${m.is_read ? 0 : 1}">${m.is_read ? "Mark unread" : "Mark read"}</button>
                <button class="btn-sm danger" data-remove-message="${m.id}">Delete</button>
            </td>
        </tr>`).join("") : '<tr><td colspan="4" class="muted">No messages yet.</td></tr>';
    document.querySelectorAll("#messages [data-read]").forEach((button) => button.addEventListener("click", async () => {
        await run(() => api(`/api/admin/messages/${button.dataset.read}`, { method: "PATCH", body: { is_read: button.dataset.value === "1" } }));
        loadMessages();
        loadStats();
    }));
    document.querySelectorAll("#messages [data-remove-message]").forEach((button) => button.addEventListener("click", async () => {
        if (!confirm("Delete this message permanently?")) return;
        await run(() => api(`/api/admin/messages/${button.dataset.removeMessage}`, { method: "DELETE" }));
        loadMessages();
        loadStats();
    }));
}

// ---------- Vlerësimet ----------

async function loadReviews() {
    const rows = await api("/api/admin/reviews");
    document.querySelector("#reviews").innerHTML = rows.length ? rows.map((r) => `
        <tr>
            <td>${formatDate(r.created_at)}</td>
            <td>${escapeHtml(r.car)}<br><small class="muted">booking #${r.reservation_id}</small></td>
            <td>${escapeHtml(r.client)}</td>
            <td><span class="stars">${"★".repeat(r.rating)}<span>${"★".repeat(5 - r.rating)}</span></span></td>
            <td class="message-body">${escapeHtml(r.comment || "")}</td>
            <td><button class="btn-sm danger" data-remove-review="${r.id}">Delete</button></td>
        </tr>`).join("") : '<tr><td colspan="6" class="muted">No reviews yet.</td></tr>';
    document.querySelectorAll("#reviews [data-remove-review]").forEach((button) => button.addEventListener("click", async () => {
        if (!confirm("Delete this review? Use this for spam or offensive comments.")) return;
        await run(() => api(`/api/admin/reviews/${button.dataset.removeReview}`, { method: "DELETE" }));
        loadReviews();
    }));
}
