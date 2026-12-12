// Keeps the helper's hidden TikTok window ready while this site is open and in
// front. It only sends heartbeats: the helper owns the idle clock and closes the
// window about 10 minutes after the last one. It runs only when the account is
// linked, this browser is paired with the helper, the Settings switch is not off,
// and the helper said it can keep a window (can_warm). A 404 or 403 on /warm stops
// it for this page; network errors are silent. Nothing here ever throws.
(function () {
  "use strict";
  var root = document.getElementById("autoread");
  if (!root || root.dataset.linked !== "1") return;

  var TOKEN = "laptopHelperToken";
  var SWITCH = "nyroWarm";
  var EVERY = 30 * 1000; // a heartbeat while the owner looks at the site
  var GAP = 10 * 1000; // at most one extra heartbeat per 10 seconds (return to the tab)

  var allowed = false; // the first /status said can_warm
  var stopped = false; // /warm answered 404 or 403
  var lastBeat = 0;
  var timer = null;

  function get(key) {
    try { return window.localStorage.getItem(key) || ""; } catch (e) { return ""; }
  }

  function call(path, body) {
    var token = get(TOKEN);
    if (!token) return Promise.reject(new Error("not connected"));
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, 4000);
    var options = { method: path === "/status" ? "GET" : "POST", signal: controller.signal, headers: { Authorization: "Bearer " + token } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(root.dataset.url + path, options).finally(function () { clearTimeout(stop); });
  }

  function profile() {
    var p = root.dataset.profile || "";
    return p ? { profile: p } : {};
  }

  function enabled() {
    return !stopped && allowed && root.dataset.linked === "1" && !!get(TOKEN) && get(SWITCH) !== "off";
  }

  function onScreen() {
    try {
      return document.visibilityState === "visible" && document.hasFocus();
    } catch (e) { return false; }
  }

  function beat() {
    try {
      if (!enabled() || !onScreen()) return;
      lastBeat = Date.now();
      call("/warm", profile()).then(function (r) {
        if (r.status === 404 || r.status === 403) stopped = true;
      }, function () { /* the helper is not running; stay quiet */ });
    } catch (e) { /* never throws */ }
  }

  // At once when the owner comes back, but not more than one per 10 seconds.
  function soon() {
    try {
      if (Date.now() - lastBeat < GAP) return;
      beat();
    } catch (e) { /* never throws */ }
  }

  function begin() {
    if (timer !== null) return;
    beat();
    timer = setInterval(beat, EVERY);
  }

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") soon();
  });
  window.addEventListener("focus", soon);
  window.addEventListener("nyro:warm", function (event) {
    try {
      if (event.detail && event.detail.on) { soon(); return; }
      if (!allowed || stopped || !get(TOKEN)) return;
      call("/warm/close", profile()).then(function () {}, function () { /* silent */ });
    } catch (e) { /* never throws */ }
  });

  try {
    if (!get(TOKEN)) return;
    call("/status").then(function (r) {
      if (r.status !== 200) return null;
      return r.json();
    }).then(function (s) {
      if (!s || s.can_warm !== true) return;
      allowed = true;
      begin();
    }).catch(function () { /* stay quiet */ });
  } catch (e) { /* never throws */ }
})();
