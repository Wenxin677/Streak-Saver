// Shows the dashboard's "name or picture changed" notices as pop-ups that leave
// by themselves. The server renders them hidden ([data-change-notices]); closing
// one, by the timer or the x, also sends its Dismiss form so it stays gone after
// a reload. A hovered pop-up keeps its place (the countdown pauses in CSS).
(() => {
  const STAGGER = 600;
  const LIFE_MS = 4000;
  const LEAVE_MS = 540;
  // Notices already on screen or dismissed, so a tab round-trip while one is
  // still showing does not pop the same one twice.
  const seen = new Set();

  function box() {
    let el = document.querySelector(".toasts[data-changes]");
    if (!el) {
      el = document.createElement("div");
      el.className = "toasts change-toasts";
      el.dataset.changes = "";
      el.setAttribute("aria-live", "polite");
      document.body.append(el);
    }
    return el;
  }

  function leave(toast, form) {
    if (toast.classList.contains("leaving")) return;
    if (form) {
      // A redirect answer is not followed: the dismissal is already saved.
      fetch(form.action, { method: "POST", body: new FormData(form), redirect: "manual", credentials: "same-origin", keepalive: true })
        .catch(() => {})
        .finally(() => seen.delete(form.action));
    }
    if (!form && toast.dataset.key) seen.delete(toast.dataset.key);
    toast.style.height = toast.offsetHeight + "px";
    void toast.offsetHeight;
    toast.classList.add("leaving");
    setTimeout(() => {
      const parent = toast.parentNode;
      toast.remove();
      if (parent && !parent.children.length) parent.remove();
    }, LEAVE_MS);
  }

  // The timer is plain JS, not the bar's animation, so it keeps its length when
  // the device asks for reduced motion. Hover or keyboard focus pauses it.
  function countdown(toast, form) {
    // data-change-life (milliseconds) on <body> lets the browser tests hold a
    // pop-up open, or shorten it, without racing a slow machine.
    let left = Number(document.body.dataset.changeLife) || LIFE_MS;
    let started = 0;
    let timer = 0;
    const run = () => {
      started = Date.now();
      timer = setTimeout(() => leave(toast, form), left);
    };
    const pause = () => {
      if (!timer) return;
      clearTimeout(timer);
      timer = 0;
      left = Math.max(left - (Date.now() - started), 800);
    };
    const resume = () => {
      if (!timer && !toast.matches(":hover, :focus-within")) run();
    };
    toast.addEventListener("pointerenter", pause);
    toast.addEventListener("pointerleave", resume);
    toast.addEventListener("focusin", pause);
    toast.addEventListener("focusout", resume);
    run();
  }

  function pop(item) {
    const form = item.tagName === "FORM" ? item : null;
    const key = form ? form.action : (item.querySelector("a") || {}).href;
    if (key) {
      if (seen.has(key)) return;
      seen.add(key);
    }
    const toast = document.createElement("div");
    toast.className = "toast change-toast";
    toast.setAttribute("role", "status");
    const dot = document.createElement("span");
    dot.className = "toast-dot";
    dot.setAttribute("aria-hidden", "true");
    const text = document.createElement("span");
    text.className = "toast-text";
    const msg = item.querySelector("[data-msg]");
    if (msg) text.append(...msg.childNodes);
    const close = document.createElement("button");
    close.type = "button";
    close.className = "toast-close";
    close.setAttribute("aria-label", "Dismiss: " + text.textContent);
    close.innerHTML = "&times;";
    close.addEventListener("click", () => leave(toast, form));
    const bar = document.createElement("span");
    bar.className = "toast-bar";
    bar.setAttribute("aria-hidden", "true");
    toast.append(dot, text, close, bar);
    if (!form && key) toast.dataset.key = key;
    box().append(toast);
    countdown(toast, form);
  }

  function show() {
    document.querySelectorAll("[data-change-notices]").forEach((holder) => {
      const items = Array.from(holder.children);
      // Taken out of the page now, so a page swap cannot show them twice.
      holder.remove();
      items.forEach((item, i) => setTimeout(() => pop(item), i * STAGGER));
    });
  }

  window.addEventListener("DOMContentLoaded", show);
  document.addEventListener("htmx:afterSettle", show);
})();
