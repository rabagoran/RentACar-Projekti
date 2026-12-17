// Llogaria e klientit: rezervimet (të ardhshme / të kaluara), vlerësimet dhe preferencat.

if (requireLogin()) {
    document.querySelector("#greeting").textContent = `Welcome, ${Auth.user.full_name.split(" ")[0]}.`;
    document.querySelector("#account-sub").textContent = Auth.user.email;
    document.querySelector("#booked-notice").hidden = !location.search.includes("booked=1");
    setupTabs();
    loadBookings();
    loadPreferences();
}

const STATUS_HELP = {
    PENDING: "Waiting for confirmation from our team.",
    CONFIRMED: "Confirmed – the car will be ready at pick-up.",
    ACTIVE: "On the road. Pick-up photos are in the report.",
    COMPLETED: "Returned. The inspection report is ready.",
    CANCELLED: "Cancelled.",
};

function bookingCard(r) {
    const canReview = r.status === "COMPLETED" && !r.review_rating;
    return `
        <article class="res-card${canReview ? " needs-review" : ""}">
            <img src="${escapeHtml(mediaUrl(r.image_url))}" alt="">
            <div class="res-info">
                <div class="res-title">${statusLabel(r.status)} <span class="muted">#${r.id}</span></div>
                <h3>${escapeHtml(r.brand)} ${escapeHtml(r.model)}</h3>
                <p>${formatDate(r.start_date)} → ${formatDate(r.end_date)}${r.pickup_location ? ` · ${escapeHtml(r.pickup_location)}` : ""}</p>
                <p class="muted">${STATUS_HELP[r.status] || ""}</p>
            </div>
            <div class="res-price">
                <strong>${money(r.total_price)}</strong>
                <span>Deposit ${money(r.deposit)}</span>
                ${r.damage_charge > 0 ? `<span class="charge">Damage charge ${money(r.damage_charge)}</span>` : ""}
            </div>
            <div class="res-actions">
                ${canReview ? `<button class="btn-sm primary" data-review="${r.id}">★ Leave a review</button>` : ""}
                ${r.review_rating ? `<span class="your-rating" title="Your rating">Your rating <span class="stars">${"★".repeat(r.review_rating)}<span>${"★".repeat(5 - r.review_rating)}</span></span></span>` : ""}
                ${["ACTIVE", "COMPLETED"].includes(r.status) ? `<a class="btn-sm" href="report.html?id=${r.id}">Inspection report</a>` : ""}
                ${["PENDING", "CONFIRMED"].includes(r.status) ? `<button class="btn-sm danger" data-cancel="${r.id}">Cancel</button>` : ""}
            </div>
        </article>`;
}

