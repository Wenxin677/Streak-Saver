// One place for moving between the main tabs. A tab click, Back and Forward all
// come through here, so the latest one always wins: an older page can neither
// replace a newer one nor change the address. Only #main is swapped (the bar,
// the tab pill and the profile card stay put), the scroll position is kept per
// history entry, the slide goes the way the tabs run, and a thin progress bar
// shows only when a page is slow to arrive.
//
// Everything here is optional: the tab links are plain links, so without this
// script (or when anything goes wrong) a click loads the page the usual way.
(() => {
  const TABS = ".tabs[data-tabs] a";
  const FILTERS = "#main [data-filter] a"; // the Streaks page's own tabs
  const PROGRESS_MS = 150; // a page that arrives sooner never shows the bar
  const root = document.documentElement;
  const hasTransition = typeof document.startViewTransition === "function";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");

  let current = 0; // id of the newest navigation; older ones are dropped
  let fetching = null; // AbortController of the page being fetched
  let swapping = false; // a swap (and its transition) is under way
  let queued = null; // the newest page that arrived during a swap
  let scrollTo = null; // where the page goes once swapped (null: leave it)
  let settledScroll = null; // the position to hold until the page has settled
  let shown = null; // section on screen, to tell which way a slide goes
  let progressTimer = 0;
  let saveTimer = 0;
  let swapGuard = 0;
  let swapTarget = null; // the #main the current swap put in place
  let swapAfter = null; // called once the current swap has settled
  let targeted = null; // {url, push, y} of the page being fetched or waiting its turn

  const main = () => document.getElementById("main");

  // The first page this tab opens is the dashboard. A refresh, Back and Forward
  // keep whatever page they are on; so does any later visit in the same tab.
  const OPENED = "nav-opened";
  try {
    const type = (performance.getEntriesByType("navigation")[0] || {}).type;
    const first = !sessionStorage.getItem(OPENED);
    sessionStorage.setItem(OPENED, "1");
    const home = document.querySelector(".brand");
    const homePath = home && new URL(home.href, location.href).pathname;
    const onTab = Array.from(document.querySelectorAll(TABS)).some((a) => new URL(a.href, location.href).pathname === location.pathname);
    if (first && type === "navigate" && homePath && onTab && location.pathname !== homePath) {
      location.replace(homePath);
    }
  } catch (error) {
    // storage blocked: the page stays where it was opened
  }

  // The server answers a tab request with the whole page; the same headers
  // htmx sends for a tab click are used so it answers alike.
  function fetchPage(url, signal) {
    return fetch(url, {
      credentials: "same-origin",
      signal,
      headers: { "HX-Request": "true", "HX-Boosted": "true", "HX-Target": "main", "HX-Current-URL": location.href },
    }).then((response) => (response.ok && !response.redirected ? response.text() : null));
  }

  // A new navigation replaces any other one still on its way.
  function begin() {
    current += 1;
    if (fetching) fetching.abort();
    fetching = null;
    queued = null;
    return current;
  }

  function showProgress(id) {
    clearTimeout(progressTimer);
    progressTimer = setTimeout(() => {
      const el = main();
      if (id !== current || !el) return;
      root.classList.add("is-navigating");
      el.setAttribute("aria-busy", "true");
    }, PROGRESS_MS);
  }

  function hideProgress() {
    clearTimeout(progressTimer);
    root.classList.remove("is-navigating");
    const el = main();
    if (el) el.removeAttribute("aria-busy");
  }

  // Remember where each page was scrolled to, so Back returns there. This is
  // kept here and not in history.state: htmx rewrites that state on Back.
  const scrolls = new Map(); // path + query -> scrollY
  const here = () => location.pathname + location.search;
  window.addEventListener(
    "scroll",
    () => {
      clearTimeout(saveTimer);
      const path = here(); // the page that was scrolled, not the one shown 150 ms later
      const y = Math.round(window.scrollY);
      saveTimer = setTimeout(() => scrolls.set(path, y), 150);
    },
    { passive: true },
  );
  // htmx only restores history entries it marked; mark the page this tab opened on.
  history.replaceState({ ...history.state, htmx: true }, "");

  // The browser's own scroll restoration would move the page again after this
  // script put it back (to a position cut short by the page still growing), so
  // positions are restored here. A reload, or Back from another document, still
  // returns to where the page was: the position is kept for the tab's session.
  history.scrollRestoration = "manual";
  const KEY = "nav-scroll";
  window.addEventListener("pagehide", () => {
    try {
      sessionStorage.setItem(KEY, JSON.stringify({ path: here(), y: Math.round(window.scrollY) }));
    } catch (error) {
      // storage blocked: the page opens at the top, as for a new visit
    }
  });
  window.addEventListener("load", () => {
    const type = (performance.getEntriesByType("navigation")[0] || {}).type;
    if (type !== "reload" && type !== "back_forward") return;
    try {
      const saved = JSON.parse(sessionStorage.getItem(KEY));
      if (saved && saved.path === here() && saved.y > 0) requestAnimationFrame(() => window.scrollTo({ top: saved.y, behavior: "instant" }));
    } catch (error) {
      // nothing saved, or storage blocked
    }
  });

  // Puts a page in place of #main. One swap at a time: htmx picks its target
  // when the swap starts, so a second swap begun during a view transition would
  // land in the page already on its way out. The newest page waits its turn.
  function show(html, { id, path, y, after }) {
    if (id !== current) return;
    if (swapping) {
      queued = { html, opts: { id, path, y, after } };
      return;
    }
    targeted = null;
    swapAfter = after || null;
    swapping = true;
    clearTimeout(swapGuard);
    swapGuard = setTimeout(() => {
      // Never stay stuck if a swap never settles; a late settle is then ignored.
      scrollTo = null;
      settledScroll = null;
      swapTarget = null;
      done();
    }, 2000);
    scrollTo = y || 0;
    if (path) {
      clearTimeout(saveTimer);
      scrolls.set(here(), Math.round(window.scrollY)); // the page being left
      history.pushState({ htmx: true }, "", path);
    }
    swapMain(html);
  }

  function done() {
    clearTimeout(swapGuard);
    swapping = false;
    const after = swapAfter;
    swapAfter = null;
    if (after) after();
    if (queued) {
      const next = queued;
      queued = null;
      show(next.html, next.opts);
    }
  }

  function fail(url, why, push) {
    console.warn("nav: loading the page plainly:", why);
    targeted = null;
    hideProgress();
    // Signed out, an error, or no network: load it plainly. A Back or Forward
    // step already moved the address, so it reloads instead of adding an entry.
    if (push) location.assign(url);
    else location.reload();
  }

  // Fetches a page (the preloaded one when there is one) and shows it.
  function go(url, { push, y, fresh, after }) {
    const id = begin();
    const control = new AbortController();
    fetching = control;
    targeted = { url, push, y };
    showProgress(id);
    // A page asked for again (fresh) is never the one fetched ahead of time: the server may show something else now.
    const preloaded = push && !fresh && window.streakNav.takePreloaded ? window.streakNav.takePreloaded(url) : null;
    // One retry: a connection dropped mid-burst is not worth a full reload.
    const fetchTwice = () =>
      fetchPage(url, control.signal).catch((error) => {
        if (error.name === "AbortError") throw error;
        return fetchPage(url, control.signal);
      });
    (preloaded ? preloaded.then((html) => (html === null ? fetchTwice() : html)) : fetchTwice())
      .then((html) => {
        if (id !== current) return;
        fetching = null;
        if (html === null) fail(url, "the server did not return a page", push);
        else if (!/\bid=["']main["']/.test(html)) fail(url, "the answer is not a page of this app", push);
        else show(html, { id, path: push ? url : null, y, after });
      })
      .catch((error) => {
        if (error.name !== "AbortError" && id === current) fail(url, error.message, push);
      });
  }

  // A tab click: the same address and the same page go through here too.
  document.addEventListener("click", (event) => {
    const link = event.target.closest(TABS + ", " + FILTERS);
    if (!link || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if ((link.target && link.target !== "_self") || link.hasAttribute("download")) return;
    const url = new URL(link.href, location.href);
    if (url.origin !== location.origin) return;
    event.preventDefault();
    const path = url.pathname + url.search;
    if (link.matches(FILTERS)) {
      // The pressed filter lights up at once; the list follows.
      link.parentNode.querySelectorAll("a").forEach((a) => a.removeAttribute("aria-current"));
      link.setAttribute("aria-current", "page");
    }
    go(path, { push: path !== location.pathname + location.search, y: 0 });
  });

  // Back and Forward: htmx would swap the whole <body>, which leaves the tab
  // pill and the profile card dead. Only #main is swapped instead.
  document.addEventListener("htmx:historyCacheMiss", (event) => {
    event.preventDefault();
    go(event.detail.path, { push: false, y: scrolls.get(event.detail.path) || 0 });
  });

  // Runs inside the swap, so the slide direction and the scroll are in place
  // before the new page is first drawn.
  document.addEventListener("htmx:afterSwap", (event) => {
    if (event.target.id !== "main") return;
    const section = event.target.dataset.section;
    const order = Array.from(document.querySelectorAll(TABS)).map((a) => a.dataset.section);
    const from = order.indexOf(shown);
    const to = order.indexOf(section);
    if (from < 0 || to < 0 || from === to) delete root.dataset.dir;
    else root.dataset.dir = to > from ? "fwd" : "back";
    shown = section;
    swapTarget = event.target;
    hideProgress();
    if (scrollTo !== null) {
      window.scrollTo({ top: scrollTo, behavior: "instant" }); // not the page's smooth scroll
      settledScroll = scrollTo;
      scrollTo = null;
    }
    // Browsers without view transitions still get the page sliding in.
    if (!hasTransition && !reduce.matches) {
      event.target.classList.add("enter");
      event.target.addEventListener("animationend", () => event.target.classList.remove("enter"), { once: true });
    }
  });

  // The page may still grow after the swap (scripts fill it in), and a scroll
  // position beyond its height was cut short: set it again once it has settled.
  document.addEventListener("htmx:afterSettle", (event) => {
    if (event.target !== swapTarget) return; // a late settle of a swap given up on
    swapTarget = null;
    if (settledScroll !== null) {
      const y = settledScroll;
      settledScroll = null;
      if (y > 0 && Math.abs(window.scrollY - y) > 1) window.scrollTo({ top: y, behavior: "instant" });
    }
    done();
  });

  // A click that comes while the page is still sliding starts a new transition
  // and the browser rejects the old one. That is expected, not an error.
  window.addEventListener("unhandledrejection", (event) => {
    const reason = event.reason;
    if (reason && reason.name === "AbortError" && /transition/i.test(reason.message)) event.preventDefault();
  });

  window.addEventListener("DOMContentLoaded", () => {
    const el = main();
    shown = el && el.dataset.section;
  });

  // Puts a page in place of #main without touching the address or the scroll
  // (the account switch re-shows the page it is on).
  function swapMain(html) {
    window.htmx.swap(
      "#main",
      html,
      { swapStyle: "outerHTML", swapDelay: 0, settleDelay: window.htmx.config.defaultSettleDelay, transition: true },
      { select: "#main" },
    );
  }

  // The server now shows something else for the same address (the account was
  // switched): fetch the page again and swap it in, as a tab click would, so a tab
  // click still on its way is not lost and an older page can never land over it.
  // `after` is called once the new page has settled.
  function refresh(after) {
    const next = targeted || { url: here(), push: false, y: Math.round(window.scrollY) };
    go(next.url, { push: next.push, y: next.y, fresh: true, after });
  }

  // Shows a page already in hand in place of #main, as a tab click would, but
  // without touching the address and keeping the scroll (the account switch uses
  // the page it fetched ahead of time). It goes through the same one-swap-at-a-time
  // queue, so the newest page wins. False when a tab navigation is still on its way:
  // that one decides what is shown, so the caller does the usual refresh instead.
  function showHtml(html, after) {
    if (targeted || !/\bid=["']main["']/.test(html)) return false;
    show(html, { id: begin(), path: null, y: Math.round(window.scrollY), after });
    return true;
  }

  window.streakNav = { fetchPage, swapMain, refresh, showHtml, address: here, navId: () => current };
})();
