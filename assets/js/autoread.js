// Reads the TikTok chat list by itself when the site is opened, so nobody has to
// press Connect each time. It only runs when the laptop helper is already paired
// with this browser (the token Connect saved), the account was connected before,
// the switch on Settings is not off, and the last read is older than 30 minutes.
// A site cannot look into another tab, so the helper's own TikTok window does the
// reading; nothing here ever starts the Allow prompt or a first sign-in.
// The same helper check also warns, on any page but Settings, when the helper on
// this laptop is older than the one the site hands out, so nobody has to open
// Settings to find out. The warning shows once per tab, whatever the 30 minute
// clock or the Settings switch say.
// Everything is written with textContent; nothing from the helper becomes HTML.
(function () {
  "use strict";
  var root = document.getElementById("autoread");
  if (!root || root.dataset.linked !== "1") return;
  // Settings has its own Connect button and status line; leave it to that.
  if (document.getElementById("helper-connect")) return;

  var TOKEN = "laptopHelperToken";
  var OFF = "autoReadChats";
  var EVERY = 30 * 60 * 1000;
  var base = root.dataset.url;
  var ACCOUNT = parseInt(root.dataset.account, 10) || 0; // the TikTok account this page shows
  var PROFILE = root.dataset.profile || ""; // its browser folder on the laptop
  var LAST = "autoReadAt" + ACCOUNT; // each account has its own 30 minute clock
  var WANT = parseInt(root.dataset.version, 10) || 0; // the helper version the site hands out
  var NOTICE = "helperUpdateNoticed"; // sessionStorage: warned already in this tab

  function get(key) {
    try { return window.localStorage.getItem(key) || ""; } catch (e) { return ""; }
  }
  function put(key, value) {
    try { window.localStorage.setItem(key, value); } catch (e) { /* works without storage */ }
  }

  var token = get(TOKEN);
  if (!token) return;
  var due = get(OFF) !== "off" && Date.now() - Number(get(LAST) || 0) >= EVERY;

  function call(method, path, body, seconds) {
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, (seconds || 4) * 1000);
    var options = { method: method, signal: controller.signal, headers: { Authorization: "Bearer " + token } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(base + path, options)
      .then(function (r) {
        return r.text().then(function (text) {
          var data = null;
          try { data = text ? JSON.parse(text) : null; } catch (e) { /* not JSON */ }
          return { status: r.status, data: data };
        });
      })
      .finally(function () { clearTimeout(stop); });
  }

  function toast(text, bad, link, seconds) {
    var box = document.createElement("div");
    box.className = "toasts";
    box.setAttribute("aria-live", "polite");
    var item = document.createElement("div");
    item.className = "toast" + (bad ? " toast-error" : "");
    item.setAttribute("role", bad ? "alert" : "status");
    var dot = document.createElement("span");
    dot.className = "toast-dot";
    var label = document.createElement("span");
    label.className = "toast-text";
    label.textContent = text;
    item.appendChild(dot);
    item.appendChild(label);
    if (link && link.href) {
      var a = document.createElement("a");
      a.href = link.href;
      a.className = "toast-link";
      a.textContent = link.text;
      item.appendChild(a);
    }
    box.appendChild(item);
    document.body.appendChild(box);
    setTimeout(function () { box.remove(); }, (seconds || 6) * 1000);
  }

  // The helper is older than the site expects: say so once per tab.
  function warnOutdated(version) {
    if (!WANT || version >= WANT) return;
    try {
      if (window.sessionStorage.getItem(NOTICE)) return;
      window.sessionStorage.setItem(NOTICE, "1");
    } catch (e) { /* no storage: warn on every page load */ }
    toast(
      "Nyro on your laptop needs an update. Open Settings, press Check Nyro, then Update.",
      true,
      { href: root.dataset.settings, text: "Open Settings" },
      15
    );
  }

  // The page the owner is on shows the new chats without a reload.
  function refreshPage() {
    var path = window.location.pathname;
    if ((path === "/" || path === "/inbox/") && window.htmx) {
      window.htmx.ajax("GET", path + window.location.search, { target: "#main", select: "#main", swap: "innerHTML" });
    }
  }

  function save(chats) {
    return fetch(root.dataset.import, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": root.dataset.csrf },
      body: JSON.stringify({ account: ACCOUNT, chats: chats })
    }).then(function (r) {
      if (!r.ok) return;
      put(LAST, String(Date.now()));
      return r.json().then(function (d) { return d; }, function () { return null; }).then(function (d) {
        var n = d && d.new;
        toast(n ? n + " new TikTok chat" + (n === 1 ? "" : "s") + " found. Open Streaks to pick which have a streak." : "Your TikTok chats were refreshed.");
        refreshPage();
      });
    });
  }

  var deadline = Date.now() + 4 * 60 * 1000;
  function poll() {
    setTimeout(function () {
      call("GET", "/scan").then(function (res) {
        var d = res.data;
        if (res.status !== 200 || !d) return;
        if (d.running && d.phase === "login") {
          // Signed out of TikTok: do not leave a window waiting; say what to do.
          call("POST", "/stop").catch(function () { /* nothing to undo */ });
          toast("TikTok needs you to sign in again. Press Read chats on Settings.", true);
          return;
        }
        if (d.running) { if (Date.now() < deadline) poll(); return; }
        if (d.chats && d.chats.length) save(d.chats);
      }, function () { /* the helper went away; try again on the next visit */ });
    }, 2000);
  }

  call("GET", "/status").then(function (res) {
    var s = res.data;
    if (res.status !== 200 || !s) return;
    warnOutdated(s.version || 0); // a helper without a version is the oldest
    if (!due || s.running || s.scanning || !s.can_scan) return;
    // A helper older than version 4 would read the first account's chats.
    if (PROFILE && (s.version || 0) < 4) return;
    // Off the screen: nothing pops up while the chats are read (older helpers
    // ignore the flag and show the window as before).
    var body = { background: true };
    if (PROFILE) body.profile = PROFILE;
    return call("POST", "/scan", body).then(function (started) {
      if (started.status === 202) poll();
    });
  }, function () { /* the helper is not running; stay quiet */ });
})();
