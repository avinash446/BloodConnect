// Small progressive-enhancement helpers. The server validates everything again.
(function () {
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  // Dismissible flash messages (success messages fade out on their own)
  $$("[data-dismiss]").forEach(b => b.addEventListener("click", () => b.closest(".flash").remove()));
  $$(".flash.success").forEach(f => setTimeout(() => f.remove(), 7000));

  // In-app back navigation: never send the user outside the app/site.
  $$('[data-back]').forEach(button => button.addEventListener('click', () => {
    const fallback = button.dataset.backFallback || '/';
    let sameSite = false;
    try { sameSite = !!document.referrer && new URL(document.referrer).origin === location.origin; } catch (_) {}
    if (sameSite && history.length > 1) history.back();
    else location.href = fallback;
  }));

  // Mobile navigation
  const nt = document.querySelector("[data-nav-toggle]");
  if (nt) nt.addEventListener("click", () => document.getElementById("main-nav").classList.toggle("open"));
  // Dashboard drawer: one state for the top-left and bottom "More" controls.
  const menuButtons = $$("[data-menu]");
  const sidebar = document.getElementById("sidebar");
  const closeMenu = () => {
    document.body.classList.remove("menu-open");
    menuButtons.forEach(b => b.setAttribute("aria-expanded", "false"));
  };
  const toggleMenu = e => {
    e.preventDefault();
    e.stopPropagation();
    const opening = !document.body.classList.contains("menu-open");
    document.body.classList.toggle("menu-open", opening);
    menuButtons.forEach(b => b.setAttribute("aria-expanded", String(opening)));
  };
  menuButtons.forEach(b => {
    b.setAttribute("aria-controls", "sidebar");
    b.setAttribute("aria-expanded", "false");
    b.addEventListener("click", toggleMenu);
  });
  document.addEventListener("click", e => {
    if (document.body.classList.contains("menu-open") &&
        sidebar && !sidebar.contains(e.target) && !e.target.closest("[data-menu]")) closeMenu();
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeMenu(); });
  // Selecting a drawer destination closes it before the next page loads.
  $$("#sidebar a").forEach(a => a.addEventListener("click", closeMenu));

  // Reveal extra fields when a checkbox is ticked (register: "I also want to donate")
  $$("[data-reveal]").forEach(cb => {
    const box = document.getElementById(cb.dataset.reveal);
    const apply = () => { box.hidden = !cb.checked; $$("[data-req]", box).forEach(el => { el.required = cb.checked; }); };
    cb.addEventListener("change", apply); apply();
  });

  // Show / hide password
  $$("[data-toggle-pw]").forEach(b => b.addEventListener("click", () => {
    const i = b.parentElement.querySelector("input");
    const show = i.type === "password";
    i.type = show ? "text" : "password";
    b.textContent = show ? "Hide" : "Show";
    b.setAttribute("aria-label", show ? "Hide password" : "Show password");
  }));

  // Digits only for phone fields
  $$("input[inputmode=numeric]").forEach(el =>
    el.addEventListener("input", () => { el.value = el.value.replace(/\D/g, ""); }));

  // Password confirmation check
  $$("form").forEach(form => {
    const a = form.querySelector("input[name=password]"), c = form.querySelector("input[name=confirm]");
    if (a && c) {
      const check = () => c.setCustomValidity(c.value && a.value !== c.value ? "Passwords do not match" : "");
      a.addEventListener("input", check); c.addEventListener("input", check);
    }
  });

  // Highlight invalid fields on submit
  $$("form[data-validate]").forEach(form => {
    form.addEventListener("submit", e => {
      let ok = true;
      $$("input, select, textarea", form).forEach(el => {
        el.classList.remove("invalid");
        if (!el.checkValidity()) { el.classList.add("invalid"); ok = false; }
      });
      if (!ok) { e.preventDefault(); form.reportValidity(); }
    });
  });

  // Confirm dangerous actions
  $$("form[data-confirm]").forEach(f => f.addEventListener("submit", e => {
    if (!confirm(f.dataset.confirm)) e.preventDefault();
  }));

  // Auto-submit selects marked with data-autosubmit
  $$("select[data-autosubmit]").forEach(s => s.addEventListener("change", () => s.form.submit()));

  // Prevent double submits
  $$("form").forEach(f => f.addEventListener("submit", e => {
    if (e.defaultPrevented) return;
    setTimeout(() => $$("button:not([type=button])", f).forEach(b => { if (!f.dataset.confirm) b.disabled = true; }), 0);
  }));

  // App feel: thin loading bar while the next screen loads (server-rendered pages)
  const bar = document.getElementById("topload");
  const startBar = () => { if (bar) { bar.classList.remove("done"); bar.classList.add("run"); } };
  document.addEventListener("click", e => {
    const a = e.target.closest("a[href]");
    if (!a || e.defaultPrevented || a.target === "_blank" || e.ctrlKey || e.metaKey) return;
    const h = a.getAttribute("href");
    if (!h || h.startsWith("#") || /^(tel:|mailto:|sms:|javascript:)/i.test(h)) return;
    if (a.origin && a.origin !== location.origin) return;
    startBar();
  });
  $$("form").forEach(f => f.addEventListener("submit", () => { if (!f.dataset.confirm) setTimeout(() => { if (!f.hasAttribute("data-stay")) startBar(); }, 0); }));
  window.addEventListener("pageshow", () => { if (bar) bar.classList.remove("run"); });
})();
