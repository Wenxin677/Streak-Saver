// Closes a toast on click, and lets it leave by itself after a few seconds.
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-toast-close]");
  if (button) button.closest("[data-toast]").remove();
});
window.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-toast]:not(.toast-error)").forEach((toast) => {
    setTimeout(() => toast.remove(), 6000);
  });
});
// Suggests this device's time zone while the saved one is still the default.
// Nothing is saved until the owner presses Save.
window.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("select[data-detect-timezone]").forEach((select) => {
    if (select.value !== "UTC") return;
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (!zone || zone === "UTC") return;
    const option = Array.from(select.options).find((o) => o.value === zone);
    if (!option) return;
    select.value = zone;
    const note = document.createElement("p");
    note.className = "help";
    note.textContent = "Picked from this device. Press Save to keep it.";
    select.after(note);
  });
});
