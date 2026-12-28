// Buttons that wait for the server say so at once, and only say "saved" when it
// is. A form with data-busy posts as usual, its button reading e.g. "Adding…".
// The All chats Save is sent in the background instead, so a refusal keeps the
// ticks on screen to try again. Without this script both post as usual.
(() => {
  const TIMEOUT_MS = 30000;
  const KEEPALIVE_MAX = 60000; // browsers refuse a larger body with keepalive
  const held = new Map(); // form -> what its button showed before

  function hold(form, button, label) {
    held.set(form, { button, shown: Array.from(button.childNodes) });
    button.textContent = label;
    button.setAttribute("aria-disabled", "true");
    form.setAttribute("aria-busy", "true");
  }

  function release(form) {
    const was = held.get(form);
    if (!was) return;
    held.delete(form);
    was.button.replaceChildren(...was.shown);
    was.button.removeAttribute("aria-disabled");
    form.removeAttribute("aria-busy");
  }

  function save(form, button) {
    const body = new URLSearchParams(new FormData(form));
    body.set("account", form.dataset.account);
    hold(form, button, "Saving…");
    form.inert = true; // a tick changed now would be lost by the redraw
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), TIMEOUT_MS);
    window
      .fetch(form.getAttribute("action"), {
        method: "POST",
        body,
        credentials: "same-origin",
        headers: { "X-Background": "1" },
        redirect: "manual", // a login page is a failure, not a save
        keepalive: body.toString().length < KEEPALIVE_MAX,
        signal: abort.signal,
      })
      .then((response) => {
        if (response.status === 204) {
          window.showToast("Streaks saved.");
          // The list is re-sorted and recounted; keep the button until it is here.
          if (form.isConnected && window.streakNav) window.streakNav.refresh();
          else restore();
          return null;
        }
        if (response.status !== 400) throw response.status;
        return response.json().then((data) => fail(data.error));
      })
      .catch(() => fail())
      .finally(() => clearTimeout(timer));

    function restore() {
      form.inert = false;
      release(form);
    }
    function fail(reason) {
      restore();
      window.showToast(reason || "Could not save your streaks. Please try again.", true);
      if (button.isConnected) button.focus({ preventScroll: true });
    }
  }

  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (event.defaultPrevented || !form.matches("[data-busy], [data-picker]")) return;
    const button = event.submitter || form.querySelector('[type="submit"]');
    if (held.has(form)) {
      event.preventDefault(); // already on its way
    } else if (form.matches("[data-picker]")) {
      if (!window.showToast || !window.fetch) return;
      event.preventDefault();
      save(form, button);
    } else {
      hold(form, button, form.dataset.busy);
    }
  });
  // Back to a page the browser kept: its buttons work again.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) Array.from(held.keys()).forEach(release);
  });
})();
