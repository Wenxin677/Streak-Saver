// Keeps the helper's hidden TikTok window ready while this site is open and in
// front. It only sends heartbeats: the helper owns the idle clock and closes the
// window about 10 minutes after the last one. It runs only when the account is
// linked, this browser is paired with the helper, the Settings switch is not off,
// and the helper said it can keep a window (can_warm). A 404 or 403 on /warm stops
// it for this page; network errors are silent. Nothing here ever throws.
(function () {
  "use strict";
  var root = document.getElementById("autoread");
  if (!root) return;
  // The account on screen can change without a reload (account-switch.js), so the
  // linked state, the profile and the account list are read when they are used. A
  // page that opened on an account that is not linked starts here once a switch
  // makes it linked.

  var TOKEN = "laptopHelperToken";
  var SWITCH = "nyroWarm";
  var EVERY = 30 * 1000; // a heartbeat while the owner looks at the site
  var GAP = 10 * 1000; // at most one extra heartbeat per 10 seconds (return to the tab)
  var MODE = "nyroPowerMode"; // auto (default), full or min; set in Settings
  var ALL = "nyroWarmAllOnBattery"; // on or off (default); set in Settings
  var LOW = 0.2; // the 20% line the helper uses
  var MAX_ACCOUNTS = 5; // the most accounts the helper takes
  var PROBLEMS = {
    signin: "TikTok wants you to sign in again. Use that account, then press Read chats on Settings.",
    check: "TikTok did not show the chats. Open that account and check TikTok.",
  };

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

  // The linked accounts the site wrote into the page: [{profile, label}], or [].
  function listed() {
    try {
      var node = document.getElementById("nyro-accounts");
      var data = node ? JSON.parse(node.textContent) : [];
      if (!Array.isArray(data)) return [];
      return data.filter(function (a) { return a && typeof a.profile === "string"; });
    } catch (e) { return []; }
  }

  // Profile keys of the accounts to keep ready: the one in use first, no repeats, at most 5.
  function accounts() {
    var keys = [root.dataset.profile || ""];
    listed().forEach(function (a) {
      if (keys.length < MAX_ACCOUNTS && keys.indexOf(a.profile) < 0) keys.push(a.profile);
    });
    return keys;
  }

  function allOnBattery() {
    return get(ALL) === "on";
  }

  function labelOf(key) {
    var found = listed().filter(function (a) { return a.profile === key; })[0];
    return found && typeof found.label === "string" && found.label ? found.label : "that account";
  }

  var told = Object.create(null); // profiles already toasted on this page
  var lastSeq = Object.create(null); // per profile: the highest list-change number seen

  // A rise in an account's list-change number means its warm window saw the top of
  // the chat list change; only the account on screen starts a quiet quick read.
  function watch(item) {
    var seq = item.seq;
    if (typeof seq !== "number" || Math.floor(seq) !== seq || !isFinite(seq)) return;
    var before = lastSeq[item.profile];
    lastSeq[item.profile] = seq;
    // The first answer is the baseline; a drop (the window reopened, numbers restart) re-bases.
    if (before === undefined || seq <= before) return;
    var mine = root.dataset.profile || "";
    if (!mine || item.profile !== mine || typeof window.nyroReadNow !== "function") return;
    var started = window.nyroReadNow({ quiet: true });
    if (started && typeof started.then === "function") started.then(function () {}, function () { /* silent */ });
  }

  // One toast per account per page load, for a window the helper could not keep.
  function report(answer) {
    try {
      var list = answer && Array.isArray(answer.warm) ? answer.warm : [];
      list.forEach(function (item) {
        if (!item || typeof item.profile !== "string") return;
        try { watch(item); } catch (e) { /* never throws */ }
        if (told[item.profile]) return;
        var text = PROBLEMS[item.problem];
        if (!text || typeof window.showToast !== "function") return;
        told[item.profile] = true;
        window.showToast("Nyro could not keep " + labelOf(item.profile) + " ready: " + text, true);
      });
    } catch (e) { /* never throws */ }
  }

  function enabled() {
    return !stopped && allowed && root.dataset.linked === "1" && !!get(TOKEN) && get(SWITCH) !== "off";
  }

  function onScreen() {
    try {
      return document.visibilityState === "visible" && document.hasFocus();
    } catch (e) { return false; }
  }

  // The battery, fetched once. Only reported; the helper decides what it means.
  var battery = null; // a promise of the BatteryManager, or of null
  var lastLow = null; // was the level below 20% at the last reading

  function manager() {
    if (battery) return battery;
    try {
      if (typeof navigator.getBattery !== "function") {
        battery = Promise.resolve(null);
        return battery;
      }
      battery = Promise.resolve(navigator.getBattery()).then(function (m) {
        if (!m) return null;
        try {
          m.addEventListener("chargingchange", soon);
          m.addEventListener("levelchange", function () {
            var low = typeof m.level === "number" && m.level < LOW;
            if (lastLow !== null && low !== lastLow) soon();
            lastLow = low;
          });
          lastLow = typeof m.level === "number" && m.level < LOW;
        } catch (e) { /* no events; the 30 second beat still reports */ }
        return m;
      }).catch(function () { return null; });
    } catch (e) {
      battery = Promise.resolve(null);
    }
    return battery;
  }

  // {charging, level} or null; null when unreadable or slower than 2 seconds.
  function readPower() {
    return new Promise(function (resolve) {
      var done = false;
      function finish(value) {
        if (done) return;
        done = true;
        clearTimeout(limit);
        resolve(value);
      }
      var limit = setTimeout(function () { finish(null); }, 2000);
      try {
        manager().then(function (m) {
          try {
            if (!m) { finish(null); return; }
            var level = m.level;
            finish({
              charging: typeof m.charging === "boolean" ? m.charging : null,
              level: typeof level === "number" && isFinite(level) && level >= 0 && level <= 1 ? level : null,
            });
          } catch (e) { finish(null); }
        }, function () { finish(null); });
      } catch (e) { finish(null); }
    });
  }

  function mode() {
    var m = get(MODE);
    return m === "full" || m === "min" ? m : "auto";
  }

  function beat() {
    try {
      if (!enabled() || !onScreen()) return;
      lastBeat = Date.now();
      readPower().then(function (power) {
        var body = profile();
        body.power = power;
        body.mode = mode();
        body.accounts = accounts();
        body.all_on_battery = allOnBattery();
        return call("/warm", body);
      }).then(function (r) {
        if (r.status === 404 || r.status === 403) { stopped = true; return null; }
        if (r.status !== 200 || typeof r.json !== "function") return null;
        return r.json();
      }).then(report).catch(function () { /* the helper is not running; stay quiet */ });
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
    manager();
    beat();
    timer = setInterval(beat, EVERY);
  }

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") soon();
  });
  window.addEventListener("focus", soon);
  window.addEventListener("nyro:power", soon);
  window.addEventListener("nyro:warm", function (event) {
    try {
      if (event.detail && event.detail.on) { soon(); return; }
      if (!allowed || stopped || !get(TOKEN)) return;
      call("/warm/close", {}).then(function () {}, function () { /* silent */ });
    } catch (e) { /* never throws */ }
  });

  var started = false;
  function init() {
    if (started || root.dataset.linked !== "1") return;
    started = true;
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
  }
  window.addEventListener("nyro:account-changed", init);
  init();
})();
