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
  var TOGETHER_KEY = "sendRunsTogether"; // the runs of Send all together (several accounts at once)
  var jobs = []; // one per account sending together: {account, profile, id, total, done, known, ...}
  var working = false;
  var run = null; // {account, profile, total, done, known}: what the button and panel show
  var polling = false; // one status loop at a time
  var misses = 0; // failed /status calls in a row
  var foreign = false; // the helper is busy with another account (or an old helper with anything)
  var freeTimer = 0;
  var said = null; // the quarter of progress last put in the live region
  var onEnd = null; // resolves the promise of the run nyroSendFor started
  var FREE_MS = 10000; // how often a busy helper is looked at again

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
      // Session storage is not trusted: the token only goes to the helper address this
      // page names, and the log only to a path on this site.
      var root = document.getElementById("autoread");
      var first = buttons()[0];
      var page = (root && root.dataset.url) || (first && first.dataset.helper) || "";
      var sends = (root && root.dataset.sends) || (first && first.dataset.sends) || "";
      // Both must equal what this page names exactly (no look at the characters: URL
      // parsing drops tabs and newlines, so a path that "looks" local can leave the site).
      if (box && page && sends && box.base === page && box.sends === sends) return box;
      if (box) saveRun(null);
    } catch (e) { /* none */ }
    return null;
  }
  // The account of a button, and whether the run on screen belongs to it. A run
  // seen on the helper (another tab) knows its account only by the busy profile.
  function accountOf(b) { return parseInt(b.dataset.account, 10) || 0; }
  function isOwn(b) {
    if (!run) return true;
    if (run.account) return run.account === accountOf(b);
    if (typeof run.profile === "string") return run.profile === (b.dataset.profile || "");
    // An older helper names no account: only the account in use is shown as sending
    // (#autoread knows it; without it the first Send now button is the page's own).
    var root = document.getElementById("autoread");
    var active = root ? parseInt(root.dataset.account, 10) || 0 : accountOf(buttons()[0]);
    return active === accountOf(b);
  }
  // Tells the other scripts (the account rows) that a run began, moved on or ended.
  function changed(state) {
    window.dispatchEvent(new CustomEvent("nyro:run-changed", { detail: { kind: "send", state: state } }));
  }
  function jobFor(account) {
    for (var i = 0; i < jobs.length; i += 1) if (jobs[i].account === account) return jobs[i];
    return null;
  }
  function jobWords(job) {
    return job.known && job.total ? "Sending " + Math.min(job.done, job.total) + " of " + job.total : "Sending\u2026";
  }
  function jobPercent(job) {
    return job.known && job.total ? Math.round((Math.min(job.done, job.total) / job.total) * 100) : 0;
  }
  function fillPercent() {
    return run && run.known && run.total ? Math.round((Math.min(run.done, run.total) / run.total) * 100) : 0;
  }
  // Draws the busy button and the progress panel on whatever is on the page now.
  // A tab change swaps the page body for a fresh "Send now", so this runs again
  // after every swap: the run itself never stopped.
  function paint() {
    var blocked = working || foreign || jobs.length > 0;
    buttons().forEach(function (b) {
      var job = jobFor(accountOf(b));
      var mine = !!job || (working && isOwn(b));
      if (blocked) {
        b.dataset.label = b.dataset.label || b.textContent;
        var words = job ? jobWords(job) : !mine ? "Nyro is busy"
          : run && run.known && run.total ? "Sending " + Math.min(run.done, run.total) + " of " + run.total : "Sending\u2026";
        if (b.textContent !== words) b.textContent = words;
      } else if (b.dataset.label) { b.textContent = b.dataset.label; delete b.dataset.label; }
      b.classList.toggle("is-filling", mine);
      if (mine) b.style.setProperty("--fill", (job ? jobPercent(job) : fillPercent()) + "%");
      else b.style.removeProperty("--fill");
      b.disabled = blocked;
    });
    onlyControls().forEach(function (b) { b.disabled = blocked; });
    document.querySelectorAll("[data-send-menu]").forEach(function (b) { b.disabled = blocked; });
    if (blocked) closeMenu();
    var first = buttons()[0];
    var ownPanel = working && (!first || isOwn(first)); // the panel tells of this account's run only
    document.querySelectorAll("[data-send-progress]").forEach(function (panel) {
      panel.hidden = !ownPanel;
      if (!ownPanel) return;
      var text = panel.querySelector("[data-send-progress-text]");
      var pct = panel.querySelector("[data-send-progress-pct]");
      var bar = panel.querySelector("[data-send-progress-bar]");
      var label, percent = "", quarter = -1;
      if (run && run.known && run.total) {
        var done = Math.min(run.done, run.total);
        var value = Math.round((done / run.total) * 100);
        label = "Sent " + done + " of " + run.total + " chats";
        percent = value + "%";
        quarter = Math.floor(value / 25);
        bar.value = value;
      } else {
        label = run && run.total ? "Sending to " + run.total + " chat" + (run.total === 1 ? "" : "s") + ". Still working\u2026" : "Sending\u2026";
        bar.removeAttribute("value"); // no count from Nyro yet: a moving bar
      }
      // The panel is a live region: it is only rewritten at the start and at each 25%.
      if (said === null || quarter !== said || !text.textContent) {
        if (text.textContent !== label) text.textContent = label;
        if (pct.textContent !== percent) pct.textContent = percent;
        said = quarter;
      }
    });
  }
  function busy(on) {
    working = on;
    said = null;
    if (!on) { run = null; polling = false; misses = 0; saveRun(null); }
    paint();
    changed(on ? "start" : "end");
  }
  function say(text, bad) { window.showToast(text, bad); }
  // A result carries `why` (Nyro's own words) only when there is something to say.
  function withWhy(result, why) {
    if (why) result.why = why;
    return result;
  }
  // The run nyroSendFor started is over: {ok, kind, sent, failed, why}.
  function endRun(result) {
    var done = onEnd;
    onEnd = null;
    if (done) done(result);
  }
  function give(kind, text, why) {
    busy(false);
    if (text) say(text, true);
    endRun(withWhy({ ok: false, kind: kind, sent: 0, failed: 0 }, why || text));
  }
  function fail(text) { give("error", text); }

  // The helper is busy with something that is not this button's account.
  function otherBusy(data, button) {
    if (!data) return false;
    var mine = (button && button.dataset.profile) || "";
    if ("busy" in data) return !!data.busy && typeof data.busy.profile === "string" && data.busy.profile !== mine;
    return !!(data.running || data.scanning); // an old helper: busy for every account
  }
  function setForeign(on) {
    clearTimeout(freeTimer);
    freeTimer = 0;
    foreign = on;
    if (on) freeTimer = setTimeout(recheck, FREE_MS);
    paint();
    if (!on) relabel();
  }
  // Looks again until the helper is free; any doubt (no helper) frees the button.
  function recheck() {
    freeTimer = 0;
    var tok = load();
    var first = buttons()[0];
    var base = first && first.dataset.helper;
    if (!tok || !base || working || jobs.length) { setForeign(false); return; }
    call(base, "GET", "/status", tok).then(function (res) {
      if (working) { setForeign(false); return; }
      setForeign(res.status === 200 && otherBusy(res.data, buttons()[0]));
    }, function () { setForeign(false); });
  }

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
    if (working || foreign || jobs.length) return;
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

  var LOG_WAITS = [1000, 3000, 9000]; // before each new try of the send log
  var REQUEST_MS = 60000; // a send log request with no answer by then is given up
  var LOG_LOST = "The site could not save the send log, so the Streaks page may not show what was just sent. Check TikTok before sending again.";
  // Posts what was sent. A network error or a 5xx is tried again. Resolves to the
  // site's answer; rejects when the log was not saved.
  function postSends(url, csrf, body, tries) {
    tries = tries || 0;
    // Every try of one log carries the same id, so the site saves it only once
    // even when its answer to an earlier try was lost.
    if (!tries) body.run = Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
    function again() {
      if (tries >= LOG_WAITS.length) throw new Error("send log not saved");
      return new Promise(function (resolve) { setTimeout(resolve, LOG_WAITS[tries]); })
        .then(function () { return postSends(url, csrf, body, tries + 1); });
    }
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, REQUEST_MS);
    return fetch(url, {
      method: "POST",
      signal: controller.signal,
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify(body)
    }).then(function (r) {
      clearTimeout(stop); // it answered
      if (r.status >= 500) return again();
      if (!r.ok) throw new Error("send log refused");
      return r.json(); // a sign-in page instead of JSON rejects here
    }, function () { clearTimeout(stop); return again(); });
  }
  window.nyroPostSends = postSends; // Settings (laptop.js) posts the same log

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

  // How a finished run went, for nyroSendFor. problem_kind says signin or check; an
  // older helper has none, so any problem text there counts as "check" (the safe side).
  function kindOf(last) {
    var problem = typeof last.problem === "string" ? last.problem : "";
    if (last.problem_kind === "signin" || last.problem_kind === "check") return last.problem_kind;
    if (!problem) return "";
    // Only the owner's own Stop is "stopped". Anything else with a problem text, such as
    // "Stopped after 3 tries in a row failed", is TikTok's doing and pauses the list.
    if (/^Stopped from the Settings page\.?$/i.test(problem.trim())) return "stopped";
    return "problem_kind" in last ? "error" : "check";
  }

  function finish(box, last) {
    polling = false;
    var sent = (last.sent_handles || []).length + (last.emoji_handles || []).length;
    var failed = (last.failed_handles || []).length;
    // The end is announced too: the panel says how far it got before it goes.
    if (run && run.total && (sent || failed)) {
      run = { account: run.account, profile: run.profile, total: run.total, done: Math.min(run.total, sent + failed), known: true };
      paint();
    }
    var which = "";
    var missing = [];
    var recorded = Promise.resolve();
    // Only the tab that started the run records it; one that merely watched does not.
    if (box && (sent || failed)) {
      recorded = postSends(box.sends, box.csrf,
        { account: box.account, sent: last.sent_handles || [], emoji: last.emoji_handles || [], failed: last.failed_handles || [], missing: missingHandles(last) }
      ).then(function (data) {
        var list = data && Array.isArray(data.failed_names) ? data.failed_names : [];
        if (list.length) which = " (" + names(list) + ")";
        missing = cleanMissing(data);
      }).catch(function () { say(LOG_LOST, true); });
    }
    // Still working (busy button, panel) until recorded and the page is refreshed.
    saveRun(null); // recorded below; a reload from here on must not record it twice
    recorded.then(refresh).catch(function () { /* the page note is missing only */ }).then(function () {
      busy(false);
      relabel();
      var kind = kindOf(last);
      // A stop this page asked for because the run took too long is not the owner's Stop.
      if (kind === "stopped" && box && box.stopped) kind = "check";
      endRun(withWhy({ ok: kind === "", kind: kind, sent: sent, failed: failed }, last.problem));
      if (!box) return; // another tab's run: nothing to announce here
      if (last.problem && !sent) say(last.problem, true);
      else if (last.problem) say("Sent to " + sent + (failed ? ", " + failed + " could not be sent" + which : "") + ". " + last.problem, true);
      else if (failed) say("Sent to " + sent + ", " + failed + " could not be sent" + which + ". Press Send now again to retry them; if they still fail, press Read chats on Settings.", true);
      else say("Sent \u{1F525} to " + sent + " chat" + (sent === 1 ? "" : "s") + ".");
      if (missing.length) showMissing(missing);
    });
  }

  // A run with no chat finished for this long is stuck: ask the helper to stop,
  // and if it still does not end, tell the owner instead of waiting forever.
  var STALL_MS = 10 * 60000, AFTER_STOP_MS = 60000;
  // Two looks this far apart mean the page or the laptop slept: that time is not
  // counted. (A hidden tab's timers can be a minute apart.)
  var ASLEEP_MS = 3 * 60000;
  // /status calls in a row with no answer before the run is given up: a minute or more.
  var MISS_LIMIT = 30;

  // Called on each "still running" answer. `at` is the box or job being watched.
  // True when it has gone STALL_MS with no chat finished.
  function stalled(at, p) {
    var now = Date.now();
    var done = p && typeof p.done === "number" ? p.done : 0;
    var moved = done > (at.reached || 0);
    if (moved) at.reached = done;
    if (!at.stopped && (moved || !at.deadline || now - (at.seen || now) > ASLEEP_MS)) at.deadline = now + STALL_MS;
    at.seen = now;
    return now > at.deadline;
  }

  function progress(p) {
    // Nyro version 20 and later reports how far it is
    if (p && typeof p.done === "number" && typeof p.total === "number" && p.total > 0) {
      run = { account: run ? run.account : 0, profile: run ? run.profile : undefined, total: p.total, done: p.done, known: true };
    }
  }

  function miss(box, tok) {
    misses += 1;
    if (misses >= MISS_LIMIT) fail("Lost contact with Nyro. Is the laptop awake and Nyro still running?");
    else poll(box, tok);
  }

  // `box` is null for a run another tab (or Settings) started: watched, not recorded.
  function poll(box, tok) {
    polling = true;
    var base = box ? box.base : watching;
    setTimeout(function () {
      call(base, "GET", "/status", tok).then(function (res) {
        if (res.status === 200 && res.data && res.data.running) {
          misses = 0;
          progress(res.data.progress);
          paint();
          changed("progress");
          if (box && box.count) { // only a run this tab started is ever stopped
            var stuck = stalled(box, res.data.progress);
            if (stuck && box.stopped) { fail("The send is stuck. Close the TikTok window, then press Send now again."); return; }
            if (stuck) {
              box.stopped = true;
              box.deadline = Date.now() + AFTER_STOP_MS;
              say("No chat has finished for 10 minutes. Stopping.", true);
              call(box.base, "POST", "/stop", tok).catch(function () { /* the next poll reports it */ });
            }
            saveRun(box);
          }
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
    adoptTogether();
    if (working || polling || jobs.length) return;
    var tok = load();
    var box = savedRun();
    var first = buttons()[0];
    var base = box ? box.base : first && first.dataset.helper;
    if (!tok || !base) return;
    if (box && !box.pending) {
      // This tab's run was accepted before the page was left: go on with it.
      working = true;
      run = { account: box.account || 0, total: box.count, done: 0, known: false };
      paint();
      changed("start");
      poll(box, tok);
      return;
    }
    call(base, "GET", "/status", tok).then(function (res) {
      if (working || polling) return;
      var data = res.status === 200 ? res.data : null;
      if (data && data.running) {
        working = true;
        watching = base;
        var busyProfile = data.busy && typeof data.busy.profile === "string" ? data.busy.profile : undefined;
        run = { account: box ? box.account || 0 : 0, profile: busyProfile, total: box ? box.count : 0, done: 0, known: false };
        progress(data.progress);
        paint();
        changed("start");
        poll(box, tok); // a pending box (this tab's own start) is still recorded
      } else {
        if (box) saveRun(null); // the start that left this box never reached the helper
        if (data && otherBusy(data, buttons()[0])) setForeign(true);
        else if (foreign && res.status === 200) setForeign(false);
      }
    }, function () { /* the helper is not running; stay quiet */ });
  }

  // Starts one send. `p`: {base, sends, csrf, account, profile, emoji, list}. Resolves
  // to {ok, kind, sent, failed} once it ended and its log was posted (see nyroSendFor).
  // `quiet`: a 409 (the helper is busy) is answered with kind "busy" and no toast.
  function startRun(p, quiet) {
    return new Promise(function (resolve) {
      if (working || jobs.length) { resolve({ ok: false, kind: "busy", sent: 0, failed: 0 }); return; }
      onEnd = resolve;
      var box = { base: p.base, sends: p.sends, csrf: p.csrf, account: p.account, count: p.list.length };
      var body = { dry_run: false, handles: p.list };
      if (p.profile) body.profile = p.profile; // another account's browser folder on the laptop
      if (p.emoji) body.emoji = true; // the fire emoji is the default message
      run = { account: p.account, profile: p.profile, total: p.list.length, done: 0, known: false };
      box.pending = true; // not accepted yet: a page load during the Allow prompt still shows it
      saveRun(box);
      busy(true);
      token(box.base).then(function (tok) {
        if (!tok) return;
        // A helper older than version 4 would quietly use the first account's login.
        var safe = p.profile ? call(box.base, "GET", "/status", tok).then(function (r) {
          return r.status === 200 && r.data && (r.data.version || 0) >= 4;
        }) : Promise.resolve(true);
        return safe.then(function (ok) {
          if (!ok) { fail("Nyro on this laptop is out of date for a second account. Open Settings and press Check Nyro, then Update."); return; }
          return call(box.base, "POST", "/run", tok, body).then(function (res) {
            if (res.status === 202) { say("Sending in the TikTok window. Leave it open."); delete box.pending; saveRun(box); poll(box, tok); return; }
            if (res.status === 403) { save(""); fail("Nyro no longer trusts this browser. Press Read chats on Settings."); }
            else if (res.status === 409) give("busy", quiet ? "" : "Nyro is busy with another run. Try again in a minute.");
            else if (res.status === 422 && res.data && res.data.missing) fail("Nyro on this laptop is out of date. Open Settings and press Check Nyro, then Update.");
            else fail((res.data && res.data.error) || "Nyro refused the request (it may be out of date: run the setup again).");
          }, function () {
            fail("Cannot reach Nyro on this laptop. Open Settings and press Check Nyro.");
          });
        }, function () {
          fail("Cannot reach Nyro on this laptop. Open Settings and press Check Nyro.");
        });
      });
    });
  }

  // ---- Send all together: several accounts at once, one job each ----
  // A job never touches the single-run state above (working, run, onEnd). It starts
  // its send with together: true, finds its own entry in /status "runs" by the id the
  // helper gave, and posts its own send log. It shows no toast unless the log could
  // not be saved: the account list announces, and the dashboard shows what was not found from the stored state.
  function boxOf(job) {
    return { base: job.base, sends: job.sends, csrf: job.csrf, account: job.account, profile: job.profile, count: job.count, id: job.id };
  }
  function saveJobs() {
    try {
      // A job being recorded is already out: a reload from here on must not record it twice.
      // A job still waiting for its id (the post to /run is on its way) is kept with id null.
      var list = jobs.filter(function (j) { return !j.recording; }).map(boxOf);
      if (list.length) window.sessionStorage.setItem(TOGETHER_KEY, JSON.stringify(list));
      else window.sessionStorage.removeItem(TOGETHER_KEY);
    } catch (e) { /* works without storage */ }
  }
  function savedJobs() {
    try {
      var list = JSON.parse(window.sessionStorage.getItem(TOGETHER_KEY) || "null");
      if (!Array.isArray(list)) return [];
      return list.filter(function (b) {
        return b && typeof b.base === "string" && typeof b.sends === "string" && (typeof b.id === "number" || b.id === null) &&
          typeof b.account === "number" && typeof b.count === "number";
      });
    } catch (e) { return []; }
  }
  function makeJob(box) {
    return {
      base: box.base, sends: box.sends, csrf: box.csrf || "", account: box.account, profile: typeof box.profile === "string" ? box.profile : "",
      count: box.count, id: typeof box.id === "number" ? box.id : null, total: box.count, done: 0, known: false,
      misses: 0, deadline: 0, reached: 0, seen: 0, stopped: false, recording: false, resolve: null
    };
  }
  // A job that ended without a log (refused, lost or stuck).
  function dropJob(job, kind, why) {
    var at = jobs.indexOf(job);
    if (at === -1) return;
    jobs.splice(at, 1);
    saveJobs();
    paint();
    changed("end");
    if (job.resolve) job.resolve(withWhy({ ok: false, kind: kind, sent: 0, failed: 0 }, why));
  }
  function completeJob(job, last) {
    var sent = (last.sent_handles || []).length + (last.emoji_handles || []).length;
    var failed = (last.failed_handles || []).length;
    var kind = kindOf(last);
    if (kind === "stopped" && job.stopped) kind = "check"; // our own stop for a stuck run, not the owner's
    job.recording = true;
    saveJobs();
    var recorded = Promise.resolve();
    if (sent || failed) {
      recorded = postSends(job.sends, job.csrf,
        { account: job.account, sent: last.sent_handles || [], emoji: last.emoji_handles || [], failed: last.failed_handles || [], missing: missingHandles(last) }
      ).catch(function () { say(LOG_LOST, true); });
    }
    recorded.then(function () {
      var at = jobs.indexOf(job);
      if (at !== -1) jobs.splice(at, 1);
      saveJobs();
      paint();
      changed("end");
      if (job.resolve) job.resolve(withWhy({ ok: kind === "", kind: kind, sent: sent, failed: failed }, last.problem));
      if (!jobs.length && (sent || failed)) refresh().catch(function () { /* the page note is missing only */ }).then(paint);
    });
  }
  function lostJob(job, tok) {
    job.misses += 1;
    if (job.misses >= MISS_LIMIT) dropJob(job, "error", "Lost contact with Nyro");
    else watchJob(job, tok);
  }
  function watchJob(job, tok) {
    setTimeout(function () {
      if (jobs.indexOf(job) === -1) return;
      call(job.base, "GET", "/status", tok).then(function (res) {
        if (jobs.indexOf(job) === -1) return;
        if (res.status === 403) { save(""); dropJob(job, "error", "Nyro no longer trusts this browser. Press Read chats on Settings"); return; }
        var entry = null;
        if (res.status === 200 && res.data && Array.isArray(res.data.runs)) {
          res.data.runs.forEach(function (x) { if (x && x.id === job.id) entry = x; });
        }
        if (!entry) { lostJob(job, tok); return; }
        if (entry.state === "running") {
          job.misses = 0;
          var p = entry.progress;
          if (p && typeof p.done === "number" && typeof p.total === "number" && p.total > 0) {
            job.total = p.total; job.done = p.done; job.known = true;
          }
          paint();
          changed("progress");
          var stuck = stalled(job, p);
          if (stuck && job.stopped) { dropJob(job, "error", "The send is stuck. Close the TikTok window"); return; }
          if (stuck) {
            job.stopped = true;
            job.deadline = Date.now() + AFTER_STOP_MS;
            call(job.base, "POST", "/stop", tok, { profile: job.profile }).catch(function () { /* the next poll reports it */ });
          }
          watchJob(job, tok);
          return;
        }
        if (entry.state === "done" && entry.last && typeof entry.last === "object") { completeJob(job, entry.last); return; }
        lostJob(job, tok);
      }, function () { if (jobs.indexOf(job) !== -1) lostJob(job, tok); });
    }, 2000);
  }
  // Takes up the jobs a reload or a new page left behind: each is recorded once.
  function adoptTogether() {
    var tok = load();
    if (!tok) return;
    var added = false;
    savedJobs().forEach(function (box) {
      if (jobs.some(function (j) {
        return j.base === box.base && (box.id === null ? j.account === box.account : j.id === box.id);
      })) return;
      var job = makeJob(box);
      jobs.push(job);
      added = true;
      if (job.id !== null) { watchJob(job, tok); return; }
      // The page went away before the helper's answer: find the run by its profile.
      call(job.base, "GET", "/status", tok).then(function (res) {
        if (jobs.indexOf(job) === -1 || job.id !== null) return;
        var entry = null;
        if (res.status === 200 && res.data && Array.isArray(res.data.runs)) {
          res.data.runs.forEach(function (x) {
            if (x && typeof x.id === "number" && x.profile === job.profile && (x.state === "running" || x.state === "done")) entry = x;
          });
        }
        if (!entry) { dropJob(job, "error"); return; }
        job.id = entry.id;
        saveJobs();
        watchJob(job, tok);
      }, function () { if (jobs.indexOf(job) !== -1 && job.id === null) dropJob(job, "error"); });
    });
    if (added) { paint(); changed("start"); }
  }
  // One account of Send all together. Resolves like startRun, with no toast.
  function startTogether(p) {
    return new Promise(function (resolve) {
      var tok = load();
      if (!tok) { resolve({ ok: false, kind: "error", sent: 0, failed: 0 }); return; }
      if (working || jobFor(p.account)) { resolve({ ok: false, kind: "busy", sent: 0, failed: 0 }); return; }
      var job = makeJob({ base: p.base, sends: p.sends, csrf: p.csrf, account: p.account, profile: p.profile, count: p.list.length });
      job.resolve = resolve;
      jobs.push(job);
      saveJobs(); // before the post: a reload mid-post still finds the job (id null)
      paint();
      changed("start");
      var body = { dry_run: false, handles: p.list, together: true };
      if (p.profile) body.profile = p.profile;
      if (p.emoji) body.emoji = true;
      call(job.base, "POST", "/run", tok, body).then(function (res) {
        if (res.status === 202 && res.data && typeof res.data.run === "number") {
          job.id = res.data.run;
          saveJobs();
          watchJob(job, tok);
          return;
        }
        if (res.status === 403) save("");
        dropJob(job, res.status === 409 ? "busy" : "error", res.status === 403 ? "Nyro no longer trusts this browser. Press Read chats on Settings" : (res.data && res.data.error) || "Nyro refused the request");
      }, function () { dropJob(job, "error", "Cannot reach Nyro on this laptop"); });
    });
  }

  // The Send now button: what to send comes from the button, read at the click.
  function start(button, only) {
    var list = only || handles(button);
    if (!list.length) { say("No streak chats to send to."); return; }
    startRun({
      base: button.dataset.helper,
      sends: button.dataset.sends,
      csrf: button.dataset.csrf,
      account: accountOf(button),
      profile: button.dataset.profile || "",
      emoji: button.dataset.emoji === "1",
      list: list
    }, false);
  }

  // For the all-accounts list: sends to `handles` for exactly this account, follows
  // the run to its end and posts the send log with that account. Resolves, after the
  // log was posted, to {ok, kind, sent, failed}. kind: "" (done), "signin" or "check"
  // (the run's problem_kind; "check" too for an older helper's problem text),
  // "busy" (the helper answered 409, or a send is already going here: nothing
  // started), "stopped", "error" (anything else that went wrong).
  window.nyroSendFor = function (opts) {
    var account = parseInt(opts && opts.account, 10) || 0;
    var list = opts && Array.isArray(opts.handles) ? opts.handles.filter(function (h) { return typeof h === "string"; }) : [];
    // The helper address, send-log address and token come from #autoread, which every
    // page has; the Send now button is only a fallback (a page may not draw one).
    var first = buttons()[0];
    var root = document.getElementById("autoread");
    var base = (root && root.dataset.url) || (first && first.dataset.helper) || "";
    var sends = (root && root.dataset.sends) || (first && first.dataset.sends) || "";
    var csrf = (root && root.dataset.csrf) || (first && first.dataset.csrf) || "";
    if (!account || !list.length || !base || !sends) return Promise.resolve({ ok: false, kind: "error", sent: 0, failed: 0 });
    var spec = {
      base: base,
      sends: sends,
      csrf: csrf,
      account: account,
      profile: opts && typeof opts.profile === "string" ? opts.profile : "",
      emoji: !!opts && opts.emoji === true,
      list: list
    };
    if (opts && opts.together === true) return startTogether(spec);
    return startRun(spec, true);
  };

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
