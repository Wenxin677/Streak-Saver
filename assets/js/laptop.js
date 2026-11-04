// Settings page: talks to the laptop helper (laptop/helper.py) on 127.0.0.1.
// Everything is written with textContent; nothing from the helper becomes HTML.
(function () {
  "use strict";
  var box = document.getElementById("helper");
  if (!box) return;

  var KEY = "laptopHelperToken";
  var base = box.dataset.url;
  var input = document.getElementById("helper-token");
  var out = document.getElementById("helper-status");
  var runBtn = document.getElementById("helper-run");
  var testBtn = document.getElementById("helper-test");
  var stopBtn = document.getElementById("helper-stop");
  var quitBtn = document.getElementById("helper-quit");
  var forgetBtn = document.getElementById("helper-forget");
  var connectBtn = document.getElementById("helper-connect");
  var setupBox = document.getElementById("helper-setup");
  var timer = null;

  function load() {
    try { return window.localStorage.getItem(KEY) || ""; } catch (e) { return ""; }
  }
  function save(value) {
    try {
      if (value) window.localStorage.setItem(KEY, value);
      else window.localStorage.removeItem(KEY);
    } catch (e) { /* the page works without storage */ }
  }

  // show("text", state) or show([text, {code: "command"}, text], state)
  function show(parts, state) {
    out.textContent = "";
    out.dataset.state = state || "";
    [].concat(parts).forEach(function (part) {
      if (typeof part === "string") {
        out.appendChild(document.createTextNode(part));
      } else {
        var code = document.createElement("code");
        code.textContent = part.code;
        out.appendChild(code);
      }
    });
  }

  // Stop stays enabled: pressing it with nothing running is harmless.
  function busy(on) {
    runBtn.disabled = on;
    testBtn.disabled = on;
    connectBtn.disabled = on;
  }

  function call(method, path, body, noToken, seconds) {
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, (seconds || 6) * 1000);
    var options = { method: method, signal: controller.signal, headers: {} };
    if (!noToken) options.headers.Authorization = "Bearer " + input.value.trim();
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

  function revealSetup() {
    if (setupBox) setupBox.hidden = false;
  }
  function notRunning() {
    revealSetup();
    show(["Cannot reach the helper, so it is not set up on this laptop yet. Press ",
      "Set up my Mac or Set up my Windows PC below, open the file you get once, ",
      "then press Connect. (Running by hand instead: ",
      { code: box.dataset.start }, ".)"], "error");
  }
  function notPaired() {
    show(["The helper did not let this browser connect (you pressed Don't allow, or the prompt was missed). ",
      "Press Connect again and choose Allow on the prompt that appears on your laptop."], "error");
  }
  function wrongToken() {
    save("");
    input.value = "";
    notPaired();
  }
  function missingImages(names) {
    show(["Pictures missing: " + names.join(", ") + ". Cut them with ",
      { code: box.dataset.capture }, "."], "error");
  }
  function counts(r) {
    var label = r.dry_run ? "Test run done: " : "Done: ";
    var tail = r.dry_run ? " would be sent, " : " sent, ";
    return label + r.sent + tail + r.skipped + " skipped or failed.";
  }
  function finished(r) {
    if (r.problem) show(r.problem, "error");
    else show(counts(r), r.ok ? "ok" : "error");
  }

  // Look at the helper and say what is wrong, or that it is ready.
  function check(thenRunning) {
    return call("GET", "/status").then(function (res) {
      if (res.status === 403) { wrongToken(); return null; }
      if (res.status !== 200 || !res.data) { show("The helper gave an unexpected answer.", "error"); return null; }
      var s = res.data;
      if (s.running) { poll(); return s; }
      if (!s.gui_installed) {
        show(["The laptop packages are missing. Run ", { code: "uv sync --group laptop" }, "."], "error");
        return null;
      }
      var missing = Object.keys(s.images).filter(function (n) { return !s.images[n]; });
      if (missing.length) { missingImages(missing); return null; }
      if (!thenRunning) {
        if (s.last) finished(s.last);
        else show("Connected. Press Run on my laptop, or Test run first.", "ok");
      }
      return s;
    }, function () { notRunning(); return null; });
  }

  // Make sure this browser has the token (fetching it once from a freshly
  // installed helper). Resolves to true when it has it.
  function ensureToken() {
    if (input.value.trim()) return Promise.resolve(true);
    show("Look at your laptop: choose Allow on the Streak Saver prompt.", "busy");
    return call("GET", "/pair", undefined, true, 75).then(function (res) {
      if (res.status === 200 && res.data && res.data.token) {
        input.value = res.data.token;
        save(res.data.token);
        return true;
      }
      notPaired();
      return false;
    }, function () { notRunning(); return false; });
  }

  // The token, then a look at the helper (for the bot buttons). Resolves to
  // the helper's status or null.
  function connect(thenRunning) {
    return ensureToken().then(function (ok) { return ok ? check(thenRunning) : null; });
  }

  // Connect: open TikTok in a window on the laptop, read the chats, hand them
  // to this site, then go to the page where the owner ticks the streaks.
  function sendChats(chats) {
    show("Found " + chats.length + " chats. Saving them...", "busy");
    fetch(box.dataset.import, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": box.dataset.csrf },
      body: JSON.stringify({ chats: chats })
    }).then(function (r) {
      return r.json().then(function (data) { return { ok: r.ok, data: data }; });
    }).then(function (res) {
      busy(false);
      var next = res.data && res.data.next;
      if (res.ok && typeof next === "string" && next.charAt(0) === "/" && next.charAt(1) !== "/") {
        show("Saved " + res.data.count + " chats. Now pick which have a streak.", "ok");
        window.location.href = next;
      } else {
        show((res.data && res.data.error) || "The site could not save the chats.", "error");
      }
    }, function () {
      busy(false);
      show("The site could not be reached. Press Connect to try again.", "error");
    });
  }

  var PHASES = {
    opening: "Opening TikTok in a new window...",
    login: "Sign in to TikTok in the window that opened. This is only needed the first time.",
    reading: "Reading your chats. Leave the window open."
  };

  function pollScan() {
    clearTimeout(timer);
    timer = setTimeout(function () {
      call("GET", "/scan").then(function (res) {
        if (res.status === 403) { busy(false); wrongToken(); return; }
        var d = res.data;
        if (res.status !== 200 || !d) { busy(false); show("The helper gave an unexpected answer.", "error"); return; }
        if (d.running) { show(PHASES[d.phase] || PHASES.opening, "busy"); pollScan(); return; }
        if (d.chats && d.chats.length) sendChats(d.chats);
        else { busy(false); show(d.problem || "No chats were read.", "error"); }
      }, function () {
        busy(false);
        show("Lost contact with the helper. Is the laptop awake and the helper still running?", "error");
      });
    }, 2000);
  }

  function scanChats() {
    busy(true);
    show("Connecting...", "busy");
    ensureToken().then(function (ok) {
      if (!ok) { busy(false); return; }
      show(PHASES.opening, "busy");
      return call("POST", "/scan").then(function (res) {
        if (res.status === 202 || res.status === 409) { pollScan(); return; }
        busy(false);
        if (res.status === 403) wrongToken();
        else if (res.status === 404 || res.status === 405) {
          revealSetup();
          show("The helper on this laptop is out of date. Run the setup below again, then press Connect.", "error");
        } else if (res.status === 422) {
          revealSetup();
          show(["The laptop packages are missing. Run the setup below again, or run ",
            { code: "uv sync --group laptop" }, "."], "error");
        } else show((res.data && res.data.error) || "The helper refused the request.", "error");
      }, function () { busy(false); notRunning(); });
    });
  }

  function poll() {
    busy(true);
    show("Running. Do not touch the mouse; a screen corner stops it.", "busy");
    clearTimeout(timer);
    timer = setTimeout(function () {
      call("GET", "/status").then(function (res) {
        if (res.status === 200 && res.data && res.data.running) { poll(); return; }
        busy(false);
        if (res.status === 200 && res.data && res.data.last) finished(res.data.last);
        else if (res.status === 403) wrongToken();
        else show("The run ended without a result. Look at the helper's window.", "error");
      }, function () {
        busy(false);
        show("Lost contact with the helper. Is the laptop awake and the helper still running?", "error");
      });
    }, 2000);
  }

  function start(dryRun) {
    if (!dryRun && !window.confirm("This takes over your mouse for a few minutes and sends the sticker in each streak chat. Continue?")) return;
    busy(true);
    show("Checking the helper...", "busy");
    connect(true).then(function (s) {
      if (!s) { busy(false); return; }
      if (s.running) return;
      return call("POST", "/run", { dry_run: dryRun }).then(function (res) {
        if (res.status === 202) poll();
        else if (res.status === 409) poll();
        else if (res.status === 403) { busy(false); wrongToken(); }
        else if (res.status === 422 && res.data && res.data.missing) { busy(false); missingImages(res.data.missing); }
        else { busy(false); show((res.data && res.data.error) || "The helper refused the request.", "error"); }
      }, function () { busy(false); notRunning(); });
    });
  }

  function stop() {
    if (!input.value.trim()) { show("Not connected, so nothing of mine is running.", "ok"); return; }
    show("Stopping after the current step...", "busy");
    call("POST", "/stop").then(function (res) {
      if (res.status === 403) { busy(false); wrongToken(); return; }
      if (res.status === 200) { busy(false); show("Nothing is running.", "ok"); return; }
      if (res.status !== 202) show((res.data && res.data.error) || "The helper refused the request.", "error");
      // On 202 the poll in progress reports the stopped run.
    }, function () { busy(false); notRunning(); });
  }

  function quit() {
    if (!input.value.trim()) { show("Not connected. Press Connect first.", "error"); return; }
    if (!window.confirm("Close the helper? A run in progress is stopped first. It stays off until you next log in or double-click the installer.")) return;
    clearTimeout(timer);
    call("POST", "/quit").then(function (res) {
      busy(false);
      if (res.status === 202) show("Helper closed. It starts again when you next log in, or double-click the installer.", "ok");
      else if (res.status === 403) wrongToken();
      else show((res.data && res.data.error) || "The helper refused the request.", "error");
    }, function () { busy(false); notRunning(); });
  }

  connectBtn.addEventListener("click", scanChats);
  runBtn.addEventListener("click", function () { start(false); });
  stopBtn.addEventListener("click", stop);
  quitBtn.addEventListener("click", quit);
  testBtn.addEventListener("click", function () { start(true); });
  forgetBtn.addEventListener("click", function () {
    save("");
    input.value = "";
    show("Token forgotten from this browser.", "");
  });

  var saved = load();
  // Nothing is contacted on load: the Allow prompt and the TikTok window only
  // ever appear after the owner presses Connect.
  if (saved) input.value = saved;
})();
