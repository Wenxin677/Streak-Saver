// One place for moving between the main tabs: the latest navigation wins, Back
// and Forward swap only #main (the header, tab pill and dialogs stay put), the
// scroll position is kept per history entry, the slide goes the way the tabs
// run, and a skeleton shows only when a page is slow to arrive.
// Everything here is optional: without it the tabs still load, only plainer.
(() => {
  const TABS = ".tabs[data-tabs] a";
  const SKELETON_MS = 150; // a page that arrives sooner never shows a skeleton
  const root = document.documentElement;
  const hasTransition = typeof document.startViewTransition === "function";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");

  let current = 0; // id of the newest navigation; older ones are dropped
  let restoring = null; // AbortController of a Back/Forward fetch
  let requested = null; // link whose htmx request is on its way
  let scrollTo = null; // where the page goes once swapped (null: leave it)
  let shown = null; // section on screen, to tell which way a slide goes
  let skeletonTimer = 0;
  let saveTimer = 0;

  const main = () => document.getElementById("main");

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
    if (restoring) restoring.abort();
    restoring = null;
    if (requested && requested.isConnected) window.htmx.trigger(requested, "htmx:abort");
    requested = null;
    return current;
  }

  function showSkeleton(id) {
    clearTimeout(skeletonTimer);
    skeletonTimer = setTimeout(() => {
      const el = main();
      if (id !== current || !el) return;
      el.classList.add("is-loading");
      el.setAttribute("aria-busy", "true");
    }, SKELETON_MS);
  }

  function hideSkeleton() {
    clearTimeout(skeletonTimer);
    const el = main();
    if (el) {
      el.classList.remove("is-loading");
      el.removeAttribute("aria-busy");
    }
  }

  // Remember where this history entry was scrolled to, so Back returns there.
  function saveScroll() {
    history.replaceState({ ...history.state, htmx: true, y: Math.round(window.scrollY) }, "");
  }
  window.addEventListener(
    "scroll",
    () => {
      clearTimeout(saveTimer);
      saveTimer = setTimeout(saveScroll, 150);
    },
    { passive: true },
  );
  // htmx only restores entries it marked; mark the page this tab opened on.
  saveScroll();

  // Puts a page in place of #main the way htmx does for a tab click.
  function show(html, { id, path, y }) {
    if (id !== current) return;
    restoring = null;
    scrollTo = y || 0;
    if (path) {
      clearTimeout(saveTimer);
      saveScroll();
      history.pushState({ htmx: true, y: 0 }, "", path);
    }
    window.htmx.swap(
      "#main",
      html,
      { swapStyle: "outerHTML", swapDelay: 0, settleDelay: window.htmx.config.defaultSettleDelay, transition: true },
      { select: "#main" },
    );
  }

  // Back and Forward: htmx would swap the whole <body>, which leaves the tab
  // pill and the profile card dead. Only #main is swapped instead.
  document.addEventListener("htmx:historyCacheMiss", (event) => {
    event.preventDefault();
    const id = begin();
    const path = event.detail.path;
    const y = (history.state && history.state.y) || 0;
    const control = new AbortController();
    restoring = control;
    showSkeleton(id);
    fetchPage(path, control.signal)
      .then((html) => {
        if (id !== current) return;
        if (html === null) location.reload(); // signed out or an error: load it plainly
        else show(html, { id, y });
      })
      .catch((error) => {
        if (error.name !== "AbortError" && id === current) location.reload();
      });
  });

  // A tab click answered by htmx (a preloaded one is handled in preload.js).
  document.addEventListener("htmx:beforeRequest", (event) => {
    const config = event.detail.requestConfig;
    if (!event.detail.boosted || !config || config.verb !== "get" || !config.elt.matches(TABS)) return;
    const id = begin();
    config.navId = id;
    requested = config.elt;
    scrollTo = 0;
    showSkeleton(id);
  });

  // A page for an older click must never replace a newer one.
  document.addEventListener("htmx:beforeSwap", (event) => {
    const config = event.detail.requestConfig;
    if (config && config.navId !== undefined && config.navId !== current) event.detail.shouldSwap = false;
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
    requested = null;
    hideSkeleton();
    if (scrollTo !== null) {
      window.scrollTo(0, scrollTo);
      scrollTo = null;
    }
    // Browsers without view transitions still get the page sliding in.
    if (!hasTransition && !reduce.matches) {
      event.target.classList.add("enter");
      event.target.addEventListener("animationend", () => event.target.classList.remove("enter"), { once: true });
    }
  });

  const failed = () => {
    requested = null;
    hideSkeleton();
  };
  document.addEventListener("htmx:responseError", failed);
  document.addEventListener("htmx:sendError", failed);

  window.addEventListener("DOMContentLoaded", () => {
    const el = main();
    shown = el && el.dataset.section;
  });

  window.streakNav = { begin, show, fetchPage, showSkeleton, hideSkeleton, current: () => current };
})();
