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
