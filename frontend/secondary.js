// Faqet e brendshme: kontakti, kyçja/regjistrimi dhe rivendosja e fjalëkalimit.
// (Menyja dhe footer-i vijnë nga js/layout.js.)

// "Log in" <-> "Create account" e ruajnë faqen ku duhet kthyer pas kyçjes (p.sh. rezervimin).
const nextPage = new URLSearchParams(location.search).get("next");
if (nextPage) {
    document.querySelectorAll("[data-keep-next]").forEach((link) => {
        link.href += `?next=${encodeURIComponent(nextPage)}`;
    });
}

// Dërgimi i një formulari te API: tregon gabimin ose mesazhin e suksesit.
function handleForm(form, send) {
    const error = form.querySelector("[data-form-message]");
    const success = form.querySelector("[data-form-success]");
    const submit = form.querySelector("button[type=submit]");
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        error.hidden = true;
        if (success) success.hidden = true;
        submit.disabled = true;
        try {
            await send(new FormData(form), success);
        } catch (e) {
            error.textContent = e.message;
            error.hidden = false;
        } finally {
            submit.disabled = false;
        }
    });
}

// Formulari i kontaktit – mesazhi ruhet në bazë dhe shfaqet te paneli i adminit (Messages)
document.querySelectorAll("[data-contact-form]").forEach((form) => {
    if (Auth.user) {
        form.querySelector("[name=name]").value = Auth.user.full_name;
        form.querySelector("[name=email]").value = Auth.user.email;
    }
    handleForm(form, async (data, success) => {
        const result = await api("/api/contact", { method: "POST", body: Object.fromEntries(data) });
        form.subject.value = "";
        form.message.value = "";
        success.textContent = result.message;
        success.hidden = false;
    });
});

// Kam harruar fjalëkalimin: kërkohet linku i rivendosjes
document.querySelectorAll("[data-forgot-form]").forEach((form) => {
    handleForm(form, async (data, success) => {
        const result = await api("/api/auth/forgot-password", { method: "POST", body: { email: data.get("email") } });
        success.textContent = result.message;
        success.hidden = false;
        // pa server email-i (vetëm në prezantim lokal) linku shfaqet këtu
        const demo = form.querySelector("[data-demo-link]");
        demo.hidden = !result.demo_link;
        if (result.demo_link) demo.querySelector("a").href = result.demo_link;
    });
});

// Fjalëkalimi i ri me token-in nga linku
document.querySelectorAll("[data-reset-form]").forEach((form) => {
    const token = new URLSearchParams(location.search).get("token");
    if (!token) {
        const error = form.querySelector("[data-form-message]");
        error.textContent = "This page needs the link from the reset email.";
        error.hidden = false;
        form.querySelector("button[type=submit]").disabled = true;
        return;
    }
    handleForm(form, async (data, success) => {
        if (data.get("password") !== data.get("confirm")) throw new Error("The two passwords do not match.");
        await api("/api/auth/reset-password", { method: "POST", body: { token, password: data.get("password") } });
        form.querySelectorAll("input").forEach((input) => { input.disabled = true; });
        form.querySelector("button[type=submit]").style.display = "none";
        success.hidden = false;
    });
});

// Kyçja dhe regjistrimi
document.querySelectorAll("[data-auth-form]").forEach((form) => {
    const message = form.querySelector("[data-form-message]");

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const data = new FormData(form);
        const isLogin = form.dataset.authForm === "login";
        const body = isLogin
            ? { email: data.get("email"), password: data.get("password") }
            : {
                full_name: `${data.get("first-name")} ${data.get("last-name")}`.trim(),
                email: data.get("email"),
                password: data.get("password"),
            };

        message.hidden = true;
        form.querySelector("button[type=submit]").disabled = true;
        try {
            const result = await api(isLogin ? "/api/auth/login" : "/api/auth/register", { method: "POST", body });
            Auth.save(result.token, result.user);
            const next = new URLSearchParams(location.search).get("next");
            // lejohen vetëm faqet e këtij sajti
            location.href = next && /^[\w-]+\.html/.test(next) ? next : Auth.homePage();
        } catch (error) {
            message.textContent = error.message;
            message.hidden = false;
        } finally {
            form.querySelector("button[type=submit]").disabled = false;
        }
    });
});
