// Optimistic preloading for the main tabs. The moment the owner shows they are
// about to open a tab (the pointer rests on it, it gets keyboard focus, or a
// finger touches it), its page is fetched in the background. When the click
// comes, the page that is already here is swapped in instead of waiting for the
// server. Everything here is optional: without it the tabs load as before.
//
// Signed-in pages are never stored by the browser (config/middleware.py), so a
// preloaded page lives only in this tab's memory, is used at most once, and is
// thrown away after a few seconds or as soon as anything is saved.
(() => {
  const TABS = ".tabs[data-tabs] a";
  const FRESH_MS = 10000; // a preloaded page older than this is not shown
  const HOVER_MS = 65; // a pointer passing over a tab is not intent yet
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
    // The same headers htmx sends for a tab click, so the server answers alike.
    const html = fetch(url, {
      credentials: "same-origin",
      headers: { "HX-Request": "true", "HX-Boosted": "true", "HX-Target": "main", "HX-Current-URL": location.href },
    })
      // A redirect means the session ended (the login page): let htmx handle it.
      .then((response) => (response.ok && !response.redirected ? response.text() : null))
      .catch(() => null);
    pages.set(url, { at: performance.now(), generation, html });
  }

  document.addEventListener("mouseover", (event) => {
    const link = event.target.closest(TABS);
    if (!link || (event.relatedTarget && link.contains(event.relatedTarget))) return;
    clearTimeout(hoverTimer);
    hoverTimer = setTimeout(() => preload(link), HOVER_MS);
  });
  document.addEventListener("mouseout", (event) => {
    const link = event.target.closest(TABS);
    if (link && !(event.relatedTarget && link.contains(event.relatedTarget))) clearTimeout(hoverTimer);
  });
  document.addEventListener("focusin", (event) => preload(event.target.closest(TABS)));
  document.addEventListener("touchstart", (event) => preload(event.target.closest(TABS)), { passive: true });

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

  // Puts a preloaded page in place the way htmx does for a tab click: new URL
  // in the history (Back refetches, as historyCacheSize is 0), #main swapped,
  // the title taken from the page, the top of #main scrolled into view, and the
  // usual htmx:afterSettle so every page script sets itself up again.
  function show(path, html) {
    // htmx marks the page being left as its own before it pushes; without
    // this, Back to the first page opened would not be restored.
    history.replaceState({ htmx: true }, document.title, location.href);
    history.pushState({ htmx: true }, "", path);
    window.htmx.swap(
      "#main",
      html,
      { swapStyle: "outerHTML", swapDelay: 0, settleDelay: window.htmx.config.defaultSettleDelay, show: "top" },
      { select: "#main" },
    );
  }

  document.addEventListener("htmx:beforeRequest", (event) => {
    const detail = event.detail;
    const config = detail.requestConfig;
    if (!config || config.verb !== "get") {
      forget();
      return;
    }
    if (!detail.boosted || !config.elt || !config.elt.matches(TABS)) return;
    const url = new URL(config.path, location.href).href;
    const page = fresh(url);
    if (!page) return;
    pages.delete(url); // used once
    event.preventDefault(); // htmx sends nothing; the page below is used
    page.html.then((html) => {
      // A write since the preload began, or the preload failed: ask the server
      // the normal way. The entry is gone, so this request is not caught again.
      if (html === null || page.generation !== generation) {
        window.htmx.ajax("GET", config.path, { source: config.elt });
      } else {
        show(config.path, html);
      }
    });
  });
})();
