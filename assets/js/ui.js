// Small interactions. Everything here is optional: the pages work without it.
(() => {
  // Numbers arrive as data-* (the CSP blocks style attributes) and become custom properties.
  function fill() {
    requestAnimationFrame(() => {
      document.querySelectorAll(".meter i").forEach((el) => el.style.setProperty("--p", Number(el.dataset.p) || 0));
      document.querySelectorAll(".bar-fill").forEach((el) => el.style.setProperty("--h", (Number(el.dataset.h) || 0) / 100));
    });
  }

  // Hover or focus a bar to read its value.
  function bars() {
    const readout = document.querySelector("[data-readout]");
    document.querySelectorAll(".bar-col").forEach((bar) => {
      const show = () => { if (readout) readout.textContent = bar.dataset.label; bar.classList.add("hot"); };
      const hide = () => { if (readout) readout.textContent = ""; bar.classList.remove("hot"); };
      bar.addEventListener("pointerenter", show);
      bar.addEventListener("pointerleave", hide);
      bar.addEventListener("focus", show);
      bar.addEventListener("blur", hide);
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

  window.addEventListener("DOMContentLoaded", () => {
    fill();
    bars();
    profile();
  });
})();
