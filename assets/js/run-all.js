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
  var MAX_AGE_MS = 12 * 60 * 60 * 1000; // an older saved list is dropped
  var TOKEN_KEY = "laptopHelperToken";
  var STORE_KEY = "nyroRunAll";

  var run = null; // the list in this page: {kind, queue, index, accounts, done, paused, ...}
  var pending = null; // a saved, unfinished list offered as Resume
  var helper = null; // the last /status answer
  var statusText = "";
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
  // The account in use first, then the others by number.
  function ordered(list) {
    var node = autoread();
    var active = node ? parseInt(node.dataset.account, 10) : 0;
    return list.slice().sort(function (a, b) {
      if (a.pk === active) return -1;
      if (b.pk === active) return 1;
      return a.pk - b.pk;
    });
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

  function announce(text) {
    all("[data-run-all-live]").forEach(function (node) { node.textContent = text; });
  }
  function setStatus(text) {
    statusText = text;
    paintStatus();
  }
  function paintStatus() {
    all("[data-run-all-status]").forEach(function (node) {
      setText(node, statusText);
      node.hidden = !statusText;
    });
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
    all("[data-send-all-accounts]").forEach(function (b) {
      setText(b, running ? "Stop all" : "Send all");
      b.disabled = !running && !any;
    });
    all("[data-read-all-accounts]").forEach(function (b) { b.disabled = running; });
    var resumable = !running && (paused() || (!run && !!pending));
    all("[data-run-all-resume]").forEach(function (b) { b.hidden = !resumable; b.disabled = running; });
  }

  function rowParts(row) {
    var pk = parseInt(row.dataset.accountRow, 10);
    var profile = row.dataset.profile || "";
    var linked = row.dataset.linked === "1";
    var ringValue = 0, spin = false, text = linked ? "Ready" : "Not connected";
    var warm = null;
    if (helper && Array.isArray(helper.warm)) {
      helper.warm.forEach(function (w) { if (w && (w.profile || "") === profile) warm = w; });
    }
    var busy = helper && helper.busy && (helper.busy.profile || "") === profile ? helper.busy : null;
    var oldHelper = helper && !("busy" in helper) && (helper.running || helper.scanning);

    if (paused() && run.queue[run.index] === pk) {
      text = run.pauseKind === "signin" ? "Needs sign-in" : "Paused: " + shortReason(run.pauseKind);
    } else if (busy && busy.kind === "send") {
      var p = helper.progress;
      if (p && typeof p.done === "number" && typeof p.total === "number" && p.total > 0) {
        text = "Sending " + Math.min(p.done, p.total) + " of " + p.total;
        ringValue = Math.min(p.done, p.total) / p.total;
      } else { text = "Sending"; spin = true; }
    } else if (busy && busy.kind === "read") {
      text = "Reading"; spin = true;
    } else if (oldHelper) {
      text = "Nyro is busy";
    } else if (run && run.done[pk]) {
      text = run.done[pk]; ringValue = 1;
    } else if (run && !run.ended && !run.finished && run.current === pk) {
      text = run.kind === "send" ? "Sending" : "Reading"; spin = true;
    } else if (run && !run.ended && !run.finished && run.queue.indexOf(pk) >= run.index && run.queue.indexOf(pk) !== -1) {
      text = "Waiting";
    } else if (warm && warm.problem === "signin") {
      text = "Needs sign-in";
    } else if (warm && warm.state === "ready") {
      text = "Ready";
    }
    return { text: text, ring: ringValue, spin: spin };
  }

  function paintRows() {
    all("[data-account-row]").forEach(function (row) {
      var parts = rowParts(row);
      setText(row.querySelector("[data-account-status]"), parts.text);
      var ring = row.querySelector("[data-account-ring]");
      if (ring) {
        var bar = ring.querySelector(".acct-ring-bar");
        if (bar) bar.style.strokeDashoffset = String(100 - Math.round(parts.ring * 100));
        ring.classList.toggle("is-spin", parts.spin);
      }
    });
  }

  function paint() { paintControls(); paintRows(); paintStatus(); }

  function shortReason(kind) {
    if (kind === "check") return "check TikTok";
    if (kind === "busy") return "Nyro is busy";
    return "did not finish";
  }
  function pauseReason(kind, label) {
    if (kind === "signin") return label + " needs to sign in again";
    if (kind === "check") return "check the TikTok window for " + label;
    if (kind === "busy") return "Nyro is busy";
    return label + " did not finish";
  }

  // ---- the helper, for the rows ----
  function pollOnce() {
    var url = base(), tok = token();
    if (!url || !tok || !document.querySelector("[data-account-row]")) return Promise.resolve();
    return call(url, "GET", "/status", tok).then(function (res) {
      if (res.status === 200 && res.data) { helper = res.data; paintRows(); }
    }, function () { /* the rows keep what they show */ });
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
      setStatus("Nyro is not connected to this browser. Open Settings and press Check Nyro.");
      return Promise.resolve(false);
    }
    return call(url, "GET", "/status", tok).then(function (res) {
      var d = res.data;
      if (res.status !== 200 || !d) { setStatus("Nyro did not answer. Open Settings and press Check Nyro."); return false; }
      helper = d;
      if (!(kind === "send" ? d.can_send : d.can_scan)) {
        setStatus("Nyro on this laptop cannot do this yet. Open Settings and press Check Nyro, then Update.");
        return false;
      }
      return true;
    }, function () {
      setStatus("Cannot reach Nyro on this laptop. Open Settings and press Check Nyro.");
      return false;
    });
  }

  // ---- the list ----
  function dead(r) { return run !== r || r.ended; }

  function getList(pk) {
    var button = document.querySelector("[data-send-list]");
    var template = button ? button.dataset.sendList : "";
    if (!template) return Promise.resolve(null);
    var url = template.replace(/\/0\/$/, "/" + pk + "/");
    return fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) { return data && Array.isArray(data.handles) ? data : null; }, function () { return null; });
  }

  function pause(r, kind, label) {
    r.paused = true; r.running = false; r.pauseKind = kind; r.current = 0;
    persist();
    var why = pauseReason(kind, label);
    announce("Paused: " + why);
    setStatus("Paused: " + why + ". Press Resume to carry on from there.");
    paint();
    schedule();
  }

  function oneAccount(r, a) {
    var info = null;
    var start = r.kind === "send"
      ? getList(a.pk).then(function (list) {
        if (dead(r)) return null;
        if (!list) return { pause: "error" };
        if (!list.linked || !list.handles.length) return { text: "Nothing to send", skipped: true };
        info = list;
        return null;
      })
      : Promise.resolve(null);
    return start.then(function (early) {
      if (dead(r)) return { dead: true };
      if (early) return early;
      announce(r.kind === "send" ? "Sending to " + a.label : "Reading " + a.label);
      r.current = a.pk;
      paintRows();
      return attempt(r, a, info, 0);
    });
  }

  function attempt(r, a, info, tries) {
    var act = r.kind === "send"
      ? function () { return window.nyroSendFor({ account: a.pk, profile: a.profile, handles: info.handles, emoji: !!info.emoji }); }
      : function () { return window.nyroReadFor({ account: a.pk, profile: a.profile }); };
    var result;
    try { result = Promise.resolve(act()); } catch (e) { result = Promise.resolve({ ok: false, kind: "error" }); }
    return result.catch(function () { return { ok: false, kind: "error" }; }).then(function (res) {
      if (dead(r)) return { dead: true };
      var kind = (res && res.kind) || "";
      if (kind === "busy") {
        if (tries >= BUSY_RETRIES) return { pause: "busy" };
        setStatus("Nyro is busy. Trying " + a.label + " again in a few seconds.");
        return sleep(BUSY_WAIT_MS).then(function () {
          if (dead(r)) return { dead: true };
          return attempt(r, a, info, tries + 1);
        });
      }
      if (kind === "signin" || kind === "check") return { pause: kind };
      if (kind === "stopped") return { stopped: true };
      if (kind !== "") return { pause: "error" };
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
        if (out.pause) { pause(r, out.pause, a.label); return; }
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

  function end(r, text) {
    r.ended = true; r.running = false; r.current = 0;
    forget();
    announce(text);
    setStatus(text);
    paint();
    schedule();
  }

  function drive(r) {
    run = r; pending = null;
    r.running = true; r.paused = false; r.pauseKind = ""; r.ended = false;
    persist();
    setStatus("");
    paint();
    pollOnce();
    schedule();
    step(r, true);
  }

  function begin(kind) {
    if (live()) return;
    var chosen = picks().map(pickInfo).filter(function (a) {
      return kind === "read" || !unticked[a.pk];
    });
    chosen = ordered(chosen);
    if (!chosen.length) { setStatus("Tick at least one account."); return; }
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
    var kind = r ? r.kind : pending && pending.kind;
    if (!kind) return;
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
        if (newIndex >= keep.length) { pending = null; forget(); setStatus("Nothing left to resume."); paint(); return; }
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
  function offerSaved() {
    var record = loadSaved();
    if (!record) return;
    pending = record;
    var names = [];
    var known = accountsOf(record.queue);
    record.queue.forEach(function (pk, i) { if (i >= record.index && known[pk]) names.push(known[pk].label); });
    if (!names.length) { if (picks().length) { pending = null; forget(); } return; }
    statusText = "Not finished: " + names.join(", ") + " still to " + (record.kind === "send" ? "send to" : "read") + ". Press Resume to carry on.";
  }

  document.addEventListener("click", function (event) {
    if (!event.target.closest) return;
    var control = event.target.closest("[data-send-all-accounts], [data-read-all-accounts], [data-run-all-resume]");
    if (!control) return;
    if (control.hasAttribute("data-send-all-accounts")) { if (live()) stopAll(); else begin("send"); }
    else if (control.hasAttribute("data-read-all-accounts")) begin("read");
    else resume();
  });
  document.addEventListener("change", function (event) {
    var box = event.target.closest && event.target.closest("[data-run-all-pick]");
    if (!box || live()) return;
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
    if (!run && !pending) offerSaved();
    paint();
  }
  document.addEventListener("htmx:afterSwap", redraw);
  document.addEventListener("htmx:afterSettle", redraw);
  window.addEventListener("nyro:account-changed", redraw);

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
