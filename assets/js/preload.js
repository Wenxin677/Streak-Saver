// Optimistic preloading for the main tabs. Once a page is open the other tabs
// are fetched quietly, one at a time. Also, the moment the owner shows they are
// about to open a tab (the pointer rests on it, it gets keyboard focus, or a
// finger touches it), its page is fetched in the background. When the click
// comes, the page that is already here is swapped in instead of waiting for the
// server. Everything here is optional: without it the tabs load as before.
// nav.js (loaded first) does the swapping; this only supplies the page.
//
// Signed-in pages are never stored by the browser (config/middleware.py), so a
// preloaded page lives only in this tab's memory, is used at most once, and is
// thrown away after 20 seconds or as soon as anything is saved.
(() => {
  if (!window.streakNav) return; // nav.js did not load: the tabs are plain links
  const TABS = ".tabs[data-tabs] a";
  // Fetched when the owner reaches for them, not ahead of time: the tabs and the
  // Streaks page's filters.
  const LINKS = TABS + ", #main [data-filter] a";
  const FRESH_MS = 20000; // a preloaded page older than this is not shown
  const STAGGER_MS = 400; // one background page render at a time, not a burst
  const HOVER_MS = 20; // just enough to skip a pointer sweeping past a tab
  const pages = new Map(); // url -> { at, generation, html: Promise<string|null> }
  let generation = 0;
  let hoverTimer = null;

  function saveData() {
    return Boolean(navigator.connection && navigator.connection.saveData);
  }

  // Something may have changed on the server: no preloaded page may be shown.
  function forget() {
    generation += 1;
    pages.clear();
  }

  function fresh(url) {
    const page = pages.get(url);
    if (!page) return null;
    if (page.generation !== generation || performance.now() - page.at > FRESH_MS) {
      pages.delete(url);
      return null;
    }
    return page;
  }

  function preload(link) {
    if (!link || saveData() || link.getAttribute("aria-current") === "page") return;
    const url = link.href;
    if (new URL(url).origin !== location.origin || fresh(url)) return;
    // A redirect means the session ended (the login page): let htmx handle it.
    const html = window.streakNav.fetchPage(url).catch(() => null);
    pages.set(url, { at: performance.now(), generation, html });
  }

  // When a page opens, quietly fetch the other tabs one by one, once the
  // browser is idle, so most clicks find their page already here.
  let idleTimer = null;
  function preloadAll() {
    clearTimeout(idleTimer);
    if (saveData()) return;
    const links = Array.from(document.querySelectorAll(TABS));
    const next = () => {
      const link = links.shift();
      if (!link) return;
      preload(link);
      idleTimer = setTimeout(next, STAGGER_MS);
    };
    const start = () => { idleTimer = setTimeout(next, STAGGER_MS); };
    if (window.requestIdleCallback) requestIdleCallback(start, { timeout: 2000 });
    else setTimeout(start, 500);
  }
  if (document.readyState === "complete") preloadAll();
  else window.addEventListener("load", preloadAll);
  document.addEventListener("htmx:afterSettle", preloadAll);

  document.addEventListener("mouseover", (event) => {
    const link = event.target.closest(LINKS);
    if (!link || (event.relatedTarget && link.contains(event.relatedTarget))) return;
    clearTimeout(hoverTimer);
    hoverTimer = setTimeout(() => preload(link), HOVER_MS);
  });
  document.addEventListener("mouseout", (event) => {
    const link = event.target.closest(LINKS);
    if (link && !(event.relatedTarget && link.contains(event.relatedTarget))) clearTimeout(hoverTimer);
  });
  document.addEventListener("focusin", (event) => preload(event.target.closest(LINKS)));
  // The press comes before the click: start at once, never wait for the hover.
  document.addEventListener("pointerdown", (event) => preload(event.target.closest(LINKS)));
  document.addEventListener("touchstart", (event) => preload(event.target.closest(LINKS)), { passive: true });

  // Any write (send results, chat import, remove, settings) makes the preloaded
  // pages stale, both when it starts and when it ends: a preload that began in
  // between could hold the old figures.
  const nativeFetch = window.fetch;
  window.fetch = function (input, init) {
    const method = ((init && init.method) || (input instanceof Request ? input.method : "GET")).toUpperCase();
    if (method === "GET" || method === "HEAD") return nativeFetch.apply(this, arguments);
    forget();
    return nativeFetch.apply(this, arguments).finally(forget);
  };
  document.addEventListener("htmx:afterRequest", (event) => {
    if (event.detail.requestConfig && event.detail.requestConfig.verb !== "get") forget();
  });

  document.addEventListener("htmx:beforeRequest", (event) => {
    const config = event.detail.requestConfig;
    if (!config || config.verb !== "get") forget();
  });

  // nav.js asks for the page of a clicked tab. A preloaded one is handed over
  // once; it resolves to null when it failed or a write came after it began,
  // and nav.js then asks the server the normal way.
  window.streakNav.takePreloaded = (path) => {
    const url = new URL(path, location.href).href;
    const page = fresh(url);
    if (!page) return null;
    pages.delete(url); // used once
    return page.html.then((html) => (page.generation === generation ? html : null));
  };
})();
