// Small progressive-enhancement helpers. The server validates everything again.
(function () {
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  // Dismissible flash messages (success messages fade out on their own)
  $$("[data-dismiss]").forEach(b => b.addEventListener("click", () => b.closest(".flash").remove()));
  $$(".flash.success").forEach(f => setTimeout(() => f.remove(), 7000));

  // Phone-width menu
  const toggle = document.querySelector("[data-nav-toggle]");
  const menu = document.getElementById("site-menu");
  if (toggle && menu) {
    const set = open => { menu.classList.toggle("open", open); toggle.setAttribute("aria-expanded", String(open)); };
    toggle.addEventListener("click", () => set(!menu.classList.contains("open")));
    document.addEventListener("keydown", e => { if (e.key === "Escape") set(false); });
  }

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

  // Thin loading bar while the next page loads (server-rendered pages)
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

  // Live updates: check every 5 seconds, refresh the page only when something changed
  const seen = document.body.dataset.live;
  if (seen !== undefined) {
    let dirty = false, stopped = false;
    document.addEventListener("input", () => { dirty = true; });
    const check = async () => {
      if (stopped || document.hidden) return;
      try {
        const res = await fetch("/live", { cache: "no-store" });
        if (!res.ok) return;
        const data = await res.json();
        if (data.sig === seen) return;
        stopped = true;
        if (!dirty) { location.reload(); return; }
        const bar = document.createElement("button");   // never wipe a half-filled form
        bar.type = "button"; bar.className = "btn primary update-bar";
        bar.textContent = "New update. Tap to refresh";
        bar.onclick = () => location.reload();
        document.body.appendChild(bar);
      } catch (_) { /* offline for a moment: try again */ }
    };
    setInterval(check, 5000);
    document.addEventListener("visibilitychange", check);
  }
})();
