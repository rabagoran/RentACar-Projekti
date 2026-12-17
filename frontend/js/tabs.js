// Ndërrimi i skedave (tabs) në dashboard: butoni data-tab="x" shfaq seksionin data-panel="x".
function setupTabs(onChange) {
    const buttons = document.querySelectorAll("[data-tab]");
    buttons.forEach((button) => {
        button.addEventListener("click", () => {
            buttons.forEach((b) => b.setAttribute("aria-selected", String(b === button)));
            document.querySelectorAll("[data-panel]").forEach((panel) => {
                panel.hidden = panel.dataset.panel !== button.dataset.tab;
            });
            if (onChange) onChange(button.dataset.tab);
        });
    });
}

// Faqet e mbrojtura: nëse përdoruesi nuk është i kyçur, dërgohet te login.
function requireLogin(role) {
    if (!Auth.token || (role && Auth.user?.role !== role)) {
        location.href = `login.html?next=${encodeURIComponent(location.pathname.split("/").pop() + location.search)}`;
        return false;
    }
    return true;
}

const statusLabel = (status) => `<span class="status status-${status}">${status.charAt(0) + status.slice(1).toLowerCase()}</span>`;
