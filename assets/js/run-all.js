// Send or read every linked account, one after the other (dashboard).
// The page drives the list: for each account it asks send-all.js / autoread.js
// to do one account (window.nyroSendFor / window.nyroReadFor), waits a few
// seconds, then goes on. The laptop helper keeps its "one run at a time" rule;
// it has no list of accounts. The list is saved in localStorage so a reload
// offers Resume, but nothing ever starts by itself.
// Everything is written with textContent; nothing from the helper or the site
// becomes HTML.
(function () {
  "use strict";
  var ACCOUNT_GAP_MS = 5000; // pause between two accounts
  var BUSY_WAIT_MS = 10000; // a busy helper: wait, then try the same account again
  var BUSY_RETRIES = 3;
  var IDLE_POLL_MS = 10000; // /status while nothing of ours runs
  var RUN_POLL_MS = 2000; // /status while our list runs
  var LIST_WAITS = [1000, 3000, 9000]; // before each new try of an account's chat list
  var LIST_TIMEOUT_MS = 60000; // one with no answer by then is given up
  var MAX_AGE_MS = 12 * 60 * 60 * 1000; // an older saved list is dropped
  var TOKEN_KEY = "laptopHelperToken";
  var STORE_KEY = "nyroRunAll";
  var TOGETHER_KEY = "nyroRunTogether"; // "off" keeps Send all one account after the other
  var TOGETHER_MAX = 2; // accounts sending at once

  var run = null; // the list in this page: {kind, queue, index, accounts, done, paused, ...}
  var pending = null; // a saved, unfinished list offered as Resume
  var helper = null; // the last /status answer
  var statusText = "";
  var offering = false; // statusText is the Resume offer for a saved list (not an answer to a press)
  var inflight = false; // a /status call is out
  var again = false; // a change was seen while it was: look once more
  var unticked = {}; // pk -> true for accounts the owner unticked
  var timer = 0;

  function all(selector) { return Array.prototype.slice.call(document.querySelectorAll(selector)); }
  function sleep(ms) { return new Promise(function (resolve) { setTimeout(resolve, ms); }); }
  function autoread() { return document.getElementById("autoread"); }
  function base() { var node = autoread(); return node ? node.dataset.url || "" : ""; }
  function token() {
    try { return window.localStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; }
  }
  function setText(node, text) { if (node && node.textContent !== text) node.textContent = text; }

  function call(url, method, path, tok, seconds) {
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, (seconds || 6) * 1000);
    var options = { method: method, signal: controller.signal, headers: {} };
    if (tok) options.headers.Authorization = "Bearer " + tok;
    return fetch(url + path, options)
      .then(function (r) {
        return r.text().then(function (text) {
          var data = null;
          try { data = text ? JSON.parse(text) : null; } catch (e) { /* not JSON */ }
          return { status: r.status, data: data };
        });
      })
      .finally(function () { clearTimeout(stop); });
  }

  // ---- the saved list ----
  function persist() {
    try {
      if (!run || run.ended || run.finished) { window.localStorage.removeItem(STORE_KEY); return; }
      window.localStorage.setItem(STORE_KEY, JSON.stringify({
        kind: run.kind, queue: run.queue, index: run.index, paused: !!run.paused, savedAt: Date.now()
      }));
    } catch (e) { /* works without storage */ }
  }
  function forget() { try { window.localStorage.removeItem(STORE_KEY); } catch (e) { /* none */ } }
  function loadSaved() {
    var record = null;
    try { record = JSON.parse(window.localStorage.getItem(STORE_KEY) || "null"); } catch (e) { record = null; }
    if (!record) return null;
    var ok = (record.kind === "send" || record.kind === "read") && Array.isArray(record.queue) &&
      record.queue.every(function (n) { return typeof n === "number"; }) &&
      typeof record.index === "number" && record.index >= 0 && record.index < record.queue.length &&
      typeof record.savedAt === "number" && Date.now() - record.savedAt < MAX_AGE_MS;
    if (!ok) { forget(); return null; }
    return record;
  }

  // ---- accounts on the page ----
  function picks() { return all("[data-run-all-pick]"); }
  function pickInfo(box) {
    var label = document.querySelector('label[for="' + box.id + '"]');
    return { pk: parseInt(box.value, 10), profile: box.dataset.profile || "", label: label ? label.textContent : "Account" };
  }
  function accountsOf(pks) {
    var known = {};
    picks().forEach(function (box) { var info = pickInfo(box); known[info.pk] = info; });
    var out = {};
    pks.forEach(function (pk) { if (known[pk]) out[pk] = known[pk]; });
    return out;
  }

  // ---- what the page shows ----
  function live() { return !!(run && run.running); }
  function paused() { return !!(run && run.paused && !run.running && !run.ended); }

  // The one polite live region lives in the page frame (base.html), outside #main, so
  // it survives a swap and works on every page. It is looked up each time.
  function announce(text) {
    all("[data-run-all-live]").forEach(function (node) { node.textContent = text; });
  }
  function setStatus(text) {
    statusText = text;
    offering = false;
    paintStatus();
  }
  // A message the owner must hear (a refused start, a retry): shown and announced.
  function warn(text) {
    setStatus(text);
    announce(text);
  }
  // The helper has a run of its own going: the list buttons wait, and say so.
  function helperBusy() {
    return !live() && !!helper && !!(helper.busy || helper.running || helper.scanning);
  }
  function paintStatus() {
    var note = helperBusy() ? "Nyro is busy with a run. Send all, Read all and Resume wait until it ends." : "";
    var text = statusText && note ? statusText + " " + note : statusText || note;
    var signin = paused() && run.pauseKind === "signin";
    all("[data-run-all-status]").forEach(function (node) {
      setText(node.querySelector("[data-run-all-status-text]") || node, text);
      node.hidden = !text;
      var link = node.querySelector("[data-run-all-signin]");
      if (link) link.hidden = !signin;
    });
  }
  // Buttons that cannot act now stay focusable (aria-disabled), so focus is not lost.
  function setOff(button, off) {
    if (off) button.setAttribute("aria-disabled", "true");
    else button.removeAttribute("aria-disabled");
  }

  function paintControls() {
    var boxes = picks();
    var running = live();
    all("[data-run-all]").forEach(function (box) { box.hidden = boxes.length < 2; });
    boxes.forEach(function (box) {
      var pk = parseInt(box.value, 10);
      box.checked = running || (run && !run.ended && !run.finished && run.paused) ? run.queue.indexOf(pk) !== -1 : !unticked[pk];
      box.disabled = running;
    });
    var any = boxes.some(function (box) { return box.checked; });
    var wait = helperBusy();
    all("[data-send-all-accounts]").forEach(function (b) {
      setText(b, running ? "Stop all" : "Send all");
      b.classList.toggle("line", running);
      setOff(b, !running && (!any || wait));
    });
    all("[data-read-all-accounts]").forEach(function (b) { setOff(b, running || wait); });
    var resumable = !running && (paused() || (!run && !!pending));
    all("[data-run-all-resume]").forEach(function (b) { b.hidden = !resumable; setOff(b, wait); });
  }

  function rowParts(row) {
    var pk = parseInt(row.dataset.accountRow, 10);
    var profile = row.dataset.profile || "";
    var linked = row.dataset.linked === "1";
    var ringValue = 0, spin = false, show = false, caution = false, text = linked ? "Ready" : "Not connected";
    var warm = null;
    if (helper && Array.isArray(helper.warm)) {
      helper.warm.forEach(function (w) { if (w && (w.profile || "") === profile) warm = w; });
    }
    var busy = helper && helper.busy && (helper.busy.profile || "") === profile ? helper.busy : null;
    var progress = helper && helper.progress;
    if (helper && Array.isArray(helper.runs)) {
      // Several sends can go at once: each row reads its own account's entry.
      var mine = null;
      helper.runs.forEach(function (x) { if (x && x.state === "running" && (x.profile || "") === profile) mine = x; });
      if (!(busy && busy.kind === "read")) busy = null;
      if (mine) { busy = { kind: mine.kind || "send", profile: profile }; progress = mine.progress; }
    }
    var oldHelper = helper && !("busy" in helper) && (helper.running || helper.scanning);

    var finished = false;
    if (paused() && run.queue[run.index] === pk) {
      text = run.pauseKind === "signin" ? "Needs sign-in" : "Paused: " + shortReason(run.pauseKind);
      caution = true;
    } else if (busy && busy.kind === "send") {
      var p = progress;
      show = true;
      if (p && typeof p.done === "number" && typeof p.total === "number" && p.total > 0) {
        text = "Sending " + Math.min(p.done, p.total) + " of " + p.total;
        ringValue = Math.min(p.done, p.total) / p.total;
      } else { text = "Sending"; spin = true; }
    } else if (busy && busy.kind === "read") {
      text = "Reading"; spin = true; show = true;
    } else if (oldHelper) {
      text = "Nyro is busy";
    } else if (run && run.done[pk]) {
      text = run.done[pk]; ringValue = 1; show = true; finished = true;
    } else if (run && !run.ended && !run.finished && (run.current === pk || (run.currents && run.currents[pk]))) {
      text = run.kind === "send" ? "Sending" : "Reading"; spin = true; show = true;
    } else if (run && !run.ended && !run.finished && run.queue.indexOf(pk) >= run.index && run.queue.indexOf(pk) !== -1) {
      text = "Waiting";
    } else if (warm && warm.problem === "signin") {
      text = "Needs sign-in"; caution = true;
    } else if (warm && warm.state === "ready") {
      text = "Ready";
    }
    return { text: text, ring: ringValue, spin: spin, show: show, finished: finished, caution: caution };
  }

  function paintRows() {
    all("[data-account-row]").forEach(function (row) {
      var parts = rowParts(row);
      setText(row.querySelector("[data-account-status]"), parts.text);
      row.classList.toggle("is-warn", parts.caution);
      var ring = row.querySelector("[data-account-ring]");
      if (ring) {
        var bar = ring.querySelector(".acct-ring-bar");
        if (bar) bar.style.strokeDashoffset = String(100 - Math.round(parts.ring * 100));
        ring.classList.toggle("is-spin", parts.spin);
        // An idle ring would look like a radio button: it shows only while sending, reading or finished.
        ring.classList.toggle("is-on", parts.show);
        ring.classList.toggle("is-done", parts.finished);
      }
    });
  }

  function paint() { paintControls(); paintRows(); paintStatus(); }

  function shortReason(kind) {
    if (kind === "check") return "check TikTok";
    if (kind === "busy") return "Nyro is busy";
    if (kind === "mismatch") return "reload the page";
    return "did not finish";
  }
  function pauseReason(kind, label) {
    if (kind === "signin") return label + " needs to sign in again";
    if (kind === "check") return "check the TikTok window for " + label;
    if (kind === "busy") return "Nyro is busy";
    if (kind === "mismatch") return label + " is not the account the site expects. Reload this page, then press Resume";
    return label + " did not finish";
  }

  // ---- the helper, for the rows ----
  function pollOnce() {
    var url = base(), tok = token();
    if (!url || !tok || !document.querySelector("[data-account-row]")) return Promise.resolve();
    // One call at a time; a change that comes while it is out gets one more look after it.
    if (inflight) { again = true; return Promise.resolve(); }
    inflight = true;
    return call(url, "GET", "/status", tok).then(function (res) {
      if (res.status === 200 && res.data) { helper = res.data; paint(); }
    }, function () { /* the rows keep what they show */ }).then(function () {
      inflight = false;
      if (again) { again = false; return pollOnce(); }
    });
  }
  function schedule() {
    clearTimeout(timer);
    var fast = live();
    timer = setTimeout(function () {
      if (fast || document.visibilityState === "visible") pollOnce().then(schedule);
      else schedule();
    }, fast ? RUN_POLL_MS : IDLE_POLL_MS);
  }

  // Can this helper do what is asked? Says why not, and starts nothing.
  function preflight(kind) {
    var url = base(), tok = token();
    if (!url || !tok) {
      warn("Nyro is not connected to this browser. Open Settings and press Check Nyro.");
      return Promise.resolve(false);
    }
    return call(url, "GET", "/status", tok).then(function (res) {
      var d = res.data;
      if (res.status !== 200 || !d) { warn("Nyro did not answer. Open Settings and press Check Nyro."); return false; }
      helper = d;
      if (!(kind === "send" ? d.can_send : d.can_scan)) {
        warn("Nyro on this laptop cannot do this yet. Open Settings and press Check Nyro, then Update.");
        return false;
      }
      return true;
    }, function () {
      warn("Cannot reach Nyro on this laptop. Open Settings and press Check Nyro.");
      return false;
    });
  }

  // ---- the list ----
  function dead(r) { return run !== r || r.ended; }

  // The site's answer for one account (what it is called, its folder on the laptop, its
  // chats). The address comes from #autoread, which every page has, so a page with no
  // dashboard controls (another tab, an account that is not linked) can go on with a list.
  function getList(pk) {
    var node = autoread();
    var template = node ? node.dataset.sendList || "" : "";
    if (!template) return Promise.resolve(null);
    var url = template.replace(/\/0\/$/, "/" + pk + "/");
    // A network error, no answer or a 5xx is tried again; a refusal is not.
    function ask(tries) {
      function again() {
        if (tries >= LIST_WAITS.length) return null;
        return sleep(LIST_WAITS[tries]).then(function () { return ask(tries + 1); });
      }
      var controller = new AbortController();
      var stop = setTimeout(function () { controller.abort(); }, LIST_TIMEOUT_MS);
      return fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" }, signal: controller.signal })
        .then(function (r) {
          clearTimeout(stop);
          if (r.status >= 500) return again();
          return r.ok ? r.json().catch(function () { return null; }) : null;
        }, function () { clearTimeout(stop); return again(); });
    }
    return ask(0).then(function (data) { return data && Array.isArray(data.handles) ? data : null; });
  }

  function pause(r, kind, label, detail) {
    r.paused = true; r.running = false; r.pauseKind = kind; r.current = 0; r.currents = {}; r.reserved = {}; r.pausedAt = Date.now();
    persist();
    var why = pauseReason(kind, label);
    // What Nyro said went wrong, so the owner is not left with only "did not finish".
    var said = (detail || "").trim().replace(/\.+$/, "");
    if (said) why += ": " + said;
    announce("Paused: " + why);
    setStatus("Paused: " + why + ". Press Resume to carry on from there.");
    paint();
    schedule();
  }

  // The folder on the laptop comes from the page's checkbox; the site's answer says what
  // it should be. If the two differ the page is out of date: nothing is sent or read.
  // What a fresh list says about an account: an answer that ends it, or null to go on.
  function vet(r, a, list) {
    if (!list) return { pause: "error" };
    if (typeof list.profile !== "string" || list.profile !== a.profile) return { pause: "mismatch" };
    if (!list.linked) return { text: "Not connected", skipped: true };
    if (r.kind === "send" && !list.handles.length) return { text: "Nothing to send", skipped: true };
    return null;
  }

  function oneAccount(r, a) {
    return getList(a.pk).then(function (list) {
      if (dead(r)) return { dead: true };
      // A pause was asked for while the list came: this account waits for Resume.
      if (r.together && r.pauseAt) return { left: true };
      var out = vet(r, a, list);
      if (out) return out;
      announce(r.kind === "send" ? "Sending to " + a.label : "Reading " + a.label);
      r.current = a.pk;
      if (r.together) {
        // This account really starts now: it holds a slot, and the next one may be lined up.
        r.currents[a.pk] = true;
        delete r.reserved[a.pk];
        r.lastEvent = Date.now();
      }
      paintRows();
      if (r.together) setTimeout(function () { pump(r); }, 0);
      return attempt(r, a, list, 0);
    });
  }

  function attempt(r, a, info, tries) {
    var act = r.kind === "send"
      ? function () { return window.nyroSendFor({ account: a.pk, profile: info.profile, handles: info.handles, emoji: !!info.emoji, together: r.together === true }); }
      : function () { return window.nyroReadFor({ account: a.pk, profile: info.profile }); };
    var result;
    try { result = Promise.resolve(act()); } catch (e) { result = Promise.resolve({ ok: false, kind: "error" }); }
    return result.catch(function () { return { ok: false, kind: "error" }; }).then(function (res) {
      if (dead(r)) return { dead: true };
      var kind = (res && res.kind) || "";
      if (kind === "busy") {
        if (tries >= BUSY_RETRIES) return { pause: "busy" };
        warn("Nyro is busy. Trying " + a.label + " again in a few seconds.");
        return sleep(BUSY_WAIT_MS).then(function () {
          if (dead(r)) return { dead: true };
          // Look again: a send adopted meanwhile must not be sent twice.
          return getList(a.pk).then(function (fresh) {
            if (dead(r)) return { dead: true };
            if (r.together && r.pauseAt) return { left: true };
            return vet(r, a, fresh) || attempt(r, a, fresh, tries + 1);
          });
        });
      }
      if (kind === "signin") return { pause: kind };
      if (kind === "check") return { pause: kind, why: res && typeof res.why === "string" ? res.why : "" };
      if (kind === "stopped") return { stopped: true };
      if (kind !== "") return { pause: "error", why: res && typeof res.why === "string" ? res.why : "" };
      if (r.kind === "send") {
        var failed = res && typeof res.failed === "number" ? res.failed : 0;
        return { text: failed ? "Sent, " + failed + " not sent" : "Sent" };
      }
      return { text: "Done" };
    });
  }

  function step(r, first) {
    if (dead(r)) return;
    if (r.index >= r.queue.length) {
      r.running = false; r.finished = true; r.current = 0;
      forget();
      announce("All done");
      setStatus("All done");
      paint();
      schedule();
      return;
    }
    var gap = first ? Promise.resolve() : sleep(ACCOUNT_GAP_MS);
    gap.then(function () {
      if (dead(r)) return null;
      var pk = r.queue[r.index];
      return oneAccount(r, r.accounts[pk]).then(function (out) {
        if (dead(r) || out.dead) return;
        var a = r.accounts[pk];
        if (out.pause) { pause(r, out.pause, a.label, out.why); return; }
        if (out.stopped) { end(r, "Stopped"); return; }
        r.done[pk] = out.text;
        r.current = 0;
        r.index += 1;
        persist();
        // The last account is announced by "All done"; two texts in a row would hide the first.
        if (!out.skipped && r.index < r.queue.length) announce("Finished " + a.label);
        paintRows();
        step(r, false);
      });
    });
  }

  // ---- two accounts at once (send only; Read all and an older helper use step) ----
  function togetherOn() {
    var off = false;
    try { off = window.localStorage.getItem(TOGETHER_KEY) === "off"; } catch (e) { /* on */ }
    return !off && !!helper && helper.can_send_together === true;
  }
  function firstOpen(r) {
    for (var i = r.from; i < r.queue.length; i += 1) if (!(r.queue[i] in r.done)) return i;
    return r.queue.length;
  }
  function count(map) { return Object.keys(map).length; }

  // Starts what can start: up to TOGETHER_MAX accounts, in queue order, ACCOUNT_GAP_MS
  // apart. After a pause was asked for nothing new starts; when the running ones have
  // ended the list pauses on the first account (in queue order) that needs it.
  function pump(r) {
    if (dead(r) || !r.running) return;
    if (r.pauseAt) {
      if (!count(r.currents) && !count(r.reserved)) {
        var at = r.pauseAt;
        r.pauseAt = null;
        r.index = firstOpen(r);
        pause(r, at.kind, at.label, at.why);
      }
      return;
    }
    if (count(r.reserved)) return; // one account is being lined up at a time
    var next = 0;
    for (var i = r.from; i < r.queue.length && !next; i += 1) {
      var pk = r.queue[i];
      if (!(pk in r.done) && !r.currents[pk]) next = pk;
    }
    if (!next) {
      if (!count(r.currents)) {
        r.running = false; r.finished = true; r.current = 0; r.index = r.queue.length;
        forget();
        announce("All done");
        setStatus("All done");
        paint();
        schedule();
      }
      return;
    }
    if (count(r.currents) >= TOGETHER_MAX) return;
    r.reserved[next] = true;
    var wait = r.lastEvent + ACCOUNT_GAP_MS - Date.now();
    (wait > 0 ? sleep(wait) : Promise.resolve()).then(function () {
      if (dead(r) || r.pauseAt) { delete r.reserved[next]; pump(r); return null; }
      return oneAccount(r, r.accounts[next]).then(function (out) {
        if (dead(r) || out.dead) return;
        var a = r.accounts[next];
        delete r.reserved[next];
        delete r.currents[next];
        r.lastEvent = Date.now();
        if (out.left) { pump(r); return; }
        if (out.pause) {
          var place = r.queue.indexOf(next);
          if (!r.pauseAt || place < r.queue.indexOf(r.pauseAt.pk)) r.pauseAt = { pk: next, kind: out.pause, label: a.label, why: out.why };
          pump(r);
          return;
        }
        if (out.stopped) { end(r, "Stopped"); return; }
        r.done[next] = out.text;
        r.index = firstOpen(r);
        persist();
        if (!out.skipped && r.index < r.queue.length) announce("Finished " + a.label);
        paintRows();
        pump(r);
      });
    });
  }

  function end(r, text) {
    r.ended = true; r.running = false; r.current = 0; r.currents = {}; r.reserved = {};
    forget();
    announce(text);
    setStatus(text);
    paint();
    schedule();
  }

  function drive(r) {
    run = r; pending = null;
    r.running = true; r.paused = false; r.pauseKind = ""; r.ended = false;
    // Together or one after the other is decided once per start, from what the helper said.
    r.together = r.kind === "send" && togetherOn();
    r.currents = {}; r.reserved = {}; r.pauseAt = null; r.lastEvent = 0; r.from = r.index;
    persist();
    setStatus("");
    paint();
    pollOnce();
    schedule();
    if (r.together) pump(r);
    else step(r, true);
  }

  function begin(kind) {
    if (live()) return;
    // The order shown on the page (the accounts' own order), the same for the rows and the run.
    var chosen = picks().map(pickInfo).filter(function (a) {
      return kind === "read" || !unticked[a.pk];
    });
    if (!chosen.length) { warn("Tick at least one account."); return; }
    preflight(kind).then(function (ok) {
      if (!ok || live()) return;
      var accounts = {};
      chosen.forEach(function (a) { accounts[a.pk] = a; });
      drive({
        kind: kind, queue: chosen.map(function (a) { return a.pk; }), index: 0,
        accounts: accounts, done: {}, paused: false, pauseKind: "", running: false, ended: false, finished: false, current: 0
      });
    });
  }

  function resume() {
    if (live()) return;
    var r = run;
    var kind = r && !r.ended ? r.kind : pending && pending.kind;
    if (!kind) return;
    // The 12 hours are counted again here: a page left open for a day must not start a stale list.
    var since = r && !r.ended ? r.pausedAt : pending.savedAt;
    if (typeof since === "number" && Date.now() - since >= MAX_AGE_MS) {
      run = null; pending = null; forget();
      warn("That list is more than 12 hours old, so it was dropped. Press Send all or Read all to start again.");
      paint();
      return;
    }
    preflight(kind).then(function (ok) {
      if (!ok || live()) return;
      if (!r || r.ended) {
        var queue = pending.queue.slice(), index = pending.index;
        var accounts = accountsOf(queue);
        // Accounts that are gone from the page are dropped; the place in the list is kept.
        var keep = [], newIndex = 0;
        queue.forEach(function (pk, i) {
          if (!accounts[pk]) return;
          if (i < index) newIndex += 1;
          keep.push(pk);
        });
        if (newIndex >= keep.length) { pending = null; forget(); warn("Nothing left to resume."); paint(); return; }
        r = { kind: kind, queue: keep, index: newIndex, accounts: accounts, done: {}, paused: false, pauseKind: "", running: false, ended: false, finished: false, current: 0 };
      }
      drive(r);
    });
  }

  function stopAll() {
    var r = run;
    if (!r || !r.running) return;
    var url = base(), tok = token();
    if (url && tok) call(url, "POST", "/stop", tok).catch(function () { /* the list ends here either way */ });
    end(r, "Stopped");
  }

  // ---- a saved list from before a reload: offered, never started ----
  // Resume is only drawn on the dashboard. On a page with no account list the text is
  // general; the dashboard draws it again with the names when it is swapped in.
  function offer(text) {
    statusText = text;
    offering = true;
  }
  function offerSaved() {
    var record = loadSaved();
    if (!record) {
      pending = null;
      if (offering) { statusText = ""; offering = false; }
      return;
    }
    pending = record;
    var names = [];
    var known = accountsOf(record.queue);
    record.queue.forEach(function (pk, i) { if (i >= record.index && known[pk]) names.push(known[pk].label); });
    if (!names.length) {
      if (picks().length) {
        pending = null; forget();
        if (offering) { statusText = ""; offering = false; }
        return;
      }
      offer("Not finished: an earlier " + (record.kind === "send" ? "Send all" : "Read all") + " stopped part way. Open the dashboard and press Resume to carry on.");
      return;
    }
    offer("Not finished: " + names.join(", ") + " still to " + (record.kind === "send" ? "send to" : "read") + ". Press Resume to carry on.");
  }

  document.addEventListener("click", function (event) {
    if (!event.target.closest) return;
    var control = event.target.closest("[data-send-all-accounts], [data-read-all-accounts], [data-run-all-resume]");
    if (!control || control.getAttribute("aria-disabled") === "true") return;
    if (control.hasAttribute("data-send-all-accounts")) { if (live()) stopAll(); else begin("send"); }
    else if (control.hasAttribute("data-read-all-accounts")) begin("read");
    else resume();
  });
  document.addEventListener("change", function (event) {
    var box = event.target.closest && event.target.closest("[data-run-all-pick]");
    if (!box) return;
    // While a list runs or waits to be resumed the ticks show the list: a change snaps back.
    if (live() || paused()) { paintControls(); return; }
    var pk = parseInt(box.value, 10);
    if (box.checked) delete unticked[pk]; else unticked[pk] = true;
    paintControls();
  });
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") { pollOnce(); schedule(); }
  });
  // The page body is swapped on a tab change or an account switch: draw again
  // from what this script remembers. The list itself never stops for a swap.
  function redraw() {
    if (!run && (!pending || offering)) offerSaved();
    paint();
  }
  document.addEventListener("htmx:afterSwap", redraw);
  document.addEventListener("htmx:afterSettle", redraw);
  window.addEventListener("nyro:account-changed", redraw);
  // send-all.js and autoread.js say when a run begins, moves on or ends (Send now, Read
  // now, or a run of this list): the rows look at the helper again at once.
  window.addEventListener("nyro:run-changed", function () { pollOnce(); });

  offerSaved();
  paint();
  pollOnce();
  schedule();

  window.nyroRunAll = {
    state: function () {
      return run ? {
        kind: run.kind, queue: run.queue.slice(), index: run.index, paused: !!run.paused,
        running: !!run.running, ended: !!run.ended, finished: !!run.finished, done: JSON.parse(JSON.stringify(run.done))
      } : null;
    }
  };
})();
