// Makes switching the TikTok account instant. Once a page that has account
// buttons is open, the same page for every other account is fetched quietly, one
// at a time, and kept in this tab's memory (never stored). Pressing an account
// button then shows that page at once and lets the real switch finish in the
// background; the server draws such a page with ?as=<account> and changes nothing.
// A page is used once, is dropped after 60 seconds, and all are dropped as soon as
// anything is saved (the switch itself saves nothing the pages show).
//
// The switch requests are sent from here, one at a time (an account button pressed
// again while one is on its way replaces any older waiting one), because the form
// is swapped away the moment its page is shown and htmx could no longer deliver the
// answer or keep the order. The answer is passed on as the nyro:account event.
// Without a fresh page, or if the switch fails, the old way still works:
// account-switch.js fetches the page after the answer, or the page reloads.
// nav.js does the swapping and account-switch.js moves the account into #autoread.
(() => {
  const nav = window.streakNav;
  if (!nav || !nav.showHtml) return; // nav.js did not load: the switch works as before
  const FORM = "form[data-switch-account]";
  const FRESH_MS = 60000; // a page held longer than this is not shown
  const STAGGER_MS = 400; // one background page render at a time, not a burst
  const pages = new Map(); // "account|address" -> { at, generation, html, text }
  let generation = 0;
  let idleTimer = null;
  // The account of the newest press whose answer has not come yet, and whether its
  // page was already shown. Older answers are for an account no longer wanted.
  let latest = null;
  let shownAtOnce = false;
  let inFlight = false; // a switch request is on its way
  let waiting = null; // the newest form pressed while one was on its way
  const SWITCH_TIMEOUT_MS = 10000; // a switch not answered by then reloads the page
  // True from the moment a page is shown before its switch is answered until the
  // answer (or a reload): the page may show an account the server is not on yet.
  let unconfirmed = false;
  let mark = null; // { id, address } of the navigation when the page was shown

  function saveData() {
    return Boolean(navigator.connection && navigator.connection.saveData);
  }

  function forget() {
    generation += 1;
    pages.clear();
  }

  const keyFor = (account, address) => account + "|" + address;

  function urlFor(account) {
    const url = new URL(nav.address(), location.href);
    url.searchParams.set("as", account);
    return url.pathname + url.search;
  }

  function fresh(account) {
    const key = keyFor(account, nav.address());
    const page = pages.get(key);
    if (!page) return null;
    if (page.generation !== generation || performance.now() - page.at > FRESH_MS) {
      pages.delete(key);
      return null;
    }
    return page;
  }

  function prefetch(account) {
    if (fresh(account)) return;
    const key = keyFor(account, nav.address());
    const page = { at: performance.now(), generation, text: null };
    pages.set(key, page);
    page.html = nav
      .fetchPage(urlFor(account))
      .then((html) => {
        // A write came after this began, or the answer is not a page: not kept.
        if (page.generation !== generation || html === null || !/\bid=["']main["']/.test(html)) {
          pages.delete(key);
          return null;
        }
        page.text = html;
        return html;
      })
      .catch(() => {
        pages.delete(key);
        return null;
      });
  }

  // Quietly fetch the page of each other account, once the browser is idle.
  function prefetchAll() {
    clearTimeout(idleTimer);
    if (saveData() || !window.htmx) return;
    const accounts = Array.from(document.querySelectorAll(FORM), (form) => form.dataset.switchAccount);
    const address = nav.address();
    const next = () => {
      const account = accounts.shift();
      if (account === undefined || address !== nav.address()) return;
      prefetch(account);
      idleTimer = setTimeout(next, STAGGER_MS);
    };
    const start = () => { idleTimer = setTimeout(next, STAGGER_MS); };
    if (window.requestIdleCallback) requestIdleCallback(start, { timeout: 2000 });
    else setTimeout(start, 500);
  }
  if (document.readyState === "complete") prefetchAll();
  else window.addEventListener("load", prefetchAll);
  document.addEventListener("htmx:afterSettle", prefetchAll);

  // Any write makes the held pages stale, when it starts and when it ends (like
  // preload.js). The account switch is no such write.
  const isSwitch = (el) => Boolean(el && el.closest && el.closest(FORM));
  const nativeFetch = window.fetch;
  window.fetch = function (input, init) {
    const method = ((init && init.method) || (input instanceof Request ? input.method : "GET")).toUpperCase();
    if (method === "GET" || method === "HEAD") return nativeFetch.apply(this, arguments);
    forget();
    return nativeFetch.apply(this, arguments).finally(forget);
  };
  const writes = (event) => {
    const config = event.detail.requestConfig;
    if (config && config.verb !== "get" && !isSwitch(event.detail.elt)) forget();
  };
  document.addEventListener("htmx:beforeRequest", writes);
  document.addEventListener("htmx:afterRequest", writes);

  // Sends the switch of one form; a newer press waits and replaces an older
  // waiting one, so the last press is the one the server ends on.
  function send(form) {
    if (inFlight) {
      waiting = form;
      return;
    }
    inFlight = true;
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), SWITCH_TIMEOUT_MS);
    let request;
    try {
      const body = new URLSearchParams(new FormData(form));
      body.set("inline", "1");
      request = nativeFetch(form.getAttribute("action"), {
        method: "POST",
        body,
        credentials: "same-origin",
        headers: { "HX-Request": "true" },
        signal: abort.signal,
      });
    } catch (error) {
      request = Promise.reject(error);
    }
    request
      .then((response) => {
        if (!response.ok) throw new Error("the switch was refused");
        const detail = JSON.parse(response.headers.get("HX-Trigger"))["nyro:account"];
        inFlight = false;
        document.dispatchEvent(new CustomEvent("nyro:account", { detail }));
      })
      .catch(() => {
        // The server may not have switched while the page shows the other account.
        waiting = null;
        window.location.reload();
      })
      .finally(() => {
        clearTimeout(timer);
        inFlight = false;
        const next = waiting;
        waiting = null;
        if (next) send(next);
      });
  }

  // While a shown page waits for its switch, nothing in #main may be saved: it
  // would be saved for the account the server is still on.
  function busy() {
    const el = document.getElementById("main");
    if (!el) return;
    if (unconfirmed) el.setAttribute("aria-busy", "true");
    else el.removeAttribute("aria-busy");
  }
  const inMain = (el) => Boolean(el && el.closest && el.closest("#main"));
  document.addEventListener(
    "submit",
    (event) => {
      if (!unconfirmed || isSwitch(event.target) || !inMain(event.target)) return;
      event.preventDefault();
      event.stopPropagation();
    },
    true,
  );
  document.addEventListener("htmx:beforeRequest", (event) => {
    const config = event.detail.requestConfig;
    if (unconfirmed && config && config.verb !== "get" && inMain(event.detail.elt) && !isSwitch(event.detail.elt)) {
      event.preventDefault();
    }
  });
  document.addEventListener("htmx:afterSwap", busy); // after nav.js clears its own progress state
  document.addEventListener("htmx:afterSettle", busy);

  // The press: the page is put in place before the answer.
  document.addEventListener(
    "submit",
    (event) => {
      const form = event.target.closest ? event.target.closest(FORM) : null;
      const sw = window.streakAccountSwitch;
      if (!form || !sw || !window.htmx) return;
      // htmx must not send it too: this script sends it, in order.
      event.preventDefault();
      event.stopPropagation();
      const account = parseInt(form.dataset.switchAccount, 10);
      latest = account;
      shownAtOnce = false;
      try {
        send(form);
      } catch (error) {
        inFlight = false;
        window.location.reload();
        return;
      }
      const page = fresh(String(account));
      if (!page || page.text === null) return; // not here yet: the answer fetches it
      pages.delete(keyFor(String(account), nav.address())); // used once
      const detail = {
        account,
        profile: form.dataset.switchProfile || "",
        linked: form.dataset.switchLinked === "1",
        label: form.dataset.switchLabel || "",
      };
      const shown = nav.showHtml(page.text, () => {
        sw.focusInUse();
        sw.announce(detail.label);
      });
      if (!shown) return;
      if (!sw.apply(detail)) {
        window.location.reload();
        return;
      }
      shownAtOnce = true;
      unconfirmed = true;
      mark = { id: nav.navId(), address: nav.address() };
      busy();
    },
    true,
  );

  // The answer of a switch. True: leave it alone (its page is already shown, or
  // the owner has pressed another account since). False when a navigation began
  // since the page was shown: the caller then fetches the page itself.
  function confirmed(account, detail) {
    if (latest === null) {
      unconfirmed = false;
      busy();
      return false;
    }
    if (account !== latest) return true;
    const done = shownAtOnce;
    const moved = mark !== null && (nav.navId() !== mark.id || nav.address() !== mark.address);
    latest = null;
    shownAtOnce = false;
    unconfirmed = false;
    mark = null;
    busy();
    if (done && !moved && detail) {
      // The page was drawn from the button's data: take the server's word.
      const root = document.getElementById("autoread");
      const sw = window.streakAccountSwitch;
      const profile = typeof detail.profile === "string" ? detail.profile : "";
      if (root && sw && (root.dataset.profile !== profile || (root.dataset.linked === "1") !== Boolean(detail.linked))) {
        sw.apply(detail);
      }
    }
    return done && !moved;
  }

  window.streakAccountCache = { confirmed };
})();
