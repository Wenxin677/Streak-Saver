// The Send now button (dashboard and Streaks): asks the laptop helper on
// 127.0.0.1 to send today's message to every streak chat, in the
// signed-in TikTok window, then tells the site what went out. One press, no
// questions. The sending happens on the laptop, never on the server: the site
// holds no TikTok login.
// Everything is written with textContent; nothing from the helper becomes HTML.
(function () {
  "use strict";
  var KEY = "laptopHelperToken"; // the token Connect on Settings saves
  var RUN_KEY = "sendRun"; // the run in this tab, so a page change or reload keeps showing it
  var working = false;
  var run = null; // {total, done, known}: what the progress panel shows
  var polling = false; // one status loop at a time
  var misses = 0; // failed /status calls in a row

  function load() {
    try { return window.localStorage.getItem(KEY) || ""; } catch (e) { return ""; }
  }
  function save(value) {
    try {
      if (value) window.localStorage.setItem(KEY, value);
      else window.localStorage.removeItem(KEY);
    } catch (e) { /* works without storage */ }
  }
  function buttons() { return document.querySelectorAll("[data-send-all]"); }
  function saveRun(box) {
    try {
      if (box) window.sessionStorage.setItem(RUN_KEY, JSON.stringify(box));
      else window.sessionStorage.removeItem(RUN_KEY);
    } catch (e) { /* works without storage */ }
  }
  function savedRun() {
    try {
      var box = JSON.parse(window.sessionStorage.getItem(RUN_KEY) || "null");
      if (box && typeof box.base === "string" && typeof box.sends === "string") return box;
    } catch (e) { /* none */ }
    return null;
  }
  // Draws the busy button and the progress panel on whatever is on the page now.
  // A tab change swaps the page body for a fresh "Send now", so this runs again
  // after every swap: the run itself never stopped.
  function paint() {
    buttons().forEach(function (b) {
      if (working) { b.dataset.label = b.dataset.label || b.textContent; b.textContent = "Sending\u2026"; }
      else if (b.dataset.label) { b.textContent = b.dataset.label; delete b.dataset.label; }
      b.disabled = working;
    });
    onlyControls().forEach(function (b) { b.disabled = working; });
    document.querySelectorAll("[data-send-menu]").forEach(function (b) { b.disabled = working; });
    if (working) closeMenu();
    document.querySelectorAll("[data-send-progress]").forEach(function (panel) {
      panel.hidden = !working;
      if (!working) return;
      var text = panel.querySelector("[data-send-progress-text]");
      var pct = panel.querySelector("[data-send-progress-pct]");
      var bar = panel.querySelector("[data-send-progress-bar]");
      var label, percent = "";
      if (run && run.known && run.total) {
        var done = Math.min(run.done, run.total);
        var value = Math.round((done / run.total) * 100);
        label = "Sent " + done + " of " + run.total + " chats";
        percent = value + "%";
        bar.value = value;
      } else {
        label = run && run.total ? "Sending to " + run.total + " chat" + (run.total === 1 ? "" : "s") + ". Still working\u2026" : "Sending\u2026";
        bar.removeAttribute("value"); // no count from Nyro yet: a moving bar
      }
      if (text.textContent !== label) text.textContent = label;
      if (pct.textContent !== percent) pct.textContent = percent;
    });
  }
  function busy(on) {
    working = on;
    if (!on) { run = null; polling = false; misses = 0; saveRun(null); }
    paint();
  }
  function say(text, bad) { window.showToast(text, bad); }
  function fail(text) { busy(false); say(text, true); }

  function handles(button) {
    var node = document.getElementById((button && button.dataset.handles) || "send-all-handles");
    var all = [];
    try { all = JSON.parse(node.textContent); } catch (e) { return []; }
    // Ticked chats (Streaks list) narrow the send to those; none ticked sends to all.
    var ticked = picked();
    return ticked.length ? all.filter(function (h) { return ticked.indexOf(h) !== -1; }) : all;
  }

  // The chats a "send only" control names: one handle, or the list in a JSON node.
  function onlyList(control) {
    if (control.dataset.sendOnly) return [control.dataset.sendOnly];
    var node = document.getElementById(control.dataset.sendOnlyList || "");
    try {
      var list = JSON.parse(node.textContent);
      return Array.isArray(list) ? list.filter(function (h) { return typeof h === "string"; }) : [];
    } catch (e) { return []; }
  }
  function onlyControls() { return document.querySelectorAll("[data-send-only], [data-send-only-list]"); }
  function closeMenu() {
    var menu = document.getElementById("send-menu");
    if (menu) menu.hidden = true;
    document.querySelectorAll("[data-send-menu]").forEach(function (b) { b.setAttribute("aria-expanded", "false"); });
  }

  function picked() {
    var out = [];
    document.querySelectorAll("[data-pick-send]:checked").forEach(function (box) { out.push(box.value); });
    return out;
  }

  function relabel() {
    if (working) return;
    var n = picked().length;
    buttons().forEach(function (b) {
      b.dataset.base = b.dataset.base || b.textContent;
      b.textContent = n ? "Send to " + n + " selected" : b.dataset.base;
    });
  }
  document.addEventListener("change", function (event) {
    if (event.target.closest && event.target.closest("[data-pick-send]")) relabel();
  });
  document.body.addEventListener("htmx:afterSwap", function () { paint(); adopt(); });
  document.body.addEventListener("htmx:afterSettle", function () { paint(); relabel(); });

  function call(base, method, path, token, body, seconds) {
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, (seconds || 6) * 1000);
    var options = { method: method, signal: controller.signal, headers: {} };
    if (token) options.headers.Authorization = "Bearer " + token;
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

  // The saved token, or one fetched from the helper (the laptop shows an Allow prompt).
  function token(base) {
    var saved = load();
    if (saved) return Promise.resolve(saved);
    say("Look at your laptop: choose Allow on the Streak Saver prompt.");
    return call(base, "GET", "/pair", "", undefined, 75).then(function (res) {
      if (res.status === 200 && res.data && res.data.token) { save(res.data.token); return res.data.token; }
      fail("Nyro did not let this browser connect. Press Read chats on Settings, then try again.");
      return "";
    }, function () {
      fail("Cannot reach Nyro on this laptop. Open Settings and press Check Nyro.");
      return "";
    });
  }

  function refresh() {
    var path = window.location.pathname;
    if ((path === "/" || path === "/inbox/") && window.htmx) {
      return window.htmx.ajax("GET", path + window.location.search, { target: "#main", select: "#main", swap: "outerHTML" });
    }
    return Promise.resolve();
  }

  // The chats that were not sent, by name (the site looks the names up), so the
  // owner knows which to check.
  function names(list) {
    var shown = list.slice(0, 5);
    if (list.length > 5) shown.push("and " + (list.length - 5) + " more");
    return shown.join(", ");
  }

  // The chats Nyro could not find in the TikTok inbox: an older helper reports
  // none, and anything that is not a text is dropped.
  function missingHandles(last) {
    var list = Array.isArray(last.missing_handles) ? last.missing_handles : [];
    return list.filter(function (h) { return typeof h === "string"; });
  }

  // Keeps only well-formed {pk, name, candidates} entries from the site's reply.
  function cleanMissing(data) {
    var list = data && Array.isArray(data.missing) ? data.missing : [];
    return list.filter(function (m) {
      return m && typeof m.pk === "number" && typeof m.name === "string";
    }).map(function (m) {
      var found = Array.isArray(m.candidates) ? m.candidates : [];
      return {
        pk: m.pk,
        name: m.name,
        candidates: found.filter(function (c) { return c && typeof c.name === "string"; }).slice(0, 3).map(function (c) { return c.name; })
      };
    });
  }

  // "Chat not found" pop-up. Built fresh each time with textContent only.
  function showMissing(list) {
    var dialog = document.createElement("dialog");
    dialog.className = "profile missing-dialog";
    dialog.setAttribute("aria-labelledby", "missing-title");
    var title = document.createElement("h2");
    title.id = "missing-title";
    title.textContent = "Chat not found";
    dialog.appendChild(title);

    var any = false;
    var intro = document.createElement("p");
    intro.textContent = "Nyro could not find " + names(list.map(function (m) { return m.name; })) +
      " in your TikTok inbox. Did they change their username or picture?";
    dialog.appendChild(intro);
    var matches = document.createElement("ul");
    list.forEach(function (m) {
      if (!m.candidates.length) return;
      any = true;
      var line = document.createElement("li");
      line.textContent = "Possible match: " + m.candidates.join(", ");
      matches.appendChild(line);
    });
    if (any) {
      dialog.appendChild(matches);
      var check = document.createElement("p");
      check.textContent = "Check the dashboard to confirm if it is the same person.";
      dialog.appendChild(check);
    }

    var row = document.createElement("div");
    row.className = "missing-actions";
    var first = null;
    function add(node) { row.appendChild(node); if (!first) first = node; }
    function button(label, cls) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "btn sm" + cls;
      b.textContent = label;
      return b;
    }
    if (typeof window.nyroReadNow === "function") {
      var read = button("Yes, read my chats", "");
      read.addEventListener("click", function () {
        dialog.close();
        window.nyroReadNow().then(function (started) {
          if (!started) say("Open Settings and press Read chats.");
        }, function () { say("Open Settings and press Read chats."); });
      });
      add(read);
    }
    if (window.location.pathname !== "/") {
      var home = document.createElement("a");
      home.className = "btn sm line";
      home.href = "/";
      home.textContent = "Open dashboard";
      add(home);
    }
    var close = button("Close", " quiet");
    close.addEventListener("click", function () { dialog.close(); });
    add(close);
    dialog.appendChild(row);

    // Escape and the buttons both end up here.
    dialog.addEventListener("close", function () { dialog.remove(); });
    document.body.appendChild(dialog);
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
    if (first) first.focus();
  }

  function finish(box, last) {
    polling = false;
    var sent = (last.sent_handles || []).length + (last.emoji_handles || []).length;
    var failed = (last.failed_handles || []).length;
    var which = "";
    var missing = [];
    var recorded = Promise.resolve();
    // Only the tab that started the run records it; one that merely watched does not.
    if (box && (sent || failed)) {
      recorded = fetch(box.sends, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": box.csrf },
        body: JSON.stringify({ account: box.account, sent: last.sent_handles || [], emoji: last.emoji_handles || [], failed: last.failed_handles || [], missing: missingHandles(last) })
      }).then(function (r) { return r.json(); }).then(function (data) {
        var list = data && Array.isArray(data.failed_names) ? data.failed_names : [];
        if (list.length) which = " (" + names(list) + ")";
        missing = cleanMissing(data);
      }).catch(function () { /* sent; only the page note is missing */ });
    }
    // Still working (busy button, panel) until recorded and the page is refreshed.
    saveRun(null); // recorded below; a reload from here on must not record it twice
    recorded.then(refresh).catch(function () { /* the page note is missing only */ }).then(function () {
      busy(false);
      relabel();
      if (!box) return; // another tab's run: nothing to announce here
      if (last.problem && !sent) say(last.problem, true);
      else if (last.problem) say("Sent to " + sent + (failed ? ", " + failed + " could not be sent" + which : "") + ". " + last.problem, true);
      else if (failed) say("Sent to " + sent + ", " + failed + " could not be sent" + which + ". Press Send now again to retry them; if they still fail, press Read chats on Settings.", true);
      else say("Sent \u{1F525} to " + sent + " chat" + (sent === 1 ? "" : "s") + ".");
      if (missing.length) showMissing(missing);
    });
  }

  // A run that goes on far longer than its chats need is stuck: ask the helper to
  // stop, and if it still does not end, tell the owner instead of waiting forever.
  var SECONDS_BASE = 60, SECONDS_PER_CHAT = 20, SECONDS_AFTER_STOP = 60;

  function progress(p) {
    // Nyro version 20 and later reports how far it is
    if (p && typeof p.done === "number" && typeof p.total === "number" && p.total > 0) {
      run = { total: p.total, done: p.done, known: true };
    }
  }

  function miss(box, tok) {
    misses += 1;
    if (misses >= 3) fail("Lost contact with Nyro. Is the laptop awake and Nyro still running?");
    else poll(box, tok);
  }

  // `box` is null for a run another tab (or Settings) started: watched, not recorded.
  function poll(box, tok) {
    polling = true;
    if (box && box.count) {
      if (!box.deadline) { box.deadline = Date.now() + (SECONDS_BASE + SECONDS_PER_CHAT * box.count) * 1000; saveRun(box); }
      if (Date.now() > box.deadline) {
        if (box.stopped) { fail("The send is stuck. Close the TikTok window, then press Send now again."); return; }
        box.stopped = true;
        box.deadline = Date.now() + SECONDS_AFTER_STOP * 1000;
        saveRun(box);
        say("This is taking too long. Stopping.", true);
        call(box.base, "POST", "/stop", tok).catch(function () { /* the next poll reports it */ });
      }
    }
    var base = box ? box.base : watching;
    setTimeout(function () {
      call(base, "GET", "/status", tok).then(function (res) {
        if (res.status === 200 && res.data && res.data.running) {
          misses = 0;
          progress(res.data.progress);
          paint();
          poll(box, tok);
          return;
        }
        if (res.status === 403) { save(""); fail("Nyro no longer trusts this browser. Press Read chats on Settings."); return; }
        if (res.status !== 200 || !res.data) { miss(box, tok); return; }
        if (res.data.last) { finish(box, res.data.last); return; }
        fail("The send ended without a result. Look at Nyro's window.");
      }, function () { miss(box, tok); });
    }, 2000);
  }
  var watching = ""; // the helper address of a run another tab started

  // Picks up a run this page did not start: after a full load, or a tab change
  // that brought a fresh page body. The helper says whether one is going.
  function adopt() {
    if (working || polling) return;
    var tok = load();
    var box = savedRun();
    var first = buttons()[0];
    var base = box ? box.base : first && first.dataset.helper;
    if (!tok || !base) return;
    if (box && !box.pending) {
      // This tab's run was accepted before the page was left: go on with it.
      working = true;
      run = { total: box.count, done: 0, known: false };
      paint();
      poll(box, tok);
      return;
    }
    call(base, "GET", "/status", tok).then(function (res) {
      if (working || polling) return;
      if (res.status === 200 && res.data && res.data.running) {
        working = true;
        watching = base;
        run = { total: box ? box.count : 0, done: 0, known: false };
        progress(res.data.progress);
        paint();
        poll(box, tok); // a pending box (this tab's own start) is still recorded
      } else if (box) {
        saveRun(null); // the start that left this box never reached the helper
      }
    }, function () { /* the helper is not running; stay quiet */ });
  }

  function start(button, only) {
    var list = only || handles(button);
    if (!list.length) { say("No streak chats to send to."); return; }
    var box = { base: button.dataset.helper, sends: button.dataset.sends, csrf: button.dataset.csrf, account: parseInt(button.dataset.account, 10) || 0, count: list.length };
    var profile = button.dataset.profile || "";
    var body = { dry_run: false, handles: list };
    if (profile) body.profile = profile; // another account's browser folder on the laptop
    if (button.dataset.emoji === "1") body.emoji = true; // the fire emoji is the default message
    run = { total: list.length, done: 0, known: false };
    box.pending = true; // not accepted yet: a page load during the Allow prompt still shows it
    saveRun(box);
    busy(true);
    token(box.base).then(function (tok) {
      if (!tok) return;
      // A helper older than version 4 would quietly use the first account's login.
      var safe = profile ? call(box.base, "GET", "/status", tok).then(function (r) {
        return r.status === 200 && r.data && (r.data.version || 0) >= 4;
      }) : Promise.resolve(true);
      return safe.then(function (ok) {
        if (!ok) { fail("Nyro on this laptop is out of date for a second account. Open Settings and press Check Nyro, then Update."); return; }
        return call(box.base, "POST", "/run", tok, body).then(function (res) {
        if (res.status === 202) { say("Sending in the TikTok window. Leave it open."); delete box.pending; saveRun(box); poll(box, tok); return; }
        if (res.status === 403) { save(""); fail("Nyro no longer trusts this browser. Press Read chats on Settings."); }
        else if (res.status === 409) fail("Nyro is busy with another run. Try again in a minute.");
        else if (res.status === 422 && res.data && res.data.missing) fail("Nyro on this laptop is out of date. Open Settings and press Check Nyro, then Update.");
        else fail((res.data && res.data.error) || "Nyro refused the request (it may be out of date: run the setup again).");
      }, function () {
        fail("Cannot reach Nyro on this laptop. Open Settings and press Check Nyro.");
        });
      }, function () {
        fail("Cannot reach Nyro on this laptop. Open Settings and press Check Nyro.");
      });
    });
  }

  // A full page load (not a tab change) lost the loop above: pick the run up again.
  adopt();

  document.addEventListener("click", function (event) {
    var caret = event.target.closest("[data-send-menu]");
    if (caret) {
      var menu = document.getElementById("send-menu");
      if (!menu || working) return;
      menu.hidden = !menu.hidden;
      caret.setAttribute("aria-expanded", String(!menu.hidden));
      return;
    }
    var control = event.target.closest("[data-send-only], [data-send-only-list]");
    if (control) {
      closeMenu();
      var config = buttons()[0]; // the Send now button holds the helper address and account
      if (!config || working) return;
      start(config, onlyList(control));
      return;
    }
    if (!event.target.closest(".send-split")) closeMenu();
    var button = event.target.closest("[data-send-all]");
    if (!button || working) return;
    start(button);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") return;
    var menu = document.getElementById("send-menu");
    if (menu && !menu.hidden) {
      closeMenu();
      var caret = document.querySelector("[data-send-menu]");
      if (caret) caret.focus();
    }
  });
})();