async function loadBookings() {
    const list = document.querySelector("#bookings");
    const bookings = await api("/api/me/reservations");
    const upcoming = bookings.filter((r) => ["PENDING", "CONFIRMED", "ACTIVE"].includes(r.status))
        .sort((a, b) => a.start_date.localeCompare(b.start_date));
    const past = bookings.filter((r) => ["COMPLETED", "CANCELLED"].includes(r.status));
    const toReview = bookings.filter((r) => r.status === "COMPLETED" && !r.review_rating);
    const spent = bookings.filter((r) => ["CONFIRMED", "ACTIVE", "COMPLETED"].includes(r.status))
        .reduce((sum, r) => sum + r.total_price + r.damage_charge, 0);

    document.querySelector("#account-stats").innerHTML = `
        <div class="stat"><span>Upcoming &amp; active</span><strong>${upcoming.length}</strong></div>
        <div class="stat"><span>Completed trips</span><strong>${bookings.filter((r) => r.status === "COMPLETED").length}</strong></div>
        <div class="stat"><span>Reviews to write</span><strong>${toReview.length}</strong></div>
        <div class="stat"><span>Total spent</span><strong>${money(spent)}</strong></div>`;

    // Thirrja për vlerësim: shfaqet sapo një veturë është kthyer dhe nuk është vlerësuar ende.
    const prompt = document.querySelector("#review-prompt");
    prompt.hidden = !toReview.length;
    if (toReview.length) {
        const r = toReview[0];
        prompt.innerHTML = `
            <img src="${escapeHtml(mediaUrl(r.image_url))}" alt="">
            <div>
                <p class="eyebrow">Your trip is complete</p>
                <h2>How was the ${escapeHtml(r.brand)} ${escapeHtml(r.model)}?</h2>
                <p>Rate the car and the service – it takes ten seconds and helps other clients choose.${toReview.length > 1 ? ` (${toReview.length} trips waiting for a review)` : ""}</p>
            </div>
            <button class="button button-gold" type="button" data-review="${r.id}">Leave a review</button>`;
    }

    if (!bookings.length) {
        list.innerHTML = '<div class="panel empty-panel"><h2>No bookings yet</h2><p class="muted">Your reservations will appear here.</p><a class="button button-dark" href="book.html">Reserve a car</a></div>';
        return;
    }
    list.innerHTML = `
        <section class="booking-group">
            <h2 class="group-title">Upcoming &amp; active</h2>
            ${upcoming.length ? upcoming.map(bookingCard).join("") : '<p class="muted group-empty">No upcoming trips. <a class="inline-link" href="book.html">Reserve a car →</a></p>'}
        </section>
        ${past.length ? `<section class="booking-group"><h2 class="group-title">Past trips</h2>${past.map(bookingCard).join("")}</section>` : ""}`;

    list.querySelectorAll("[data-cancel]").forEach((button) => {
        button.addEventListener("click", async () => {
            if (!confirm("Cancel this booking?")) return;
            await api(`/api/reservations/${button.dataset.cancel}/cancel`, { method: "POST" });
            loadBookings();
        });
    });
    document.querySelectorAll("#bookings [data-review], #review-prompt [data-review]").forEach((button) => {
        button.addEventListener("click", () => openReview(bookings.find((r) => r.id === Number(button.dataset.review))));
    });
}

// ---------- Vlerësimi i veturës pas kthimit ----------

const reviewModal = document.querySelector("#review-modal");
const reviewForm = document.querySelector("#review-form");
const reviewError = document.querySelector("#review-error");
let reviewing = null;

function openReview(reservation) {
    reviewing = reservation;
    reviewForm.reset();
    reviewError.hidden = true;
    document.querySelector("#review-title").textContent =
        `${reservation.brand} ${reservation.model} · ${formatDate(reservation.start_date)}`;
    reviewModal.showModal();
}

reviewModal.querySelector("[data-close]").addEventListener("click", () => reviewModal.close());

reviewForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(reviewForm);
    const submit = reviewForm.querySelector("button[type=submit]");
    submit.disabled = true;
    try {
        await api(`/api/reservations/${reviewing.id}/review`, {
            method: "POST",
            body: { rating: Number(data.get("rating")), comment: data.get("comment") || null },
        });
        reviewModal.close();
        loadBookings();
    } catch (error) {
        reviewError.textContent = error.message;
        reviewError.hidden = false;
    } finally {
        submit.disabled = false;
    }
});

async function loadPreferences() {
    const form = document.querySelector("#preferences-form");
    const [categories, prefs] = await Promise.all([api("/api/categories"), api("/api/me/preferences")]);
    form.preferred_category_id.insertAdjacentHTML("beforeend",
        categories.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join(""));
    for (const [key, value] of Object.entries(prefs)) {
        if (form[key] && value !== null) form[key].value = value;
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const number = (name) => Number(form[name].value) || null;
        await api("/api/me/preferences", {
            method: "PUT",
            body: {
                max_budget_per_day: number("max_budget_per_day"),
                preferred_category_id: number("preferred_category_id"),
                transmission: form.transmission.value || null,
                min_seats: number("min_seats"),
            },
        });
        document.querySelector("#preferences-saved").hidden = false;
    });
}
