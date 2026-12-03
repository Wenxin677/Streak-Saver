// Light / dark switch. Loaded in <head> without defer so the saved choice is
// applied before the first paint. With no saved choice the device decides
// (see the prefers-color-scheme block in app.css).
(() => {
  const KEY = "theme";
  const root = document.documentElement;
  const dark = matchMedia("(prefers-color-scheme: dark)");

  function saved() {
    try {
      const v = localStorage.getItem(KEY);
      return v === "dark" || v === "light" ? v : null;
    } catch (e) {
      return null;
    }
  }

  function current() {
    return root.dataset.theme || (dark.matches ? "dark" : "light");
  }

  // The browser's own bar takes the page colour, so it follows the theme.
  function chrome() {
    const meta = document.querySelector('meta[name="theme-color"]');
    const bg = getComputedStyle(root).getPropertyValue("--bg").trim();
    if (meta && bg) meta.setAttribute("content", bg);
  }

  function sync() {
    chrome();
    const next = current() === "dark" ? "light" : "dark";
    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.setAttribute("aria-label", `Switch to ${next} mode`);
      btn.setAttribute("title", `Switch to ${next} mode`);
      btn.dataset.mode = current();
    });
  }

  const choice = saved();
  if (choice) root.dataset.theme = choice;
  chrome();

  function apply(next) {
    root.dataset.theme = next;
    try { localStorage.setItem(KEY, next); } catch (err) { /* private mode: lasts for this page only */ }
    sync();
  }

  // The theme changes at once. No view transition runs here: a same-document
  // transition over the whole page is what crashed the tab (docs/changes/2026/2026-12-03-theme-switch-no-view-transition.md).
  document.addEventListener("click", (e) => {
    const button = e.target.closest("[data-theme-toggle]");
    if (!button) return;
    apply(current() === "dark" ? "light" : "dark");
  });

  dark.addEventListener("change", sync);
  window.addEventListener("DOMContentLoaded", () => {
    sync();
    // Icons turn only for changes made from now on, not for the first state.
    requestAnimationFrame(() => root.classList.add("theme-ready"));
  });
  document.addEventListener("htmx:afterSettle", sync);
})();
