// Lidhja me backend-in (FastAPI). Nëse faqja hapet pa server (p.sh. direkt nga skedari),
// faqet përdorin të dhënat statike nga cars-data.js.
const API_BASE = location.port === "8000" ? "" : "http://localhost:8000";

const Auth = {
    get token() {
        try { return localStorage.getItem("rac_token"); } catch { return null; }
    },
    get user() {
        try { return JSON.parse(localStorage.getItem("rac_user") || "null"); } catch { return null; }
    },
    save(token, user) {
        try {
            localStorage.setItem("rac_token", token);
            localStorage.setItem("rac_user", JSON.stringify(user));
        } catch { /* private mode */ }
    },
    logout() {
        try {
            localStorage.removeItem("rac_token");
            localStorage.removeItem("rac_user");
        } catch { /* ignore */ }
        location.href = "index.html";
    },
    homePage() {
        return this.user?.role === "ADMIN" ? "admin.html" : "dashboard.html";
    },
};

class ApiError extends Error {
    constructor(message, status) {
        super(message);
        this.status = status;
    }
}

async function api(path, { method = "GET", body, form } = {}) {
    const headers = {};
    if (Auth.token) headers.Authorization = `Bearer ${Auth.token}`;
    if (body !== undefined) headers["Content-Type"] = "application/json";

    let response;
    try {
        response = await fetch(API_BASE + path, {
            method,
            headers,
            body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
        });
    } catch {
        throw new ApiError("Serveri nuk është i qasshëm. Nisni backend-in me start.bat.", 0);
    }

    const data = await response.json().catch(() => ({}));
    if (response.status === 401 && Auth.token) {
        Auth.logout();
    }
    if (!response.ok) {
        const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(", ") : data.detail;
        throw new ApiError(detail || "Ndodhi një gabim.", response.status);
    }
    return data;
}

// URL e plotë për fotot që i shërben backend-i (/uploads/...)
function mediaUrl(path) {
    if (!path) return "";
    return path.startsWith("/uploads") ? API_BASE + path : path;
}

const money = (value) => `€${Number(value).toLocaleString("en", { maximumFractionDigits: 2 })}`;
const formatDate = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

function escapeHtml(text) {
    return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Në header: "Log in" bëhet "My account"/"Dashboard" + "Log out" kur përdoruesi është i kyçur.
function updateAccountLinks() {
    const link = document.querySelector(".account-link");
    if (!link || !Auth.user) return;
    link.textContent = Auth.user.role === "ADMIN" ? "Dashboard" : "My account";
    link.href = Auth.homePage();
    const logout = document.createElement("a");
    logout.className = "nav-link";
    logout.href = "#";
    logout.textContent = "Log out";
    logout.addEventListener("click", (event) => {
        event.preventDefault();
        Auth.logout();
    });
    link.after(logout);
}

document.addEventListener("DOMContentLoaded", updateAccountLinks);
