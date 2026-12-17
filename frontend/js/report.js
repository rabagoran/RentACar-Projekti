// Raporti i inspektimit: fotot para/pas, dëmtimet e gjetura dhe kostoja.
// Administratori mund ta konfirmojë ose refuzojë secilin dëmtim.

const reservationId = new URLSearchParams(location.search).get("id");
const isAdmin = Auth.user?.role === "ADMIN";
const ANGLE_NAMES = { FRONT: "Front", REAR: "Rear", LEFT: "Left side", RIGHT: "Right side" };

if (requireLogin()) {
    document.querySelector("#back-link").href = isAdmin ? "admin.html" : "dashboard.html";
    loadReport();
}

async function loadReport() {
    const report = await api(`/api/reservations/${reservationId}/report`);
    const r = report.reservation;
    const pickup = report.inspections.find((i) => i.type === "PICKUP");
    const ret = report.inspections.find((i) => i.type === "RETURN");

    document.querySelector("#report-title").textContent = `${r.brand} ${r.model} · Reservation #${r.id}`;
    document.querySelector("#report-subtitle").innerHTML =
        `${escapeHtml(r.full_name)} · ${formatDate(r.start_date)} → ${formatDate(r.end_date)} · ${statusLabel(r.status)}`;

    const toReview = report.damages.filter((d) => d.status === "DETECTED").length;
    const reviewText = toReview === 1 ? "1 damage to review" : `${toReview} damages to review`;
    const steps = [
        ["Booked", true],
        [`Pick-up inspection${pickup ? ` · ${pickup.mileage_km ?? "–"} km` : ""}`, Boolean(pickup)],
        [`Return inspection${ret ? ` · ${ret.mileage_km ?? "–"} km` : ""}`, Boolean(ret)],
        [ret ? (toReview ? reviewText : "Damages reviewed") : "Damage review", Boolean(ret) && !toReview],
    ];
    document.querySelector("#steps").innerHTML = steps.map(([text, done]) => `<li class="${done ? "done" : ""}">${text}</li>`).join("");

    const s = report.summary;
    document.querySelector("#summary").innerHTML = `
        <div><span>Confirmed damage</span><strong>${money(s.confirmed_cost)}</strong></div>
        <div><span>Waiting for review</span><strong>${money(s.pending_review_cost)}</strong></div>
        <div><span>Deducted from deposit (${money(r.deposit)})</span><strong>${money(s.deducted_from_deposit)}</strong></div>
        <div><span>${s.extra_to_pay ? "Extra to pay" : "Deposit refund"}</span><strong>${money(s.extra_to_pay || s.deposit_refund)}</strong></div>`;

    document.querySelector("#angles").innerHTML = Object.keys(ANGLE_NAMES)
        .filter((angle) => pickup?.photos[angle] || ret?.photos[angle])
        .map((angle) => anglePanel(angle, pickup, ret, report))
        .join("");

    document.querySelectorAll("[data-review]").forEach((button) => {
        button.addEventListener("click", async () => {
            button.disabled = true;
            await api(`/api/admin/damages/${button.dataset.id}`, { method: "PATCH", body: { status: button.dataset.review } });
            loadReport();
        });
    });

    // ndërrimi i pamjes: dëmtimet e shënuara / foto e marrjes / harta e ndryshimeve
    document.querySelectorAll(".viewer").forEach((viewer) => {
        const main = viewer.querySelector(".viewer-main img");
        viewer.querySelectorAll("[data-view]").forEach((tab) => {
            tab.addEventListener("click", () => {
                viewer.querySelectorAll("[data-view]").forEach((t) => t.setAttribute("aria-pressed", String(t === tab)));
                main.src = tab.dataset.view;
                main.alt = tab.textContent.trim();
                main.parentElement.href = tab.dataset.view;
            });
        });
    });
}

