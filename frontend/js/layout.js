// Header-i dhe footer-i i përbashkët për të gjitha faqet.
// Çdo faqe e cakton vetëm <body data-page="..."> (dhe data-header="overlay" për faqen kryesore);
// kështu menyja dhe footer-i ndryshohen në një vend të vetëm.

const NAV_LINKS = [
    { page: "fleet", href: "index.html#fleet", label: "Fleet" },
    { page: "about", href: "about.html", label: "About" },
    { page: "terms", href: "terms.html", label: "Rental terms" },
    { page: "contact", href: "contact.html", label: "Contact" },
];

const BRAND = `
    <a class="brand" href="index.html" aria-label="RentACar – home">
        <span class="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" fill="none"><path d="M6 19.5 8.4 13a3 3 0 0 1 2.8-2h9.6a3 3 0 0 1 2.8 2l2.4 6.5"/><path d="M4.5 19.5h23a1.5 1.5 0 0 1 1.5 1.5v3.5H3V21a1.5 1.5 0 0 1 1.5-1.5Z"/><path d="M7.5 24.5V27m17-2.5V27"/></svg>
        </span>
        <span class="brand-name">Rent<em>A</em>Car</span>
    </a>`;

function renderHeader() {
    const page = document.body.dataset.page;
    const header = document.createElement("header");
    header.className = "site-header" + (document.body.dataset.header === "overlay" ? " is-overlay" : "");
    header.innerHTML = `
        <div class="header-inner page-width">
            ${BRAND}
            <button class="menu-toggle" type="button" aria-label="Open navigation" aria-expanded="false" aria-controls="main-navigation">
                <span></span><span></span>
            </button>
            <nav class="main-navigation" id="main-navigation" aria-label="Main navigation">
                ${NAV_LINKS.map((l) => `<a class="nav-link${l.page === page ? " active" : ""}" href="${l.href}"${l.page === page ? ' aria-current="page"' : ""}>${l.label}</a>`).join("")}
                <span class="nav-divider" aria-hidden="true"></span>
                <a class="nav-link account-link${["login", "signup", "dashboard", "admin"].includes(page) ? " active" : ""}" href="login.html">Log in</a>
                <a class="button button-gold nav-cta${page === "book" ? " active" : ""}" href="book.html">Book a car</a>
            </nav>
        </div>`;
    document.body.prepend(header);

    const toggle = header.querySelector(".menu-toggle");
    const nav = header.querySelector(".main-navigation");
    const setOpen = (open) => {
        toggle.setAttribute("aria-expanded", String(open));
        toggle.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
        nav.classList.toggle("is-open", open);
        document.body.classList.toggle("menu-open", open);
    };
    toggle.addEventListener("click", () => setOpen(toggle.getAttribute("aria-expanded") !== "true"));
    nav.addEventListener("click", (event) => { if (event.target.closest("a")) setOpen(false); });

    // header-i transparent mbi foto bëhet i errët kur lëvizet faqja
    if (header.classList.contains("is-overlay")) {
        const update = () => header.classList.toggle("is-solid", window.scrollY > 40);
        update();
        window.addEventListener("scroll", update, { passive: true });
    }
}

function renderFooter() {
    const footer = document.createElement("footer");
    footer.className = "site-footer";
    footer.innerHTML = `
        <div class="page-width footer-grid">
            <div class="footer-about">
                ${BRAND}
                <p>Hand-picked cars, transparent prices and a photo inspection at every pick-up and return. Drive with confidence.</p>
            </div>
            <div>
                <h3>Explore</h3>
                <a href="index.html#fleet">Our fleet</a>
                <a href="book.html">Book a car</a>
                <a href="index.html#concierge">Car finder</a>
                <a href="index.html#inspection">Damage inspection</a>
            </div>
            <div>
                <h3>Company</h3>
                <a href="about.html">About us</a>
                <a href="terms.html">Rental terms</a>
                <a href="contact.html">Contact</a>
                <a href="login.html">My account</a>
            </div>
            <div>
                <h3>Contact</h3>
                <p>Rr. Nëna Terezë 12, Prishtinë</p>
                <a href="tel:+38344100200">+383 44 100 200</a>
                <p>Mon–Sat · 08:00–20:00<br>Airport desk · every day</p>
            </div>
        </div>
        <div class="page-width footer-bottom">
            <span>© ${new Date().getFullYear()} RentACar. All rights reserved.</span>
            <span>Prishtinë · Prizren · Pejë · Airport</span>
        </div>`;
    document.body.append(footer);
}

renderHeader();
renderFooter();
