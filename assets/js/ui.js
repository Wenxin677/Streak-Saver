// Motion and small interactions. Everything here is optional: the pages work without it.
(() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  
  // The tab pill slides to a tab the moment it is clicked, before the next page
  // arrives, so the switch feels instant even when the server is slow. The header
  // stays on the page while only #main is swapped, so this is set up once.
  function moveIndicator(animate) {
    const nav = document.querySelector(".tabs[data-tabs]");
    const ind = nav && nav.querySelector(".tab-ind");
    const cur = nav && nav.querySelector('a[aria-current="page"]');
    if (!ind || !cur) return;
    if (!animate) ind.style.transition = "none";
    ind.style.width = cur.offsetWidth + "px";
    ind.style.transform = `translateX(${cur.offsetLeft}px)`;
    if (!animate) {
      ind.getBoundingClientRect();
      ind.style.transition = "";
    }
    ind.classList.add("on");
  }

  function headerSetup() {
    const nav = document.querySelector(".tabs[data-tabs]");
    const ind = nav && nav.querySelector(".tab-ind");
    moveIndicator(false);
    document.addEventListener("click", (e) => {
      const link = e.target.closest(".tabs[data-tabs] a, .tabbar a");
      if (!link || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
      document.querySelectorAll(".tabs[data-tabs] a, .tabbar a").forEach((a) => a.classList.toggle("pending", a.dataset.section === link.dataset.section));
      const mine = nav && nav.querySelector(`a[data-section="${link.dataset.section}"]`);
      if (ind && mine) {
        ind.style.width = mine.offsetWidth + "px";
        ind.style.transform = `translateX(${mine.offsetLeft}px)`;
      }
    });
    // Profile card.
    const dialog = document.getElementById("profile");
    const open = document.querySelector("[data-profile-open]");
    if (dialog && open && typeof dialog.showModal === "function") {
      open.addEventListener("click", () => dialog.showModal());
      dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
    }
  }

  // After #main is swapped the page says which section it belongs to.
  function syncNav() {
    const main = document.getElementById("main");
    const section = main && main.dataset.section;
    document.querySelectorAll(".tabs[data-tabs] a, .tabbar a").forEach((a) => {
      if (a.dataset.section === section) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
      a.classList.remove("pending");
    });
    moveIndicator(true);
  }

  // Numbers count up, the ring fills and the bars grow.
  function animateNumbers() {
    document.querySelectorAll("[data-count]").forEach((el) => {
      const end = Number(el.dataset.count) || 0;
      const suffix = el.dataset.suffix || "";
      if (reduce || end === 0) return;
      const start = performance.now();
      const tick = (now) => {
        const t = Math.min(1, (now - start) / 600);
        el.textContent = Math.round(end * (1 - Math.pow(1 - t, 3))) + suffix;
        if (t < 1) requestAnimationFrame(tick);
      };
      el.textContent = "0" + suffix;
      requestAnimationFrame(tick);
    });
    requestAnimationFrame(() => {
      document.querySelectorAll(".ring-fill").forEach((el) => el.style.setProperty("--p", (Number(el.dataset.p) || 0) / 100));
      document.querySelectorAll(".bar-fill").forEach((el) => el.style.setProperty("--h", (Number(el.dataset.h) || 0) / 100));
    });
  }

  // Stat cards tilt towards the pointer.
  function tilt() {
    if (reduce) return;
    document.querySelectorAll(".stat-card").forEach((card) => {
      card.addEventListener("pointermove", (e) => {
        const r = card.getBoundingClientRect();
        card.style.setProperty("--rx", (((e.clientY - r.top) / r.height - 0.5) * -8).toFixed(2) + "deg");
        card.style.setProperty("--ry", (((e.clientX - r.left) / r.width - 0.5) * 8).toFixed(2) + "deg");
      });
      card.addEventListener("pointerleave", () => {
        card.style.removeProperty("--rx");
        card.style.removeProperty("--ry");
      });
    });
  }

  function init() {
    animateNumbers();
    tilt();
  }
  window.addEventListener("DOMContentLoaded", () => { headerSetup(); init(); });
  // Tab links are boosted by htmx: only #main is swapped, without a reload.
  document.addEventListener("htmx:afterSettle", (event) => {
    if (event.target.id !== "main") return;
    syncNav();
    init();
  });
  // A tab request that fails falls back to a normal page load.
  const fallback = (event) => {
    const path = event.detail.pathInfo && event.detail.pathInfo.requestPath;
    if (event.detail.boosted && path) window.location.assign(path);
  };
  document.addEventListener("htmx:responseError", fallback);
  document.addEventListener("htmx:sendError", fallback);
  window.addEventListener("resize", () => moveIndicator(false));
})();