function anglePanel(angle, pickup, ret, report) {
    const analysis = report.analysis[angle];
    const damages = report.damages.filter((d) => d.angle === angle);
    const figure = (src, caption) => src
        ? `<figure><a href="${src}" target="_blank"><img src="${src}" alt="${caption}"></a><figcaption>${caption}</figcaption></figure>`
        : "";

    if (!analysis) {
        const images = figure(mediaUrl(pickup?.photos[angle]), "At pick-up") + figure(mediaUrl(ret?.photos[angle]), "At return");
        return `<section class="panel"><h2>${ANGLE_NAMES[angle]}</h2><div class="compare">${images}</div></section>`;
    }

    const views = [
        ["Detected changes", mediaUrl(analysis.annotated)],
        ["At pick-up", mediaUrl(analysis.before)],
        ["At return", mediaUrl(analysis.aligned)],
        ["Difference heatmap", mediaUrl(analysis.heatmap)],
    ];
    const viewer = `
        <div class="viewer">
            <div class="viewer-tabs" role="group" aria-label="Photo view">
                ${views.map(([label, src], i) => `<button type="button" data-view="${src}" aria-pressed="${i === 0}">${label}</button>`).join("")}
            </div>
            <a class="viewer-main" href="${views[0][1]}" target="_blank"><img src="${views[0][1]}" alt="${views[0][0]}"></a>
        </div>`;

    const quality = analysis.alignment_quality;
    const qualityText = quality == null ? "" :
        `<span class="align-badge ${quality >= 0.5 ? "good" : quality > 0 ? "weak" : "bad"}">Photo match ${Math.round(quality * 100)}%</span>`;
    const warnings = (analysis.warnings || []).map((w) => `<p class="notice warning">${escapeHtml(w)}</p>`).join("");

    const result = damages.length
        ? `<div class="damage-list">${damages.map((d, i) => damageItem(d, i + 1, analysis)).join("")}</div>`
        : '<p class="notice success">No new damage found on this side.</p>';

    return `
        <section class="panel">
            <div class="panel-head"><h2>${ANGLE_NAMES[angle]}</h2>${qualityText}</div>
            ${warnings}
            ${viewer}
            ${result}
        </section>`;
}

// Prerja e zonës së dëmtuar nga fotoja (fotot e analizës janë 1200 px të gjera, si te detector.py)
const ANALYSIS_WIDTH = 1200;
function crop(src, d, size = 112) {
    const pad = Math.max(d.box_w, d.box_h) * 0.5 + 16;
    const side = Math.max(d.box_w, d.box_h) + 2 * pad;
    const x0 = Math.max(0, d.box_x + d.box_w / 2 - side / 2);
    const y0 = Math.max(0, d.box_y + d.box_h / 2 - side / 2);
    const scale = size / side;
    return `<span class="crop" style="background-image:url('${src}');background-size:${ANALYSIS_WIDTH * scale}px auto;` +
        `background-position:-${x0 * scale}px -${y0 * scale}px"></span>`;
}

// kush e gjeti zonën: krahasimi i fotove (OpenCV), modeli i trajnuar, apo të dy
const FOUND_BY = { OPENCV: "photo comparison", MODEL: "trained model", BOTH: "photo comparison + trained model" };

function damageItem(d, number, analysis) {
    const rawType = d.damage_type ? d.damage_type.replace(/_/g, " ") : "change in paint or shape";
    const type = rawType.charAt(0).toUpperCase() + rawType.slice(1);
    const buttons = isAdmin && d.status === "DETECTED"
        ? `<div class="damage-actions">
               <button class="btn-sm primary" data-review="CONFIRMED" data-id="${d.id}">Confirm damage</button>
               <button class="btn-sm" data-review="REJECTED" data-id="${d.id}">Not damage</button>
           </div>`
        : "";
    return `
        <div class="damage-item severity-${d.severity.toLowerCase()}">
            <div class="crops" aria-label="Before and after close-up">
                <figure>${crop(mediaUrl(analysis.before), d)}<figcaption>Before</figcaption></figure>
                <figure>${crop(mediaUrl(analysis.aligned), d)}<figcaption>After</figcaption></figure>
            </div>
            <div class="grow">
                <strong>#${number} · ${escapeHtml(type)}</strong>
                <span class="sev-pill">${d.severity.toLowerCase()}</span>
                <small>${Math.round(d.confidence * 100)}% confidence · covers ${d.area_percent}% of the photo
                    · found by ${FOUND_BY[d.detected_by] || FOUND_BY.OPENCV}</small>
                ${d.ai_verdict ? `<small>AI: ${escapeHtml(d.ai_verdict)}</small>` : ""}
            </div>
            <div class="damage-cost">
                <b>${money(d.estimated_cost)}</b>
                ${statusLabel(d.status)}
            </div>
            ${buttons}
        </div>`;
}
