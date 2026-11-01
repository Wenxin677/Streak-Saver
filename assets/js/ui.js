// Motion and small interactions. Everything here is optional: the pages work without it.
(() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  
  // The tab pill slides to a tab the moment it is clicked, before the next page
  // arrives, so the switch feels instant even when the server is slow. The new
  // page draws the pill already in place (the current link carries the same
  // background until this script runs).
  function placeIndicator() {
    const nav = document.querySelector(".tabs[data-tabs]");
    const ind = nav && nav.querySelector(".tab-ind");
    const cur = nav && nav.querySelector('a[aria-current="page"]');
    if (!ind || !cur) return;
    ind.style.transition = "none";
    ind.style.width = cur.offsetWidth + "px";
    ind.style.transform = `translateX(${cur.offsetLeft}px)`;
    ind.getBoundingClientRect();
    ind.style.transition = "";
    ind.classList.add("on");
    nav.addEventListener("click", (e) => {
      const link = e.target.closest("a");
      if (!link || link === cur || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
      ind.style.width = link.offsetWidth + "px";
      ind.style.transform = `translateX(${link.offsetLeft}px)`;
      nav.querySelectorAll("a").forEach((a) => a.classList.toggle("pending", a === link));
    });
  }

  // Numbers count up, the ring fills and the bars grow.
  function animateNumbers() {
    document.querySelectorAll("[data-count]").forEach((el) => {
      const end = Number(el.dataset.count) || 0;
      const suffix = el.dataset.suffix || "";
      if (reduce || end === 0) return;
      const start = performance.now();
      const tick = (now) => {
        const t = Math.min(1, (now - start) / 900);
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

  // Hover or focus a bar to read its value.
  function bars() {
    const readout = document.querySelector("[data-readout]");
    document.querySelectorAll(".bar-col").forEach((bar) => {
      const show = () => { if (readout) readout.textContent = bar.dataset.label; bar.classList.add("hot"); };
      const hide = () => { if (readout) readout.textContent = "Hover a bar"; bar.classList.remove("hot"); };
      bar.addEventListener("pointerenter", show);
      bar.addEventListener("pointerleave", hide);
      bar.addEventListener("focus", show);
      bar.addEventListener("blur", hide);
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

  // Profile card.
  function profile() {
    const dialog = document.getElementById("profile");
    const open = document.querySelector("[data-profile-open]");
    if (!dialog || !open || typeof dialog.showModal !== "function") return;
    open.addEventListener("click", () => dialog.showModal());
    dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
  }

  function init() {
    placeIndicator();
    animateNumbers();
    bars();
    tilt();
    profile();
  }
  window.addEventListener("DOMContentLoaded", init);
  // Tab links are boosted by htmx: the body is swapped without a reload.
  document.addEventListener("htmx:afterSettle", (event) => {
    if (event.target === document.body) init();
  });
  window.addEventListener("resize", () => {
    const nav = document.querySelector(".tabs[data-tabs]");
    const ind = nav && nav.querySelector(".tab-ind");
    const cur = nav && nav.querySelector('a[aria-current="page"]');
    if (ind && cur) { ind.style.transform = `translateX(${cur.offsetLeft}px)`; ind.style.width = cur.offsetWidth + "px"; }
  });
})();
