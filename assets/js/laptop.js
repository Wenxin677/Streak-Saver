// Settings page: talks to the laptop helper (laptop/helper.py) on 127.0.0.1.
// Everything is written with textContent; nothing from the helper becomes HTML.
(function () {
  "use strict";
  var box = document.getElementById("helper");
  if (!box) return;

  var KEY = "laptopHelperToken";
  var base = box.dataset.url;
  var input = document.getElementById("helper-token");
  var outs = document.querySelectorAll("[data-helper-status]");
  var stateEl = document.getElementById("helper-state");
  var checkBtn = document.getElementById("helper-check");
  var WANT = parseInt(box.dataset.version, 10) || 0; // the helper version this site hands out
  var runBtn = document.getElementById("helper-run");
  var testBtn = document.getElementById("helper-test");
  var stopBtn = document.getElementById("helper-stop");
  var quitBtn = document.getElementById("helper-quit");
  var forgetBtn = document.getElementById("helper-forget");
  var connectBtn = document.getElementById("helper-connect");
  // Step 2's button says "Connect" the first time and "Read chats" after that;
  // messages name it by whatever it says now.
  function connectName() { return connectBtn.textContent.trim(); }
  var setupBox = document.getElementById("helper-setup");
  var timer = null;
  var ACCOUNT = parseInt(box.dataset.account, 10) || 0; // the TikTok account this page works on
  var PROFILE = box.dataset.profile || ""; // its browser folder on the laptop ("" is the first)
  var PROFILE_HELPER = 4; // the first helper version that understands a profile
  var QUICK_HELPER = 30; // the first helper version that takes the known chats (as in autoread.js)
  var MAX_PLAN_BODY = 120000; // bytes; the helper takes 128 KB
  var QUICK_CHECK = "nyroQuickCheck" + ACCOUNT; // {missed: int | null, at: epoch ms}

  // Another account needs a helper that knows about profiles; an older one would
  // quietly use the first account's login. Resolves to true when it is safe.
  function profileOk() {
    if (!PROFILE) return Promise.resolve(true);
    return call("GET", "/status").then(function (res) {
      if (res.status === 200 && res.data && (res.data.version || 0) >= PROFILE_HELPER) return true;
      busy(false);
      if (res.status === 403) wrongToken(); else outdated();
      return false;
    }, function () { busy(false); notRunning(); return false; });
  }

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
  function fill(el, parts, state) {
    el.textContent = "";
    el.dataset.state = state || "";
    [].concat(parts).forEach(function (part) {
      if (typeof part === "string") {
        el.appendChild(document.createTextNode(part));
      } else {
        var code = document.createElement("code");
        code.textContent = part.code;
        el.appendChild(code);
      }
    });
  }
  function show(parts, state) {
    outs.forEach(function (el) { fill(el, parts, state); });
  }

  // Stop stays enabled: pressing it with nothing running is harmless.
  function busy(on) {
    runBtn.disabled = on;
    testBtn.disabled = on;
    connectBtn.disabled = on;
    checkBtn.disabled = on;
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

  // The setup box is the install and the update in one: the installer replaces
  // the helper's code and keeps its settings. Show the button for this computer.
  function revealSetup(update, canUpdate) {
    if (!setupBox) return;
    setupBox.hidden = false;
    var updateBox = document.getElementById("helper-update-box");
    if (updateBox) updateBox.hidden = !(update && canUpdate);
    var windows = /Windows/i.test(navigator.userAgent), mac = /Mac/i.test(navigator.userAgent);
    var macBox = document.getElementById("helper-setup-mac-box");
    var winBox = document.getElementById("helper-setup-windows-box");
    if (mac && !windows) winBox.hidden = true;
    if (windows) macBox.hidden = true;
    // A helper that can update itself needs no file: the manual setup stays one click away.
    macBox.hidden = macBox.hidden || !!(update && canUpdate);
    winBox.hidden = winBox.hidden || !!(update && canUpdate);
    document.getElementById("helper-setup-title").textContent =
      update ? "Update Nyro" : "Set up Nyro";
    document.getElementById("helper-setup-text").textContent = update && canUpdate
      ? "Nyro is older than this site. Press Update Nyro now; this page tells you when it is done."
      : update
      ? "Nyro is older than this site. Run the setup once; it replaces Nyro with the newest one and keeps your settings. This page notices when it is done."
      : "Nyro is not set up on this laptop yet. Run the setup once; it starts Nyro whenever you log in. This page notices when it is done.";
  }

  // After the owner starts the setup, look for the helper every 3 seconds (10 minutes
  // at most, the length of the pairing window the installer opens) and finish the
  // check by itself. With no token it asks /pair, which answers silently only inside
  // that window; any other answer stops the watch so no Allow prompt is ever stacked.
  var watching = null;
  function watchSetup() {
    var note = document.getElementById("helper-setup-wait");
    if (watching) return;
    var until = Date.now() + 600000;
    if (note) { note.hidden = false; note.textContent = "Waiting for the setup to finish on your laptop..."; }
    function done(text) {
      watching = null;
      if (note) note.textContent = text;
    }
    function step() {
      if (Date.now() > until) { done("Did not see Nyro yet. Press Check Nyro after the setup finishes."); return; }
      var ask = input.value.trim()
        ? call("GET", "/status", undefined, false, 4)
        : call("GET", "/pair", undefined, true, 4);
      ask.then(function (res) {
        if (res.status === 200 && res.data && res.data.token) {
          input.value = res.data.token;
          save(res.data.token);
        } else if (res.status !== 200) {
          done("Nyro answered but did not pair. Press Check Nyro.");
          return;
        }
        if (res.data && !res.data.token && (res.data.version || 0) < WANT) {
          watching = setTimeout(step, 3000); // still the old helper; the update is not done
          return;
        }
        checkHelper(true).then(function () {
          var good = stateEl && stateEl.dataset.state === "ok";
          done(good ? "Nyro found." : "Found Nyro, but it is not ready. See the line above.");
          if (good) show("Nyro found. Next: press " + connectName() + " in step 2.", "ok");
        });
      }, function () { watching = setTimeout(step, 3000); });
    }
    watching = setTimeout(step, 3000);
  }
  if (setupBox) {
    setupBox.addEventListener("click", function (event) {
      if (event.target.closest("[data-setup-link]")) watchSetup();
    });
    var copyBtn = document.getElementById("helper-curl-copy");
    if (copyBtn) copyBtn.addEventListener("click", function () {
      var text = document.getElementById("helper-curl").textContent;
      var ok = function () { copyBtn.textContent = "Copied"; };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(ok, ok);
      else ok();
      watchSetup();
    });
  }
  function outdated(canUpdate) {
    revealSetup(true, canUpdate);
    if (stateEl) fill(stateEl, canUpdate ? "Out of date. Press Update Nyro now below." : "Out of date. Run the setup below, then Check Nyro again.", "error");
    show("Nyro on this laptop is out of date. Use the update in step 1, then try again.", "error");
  }
  function notRunning() {
    revealSetup(false);
    if (stateEl) fill(stateEl, "Not reachable. It is not running or not set up on this laptop.", "error");
    show(["Cannot reach Nyro, so it is not set up on this laptop yet. Press ",
      "the setup steps below, run them once, ",
      "then press " + connectName() + ". (Running by hand instead: ",
      { code: box.dataset.start }, ".)"], "error");
  }
  function notPaired() {
    show(["Nyro did not let this browser connect (you pressed Don't allow, or the prompt was missed). ",
      "Press " + connectName() + " again and choose Allow on the prompt that appears on your laptop."], "error");
  }
  function wrongToken() {
    save("");
    input.value = "";
    notPaired();
  }
  function counts(r) {
    var label = r.dry_run ? "Test run done: " : "Done: ";
    var tail = r.dry_run ? " would be sent, " : " sent, ";
    return label + r.sent + tail + r.skipped + " skipped or failed.";
  }
  function finished(r) {
    if (r.problem) show(r.problem, "error");
    else show(counts(r), r.ok ? "ok" : "error");
    if (!r.dry_run && (r.sent_handles || r.emoji_handles || r.failed_handles)) record(r);
  }

  // Tell the site what was sent, so the Streaks page shows "Sent today".
  function record(r) {
    fetch(box.dataset.sends, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": box.dataset.csrf },
      body: JSON.stringify({
        account: ACCOUNT, sent: r.sent_handles || [], emoji: r.emoji_handles || [], failed: r.failed_handles || []
      })
    }).catch(function () { /* the sticker was sent; only the page note is missing */ });
  }

  function streakHandles() {
    var node = document.getElementById("send-handles");
    try { return JSON.parse(node.textContent); } catch (e) { return []; }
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

  // Connect: open TikTok in a window on the laptop, read the chats, hand them
  // to this site, then go to the page where the owner ticks the streaks.
  // How the read went, as whole numbers only, so the picker can show it.
  function scanQuery(stats) {
    if (!stats || typeof stats !== "object") return "";
    var parts = [];
    ["rows", "chats", "same_name", "skipped", "rounds", "ids"].forEach(function (k) {
      var n = Number(stats[k]);
      if (isFinite(n) && n >= 0 && n < 100000) parts.push(k + "=" + Math.floor(n));
    });
    if (stats.stop === "end" || stats.stop === "limit" || stats.stop === "rounds") parts.push("stop=" + stats.stop);
    return parts.length ? "?" + parts.join("&") : "";
  }

  function sendChats(chats, stats, me) {
    show("Found " + chats.length + " chats. Saving them...", "busy");
    var began = Date.now();
    // Where a quick read would have stopped: an int, null (it would have read it all),
    // or absent (an older helper, or a read that was not given the known chats).
    var stop = stats && stats.partial !== true ? stats.quick_stop_at : undefined;
    var compare = typeof stop === "number" && isFinite(stop) && stop >= 0 && Math.floor(stop) === stop;
    var sent = { account: ACCOUNT, chats: chats, me: typeof me === "string" ? me.slice(0, 30) : "" };
    if (compare) sent.compare_at = stop;
    fetch(box.dataset.import, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": box.dataset.csrf },
      body: JSON.stringify(sent)
    }).then(function (r) {
      return r.json().then(function (data) { return { ok: r.ok, data: data }; });
    }).then(function (res) {
      busy(false);
      var next = res.data && res.data.next;
      if (res.ok && typeof next === "string" && next.charAt(0) === "/" && next.charAt(1) !== "/") {
        try {
          window.localStorage.setItem("nyroReadSave", JSON.stringify({ ms: Math.max(0, Date.now() - began), at: Date.now() }));
        } catch (e) { /* the page works without storage */ }
        // Connect and Read chats are full reads: the open-time quick read may rely on this.
        try {
          window.localStorage.setItem("nyroFullReadAt" + ACCOUNT, String(Date.now()));
          window.localStorage.setItem("nyroReadAccount", String(ACCOUNT));
        } catch (e) { /* the next read is simply a full one */ }
        var miss = res.data.quick_miss;
        var verdict;
        if (compare && typeof miss === "number" && isFinite(miss) && miss >= 0) verdict = Math.floor(miss);
        else if (stop === null) verdict = null;
        if (verdict !== undefined) {
          try {
            window.localStorage.setItem(QUICK_CHECK, JSON.stringify({ missed: verdict, at: Date.now() }));
          } catch (e) { /* the line just stays as it was */ }
        }
        var fresh = res.data.new ? " " + res.data.new + " new since last time." : "";
        show("Saved " + res.data.count + " chats." + fresh + " Now pick which have a streak.", "ok");
        window.location.href = next + scanQuery(stats);
      } else {
        show((res.data && res.data.error) || "The site could not save the chats.", "error");
      }
    }, function () {
      busy(false);
      show("The site could not be reached. Press " + connectName() + " to try again.", "error");
    });
  }

  var PHASES = {
    opening: "Opening TikTok in the background...",
    login: "Sign in to TikTok in the window that opened. This is only needed the first time.",
    reading: "Reading your chats in the background. This can take a minute."
  };

  function pollScan() {
    clearTimeout(timer);
    timer = setTimeout(function () {
      call("GET", "/scan").then(function (res) {
        if (res.status === 403) { busy(false); wrongToken(); return; }
        var d = res.data;
        if (res.status !== 200 || !d) { busy(false); show("Nyro gave an unexpected answer.", "error"); return; }
        if (d.running) { show(PHASES[d.phase] || PHASES.opening, "busy"); pollScan(); return; }
        // A quick read (started by the open-time refresh) holds only part of the list:
        // importing it here would hide chats it never reached, so ask for a full read.
        if (d.stats && d.stats.partial === true) {
          busy(false);
          show("A quick refresh was running, so it was not saved as a full read. Press " + connectName() + " again for a full read.", "error");
          return;
        }
        if (d.chats && d.chats.length) sendChats(d.chats, d.stats, d.me);
        else { busy(false); show(d.problem || "No chats were read.", "error"); }
      }, function () {
        busy(false);
        show("Lost contact with Nyro. Is the laptop awake and Nyro still running?", "error");
      });
    }, 2000);
  }

  // The site's plan of the chats it knows, or null (a failure never blocks the read).
  function fetchPlan() {
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, 4000);
    return fetch(box.dataset.plan + "?account=" + ACCOUNT, { credentials: "same-origin", signal: controller.signal })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { return d && d.plan && typeof d.plan === "object" ? d.plan : null; })
      .catch(function () { return null; })
      .finally(function () { clearTimeout(stop); });
  }

  // Read quietly off-screen; Nyro opens a visible window only if TikTok needs a sign-in.
  // A helper that takes the known chats gets them, so it can say where a quick read
  // would have stopped. Resolves to the body; any failure gives the plain one.
  function scanBody() {
    var body = { background: true, reopen_to_sign_in: true };
    if (PROFILE) body.profile = PROFILE;
    if (!box.dataset.plan) return Promise.resolve(body);
    return call("GET", "/status").then(function (res) {
      if (res.status !== 200 || !res.data || (res.data.version || 0) < QUICK_HELPER) return body;
      return fetchPlan().then(function (plan) {
        if (!plan) return body;
        var withPlan = { background: body.background, reopen_to_sign_in: true, known: plan };
        if (PROFILE) withPlan.profile = PROFILE;
        var size = 0;
        try { size = new Blob([JSON.stringify(withPlan)]).size; } catch (e) { size = MAX_PLAN_BODY + 1; }
        return size <= MAX_PLAN_BODY ? withPlan : body;
      });
    }).catch(function () { return body; });
  }

  function scanChats() {
    busy(true);
    show("Connecting...", "busy");
    ensureToken().then(function (ok) {
      if (!ok) { busy(false); return; }
      return profileOk().then(function (fine) {
        if (!fine) return;
        show(PHASES.opening, "busy");
        return scanBody().then(function (body) { return call("POST", "/scan", body); }).then(function (res) {
          if (res.status === 202 || res.status === 409) { pollScan(); return; }
          busy(false);
          if (res.status === 403) wrongToken();
          else if (res.status === 404 || res.status === 405) {
            outdated();
          } else if (res.status === 422) {
            revealSetup(true);
            show(["The laptop packages are missing. Run the setup in step 1 again, or run ",
              { code: "uv sync --group laptop" }, "."], "error");
          } else show((res.data && res.data.error) || "Nyro refused the request.", "error");
        }, function () { busy(false); notRunning(); });
      });
    });
  }

  function poll() {
    busy(true);
    show("Running in the TikTok window. Leave it open.", "busy");
    clearTimeout(timer);
    timer = setTimeout(function () {
      call("GET", "/status").then(function (res) {
        if (res.status === 200 && res.data && res.data.running) { poll(); return; }
        busy(false);
        if (res.status === 200 && res.data && res.data.last) finished(res.data.last);
        else if (res.status === 403) wrongToken();
        else show("The run ended without a result. Look at Nyro's window.", "error");
      }, function () {
        busy(false);
        show("Lost contact with Nyro. Is the laptop awake and Nyro still running?", "error");
      });
    }, 2000);
  }

  function start(dryRun) {
    var handles = streakHandles();
    if (!handles.length) {
      show("No streak chats left to send to today. Pick which chats have a streak first.", "ok");
      return;
    }
    var emoji = box.dataset.emoji === "1"; // the fire emoji is the default message
    var what = emoji ? "the flame emoji" : "the sticker";
    if (!dryRun && !window.confirm("This opens TikTok in a window and sends " + what + " to " + handles.length + " streak chat(s). Continue?")) return;
    busy(true);
    show("Checking Nyro...", "busy");
    ensureToken().then(function (ok) {
      if (!ok) { busy(false); return; }
      return profileOk().then(function (fine) {
        if (!fine) return;
        var body = { dry_run: dryRun, handles: handles };
        if (emoji) body.emoji = true;
        if (PROFILE) body.profile = PROFILE;
        return call("POST", "/run", body).then(function (res) {
          if (res.status === 202 || res.status === 409) poll();
          else if (res.status === 403) { busy(false); wrongToken(); }
          else if (res.status === 422 && res.data && res.data.missing) { busy(false); outdated(); }
          else { busy(false); show((res.data && res.data.error) || "Nyro refused the request.", "error"); }
        }, function () { busy(false); notRunning(); });
      });
    });
  }

  // Update helper now: the helper fetches the site's new version itself (ADR-0012),
  // restarts, and this page waits until /status shows the new version.
  function updateHelper() {
    var note = document.getElementById("helper-setup-wait");
    var btn = document.getElementById("helper-update");
    function say(text) { if (note) { note.hidden = false; note.textContent = text; } }
    function failed(text) { btn.disabled = false; say(text); }
    if (!input.value.trim()) { say("Not connected. Press Check Nyro first."); return; }
    btn.disabled = true;
    say("Updating Nyro...");
    call("POST", "/update", undefined, false, 60).then(function (res) {
      if (res.status === 403) { btn.disabled = false; wrongToken(); return; }
      if (res.status !== 200) { failed((res.data && res.data.error) || "Nyro refused the update. Use the setup file instead."); return; }
      if (!res.data || !res.data.updated) { btn.disabled = false; say("Already up to date."); checkHelper(true); return; }
      say("Installed. Restarting Nyro...");
      var until = Date.now() + 60000;
      (function wait() {
        if (Date.now() > until) { failed("Nyro did not come back. Press Check Nyro, or run the setup file."); return; }
        call("GET", "/status", undefined, false, 4).then(function (r) {
          if (r.status === 200 && r.data && (r.data.version || 0) >= WANT) {
            btn.disabled = false;
            checkHelper(true).then(function () { show("Updated to version " + r.data.version + ". Next: press " + connectName() + " in step 2.", "ok"); });
          } else { setTimeout(wait, 2000); }
        }, function () { setTimeout(wait, 2000); });
      })();
    }, function () { failed("Could not reach Nyro. Press Check Nyro."); });
  }
  var updateBtn = document.getElementById("helper-update");
  if (updateBtn) updateBtn.addEventListener("click", updateHelper);

  // The helper's last read, phase by phase, plus the save time this browser measured.
  // Any problem leaves the line hidden.
  function showReadTimes() {
    var line = document.getElementById("read-times");
    if (!line) return Promise.resolve();
    function secs(v) {
      return typeof v === "number" && isFinite(v) && v >= 0 && v <= 3600000 ? (v / 1000).toFixed(1) + " s" : "";
    }
    return call("GET", "/scan").then(function (res) {
      var t = res.status === 200 && res.data && res.data.stats && res.data.stats.times;
      if (!t || typeof t !== "object" || Array.isArray(t)) return;
      var saved = null;
      try {
        var rec = JSON.parse(window.localStorage.getItem("nyroReadSave") || "null");
        if (rec && typeof rec === "object") saved = rec.ms;
      } catch (e) { /* no save time */ }
      var parts = [];
      [["launch", t.launch_ms], ["page", t.load_ms], ["names", t.names_ms], ["scroll", t.scroll_ms],
        ["end of list", t.end_ms], ["save", saved], ["total", t.total_ms]].forEach(function (p) {
        var s = secs(p[1]);
        if (s) parts.push(p[0] + " " + s);
      });
      if (!parts.length) return;
      line.textContent = "Last read: " + parts.join(", ") + ". This is the helper's latest read, whichever account it was for.";
      line.hidden = false;
    }).catch(function () { /* the line stays hidden */ });
  }

  // How long ago, in the biggest whole unit: "less than a minute", "5 minutes", "3 hours", "2 days".
  function since(ms) {
    var m = Math.floor(Math.max(0, ms) / 60000);
    if (m < 1) return "less than a minute";
    if (m < 60) return m + (m === 1 ? " minute" : " minutes");
    var h = Math.floor(m / 60);
    if (h < 24) return h + (h === 1 ? " hour" : " hours");
    var d = Math.floor(h / 24);
    return d + (d === 1 ? " day" : " days");
  }

  // What the last full read says a quick read would have missed (counts only).
  // A missing or unreadable record leaves the line hidden.
  function showQuickCheck() {
    var line = document.getElementById("quick-check");
    if (!line) return;
    try {
      var rec = JSON.parse(window.localStorage.getItem(QUICK_CHECK) || "null");
      if (!rec || typeof rec !== "object" || typeof rec.at !== "number" || !isFinite(rec.at)) return;
      var m = rec.missed, tail;
      if (m === null) tail = "a quick read would have read the whole list.";
      else if (typeof m === "number" && isFinite(m) && m >= 0 && m <= 100000) {
        m = Math.floor(m);
        tail = m + (m === 1 ? " streak chat would" : " streak chats would") + " have been missed.";
      } else return;
      line.textContent = "Quick read check, last full read " + since(Date.now() - rec.at) + " ago: " + tail;
      line.hidden = false;
    } catch (e) { /* the line stays hidden */ }
  }
  showQuickCheck();

  // Check helper: is it running, is it the version this site expects, what can it do.
  // quiet: no Allow prompt (page load with a saved token); a failure just says so.
  function checkHelper(quiet) {
    if (stateEl) fill(stateEl, "Checking...", "busy");
    var ready = quiet ? Promise.resolve(!!input.value.trim()) : ensureToken();
    return ready.then(function (ok) {
      if (!ok) { if (stateEl) fill(stateEl, quiet ? "Not checked yet. Press Check Nyro." : "Not connected. See the message below.", quiet ? "" : "error"); return; }
      return call("GET", "/status").then(function (res) {
        if (res.status === 403) { wrongToken(); if (stateEl) fill(stateEl, "Not paired with this browser. Press Check Nyro to pair.", "error"); return; }
        var d = res.data;
        if (res.status !== 200 || !d) { if (stateEl) fill(stateEl, "Nyro gave an unexpected answer.", "error"); return; }
        if ((d.version || 0) < WANT) { outdated(!!d.can_update); return; }
        var can = d.can_scan && d.can_send ? "ready to read chats and send" : "its laptop packages are missing, run the setup again";
        if (!(d.can_scan && d.can_send)) revealSetup(true);
        else if (setupBox) setupBox.hidden = true;
        fill(stateEl, "Running, up to date (version " + d.version + "), " + can + ".", d.can_scan && d.can_send ? "ok" : "error");
        return showReadTimes();
      }, function () { quiet ? (stateEl && fill(stateEl, "Not reachable. Press Check Nyro for steps.", "error")) : notRunning(); });
    });
  }

  function stop() {
    if (!input.value.trim()) { show("Not connected, so nothing of mine is running.", "ok"); return; }
    show("Stopping after the current step...", "busy");
    call("POST", "/stop").then(function (res) {
      if (res.status === 403) { busy(false); wrongToken(); return; }
      if (res.status === 200) { busy(false); show("Nothing is running.", "ok"); return; }
      if (res.status !== 202) show((res.data && res.data.error) || "Nyro refused the request.", "error");
      // On 202 the poll in progress reports the stopped run.
    }, function () { busy(false); notRunning(); });
  }

  function quit() {
    if (!input.value.trim()) { show("Not connected. Press " + connectName() + " first.", "error"); return; }
    if (!window.confirm("Close Nyro? A run in progress is stopped first. It stays off until you next log in or double-click the installer.")) return;
    clearTimeout(timer);
    call("POST", "/quit").then(function (res) {
      busy(false);
      if (res.status === 202) show("Nyro closed. It starts again when you next log in, or double-click the installer.", "ok");
      else if (res.status === 403) wrongToken();
      else show((res.data && res.data.error) || "Nyro refused the request.", "error");
    }, function () { busy(false); notRunning(); });
  }

  connectBtn.addEventListener("click", scanChats);
  runBtn.addEventListener("click", function () { start(false); });
  stopBtn.addEventListener("click", stop);
  quitBtn.addEventListener("click", quit);
  testBtn.addEventListener("click", function () { start(true); });
  checkBtn.addEventListener("click", function () { checkHelper(false); });
  // Help buttons: "check" jumps to Download Nyro and runs the check; "forget" drops the pairing.
  box.addEventListener("click", function (event) {
    var btn = event.target.closest("[data-action]");
    if (!btn) return;
    if (btn.dataset.action === "check") {
      var link = document.querySelector('[data-set-section="start"]');
      if (link) link.click();
      checkHelper(false);
    } else if (btn.dataset.action === "forget") {
      save(""); input.value = "";
      var go = document.querySelector('[data-set-section="start"]');
      if (go) go.click();
      show("Pairing forgotten. Press Read chats and choose Allow on your laptop.", "ok");
    }
  });
  forgetBtn.addEventListener("click", function () {
    save("");
    input.value = "";
    show("Token forgotten from this browser.", "");
  });

  var saved = load();
  // On load the helper is only asked its status, and only when this browser already
  // has the token: the Allow prompt and the TikTok window only ever appear after
  // the owner presses a button.
  if (saved) { input.value = saved; checkHelper(true); }
})();
