// Closes a toast on click, and lets it leave by itself after a few seconds.
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-toast-close]");
  if (button) button.closest("[data-toast]").remove();
});
function startToasts() {
  document.querySelectorAll("[data-toast]:not(.toast-error)").forEach((toast) => {
    setTimeout(() => toast.remove(), 6000);
  });
}
// Tab links are boosted by htmx: the page body is swapped, not reloaded, so
// the page setup runs again after each swap.
window.addEventListener("DOMContentLoaded", startToasts);
// Suggests this device's time zone while the saved one is still the default.
// Nothing is saved until the owner presses Save.
function detectTimezone() {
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
}
window.addEventListener("DOMContentLoaded", detectTimezone);
document.addEventListener("htmx:afterSettle", (event) => {
  if (event.target !== document.body) return;
  startToasts();
  detectTimezone();
});
// A profile picture that fails to load (an expired link) is hidden, so the
// letter underneath shows. `error` does not bubble, hence the capture. A picture
// that failed before this script ran is caught by the check below.
document.addEventListener(
  "error",
  (event) => {
    if (event.target.matches && event.target.matches("img[data-avatar]")) {
      event.target.classList.add("failed");
    }
  },
  true,
);
function hideBrokenAvatars() {
  document.querySelectorAll("img[data-avatar]").forEach((img) => {
    if (img.complete && img.naturalWidth === 0) img.classList.add("failed");
  });
}
window.addEventListener("DOMContentLoaded", hideBrokenAvatars);
document.addEventListener("htmx:afterSettle", hideBrokenAvatars);

// A short message in the corner. Text only; used by scripts, not by templates.
window.showToast = function (text, bad) {
  // One box holds every toast, so two at once stack instead of overlapping.
  let box = document.querySelector(".toasts[data-live]");
  if (!box) {
    box = document.createElement("div");
    box.className = "toasts";
    box.dataset.live = "";
    box.setAttribute("aria-live", "polite");
    document.body.append(box);
  }
  const item = document.createElement("div");
  item.className = "toast" + (bad ? " toast-error" : "");
  item.setAttribute("role", bad ? "alert" : "status");
  const dot = document.createElement("span");
  dot.className = "toast-dot";
  const label = document.createElement("span");
  label.className = "toast-text";
  label.textContent = text;
  item.append(dot, label);
  box.append(item);
  setTimeout(() => {
    item.remove();
    if (!box.children.length) box.remove();
  }, bad ? 12000 : 6000);
};
