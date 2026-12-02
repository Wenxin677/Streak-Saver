// Light / dark switch. Loaded in <head> without defer so the saved choice is
// applied before the first paint. With no saved choice the device decides
// (see the prefers-color-scheme block in app.css).
(() => {
  const KEY = "theme";
  const root = document.documentElement;
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const EASE = "cubic-bezier(.23, 1, .32, 1)"; // --ease-out
  let running = false; // a reveal is on screen: further presses are ignored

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

  // The new theme grows as a circle from the pressed toggle. Without view
  // transitions, or with reduced motion, the theme simply changes.
  function reveal(next, button, e) {
    const box = button.getBoundingClientRect();
    const keyboard = !e.clientX && !e.clientY;
    const x = keyboard ? box.left + box.width / 2 : e.clientX;
    const y = keyboard ? box.top + box.height / 2 : e.clientY;
    const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    const round = button.classList.contains("theme-toggle");
    running = true;
    root.classList.add("vt-theme");
    button.classList.add("theme-toggle-active");
    const end = () => {
      running = false;
      root.classList.remove("vt-theme");
      button.classList.remove("theme-toggle-active");
    };
    let transition;
    try {
      transition = document.startViewTransition(() => apply(next));
    } catch (err) {
      end();
      apply(next);
      return;
    }
    transition.ready.then(() => {
      root.animate(
        { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
        { duration: 450, easing: EASE, pseudoElement: "::view-transition-new(root)" },
      );
      const turn = round ? "rotate(90deg) scale(.4)" : "scale(.9)";
      const back = round ? "rotate(-90deg) scale(.4)" : "scale(.9)";
      root.animate({ opacity: [1, 0], transform: ["none", turn] }, { duration: 300, easing: EASE, fill: "both", pseudoElement: "::view-transition-old(theme-toggle)" });
      root.animate({ opacity: [0, 1], transform: [back, "none"] }, { duration: 300, easing: EASE, fill: "both", pseudoElement: "::view-transition-new(theme-toggle)" });
    }, () => {});
    transition.finished.then(end, end);
  }

  document.addEventListener("click", (e) => {
    const button = e.target.closest("[data-theme-toggle]");
    if (!button || running) return;
    const next = current() === "dark" ? "light" : "dark";
    if (typeof document.startViewTransition !== "function" || reduce.matches) apply(next);
    else reveal(next, button, e);
  });

  dark.addEventListener("change", sync);
  window.addEventListener("DOMContentLoaded", () => {
    sync();
    // Icons turn only for changes made from now on, not for the first state.
    requestAnimationFrame(() => root.classList.add("theme-ready"));
  });
  document.addEventListener("htmx:afterSettle", sync);
})();
