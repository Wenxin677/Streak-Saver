// Reads the TikTok chat list by itself when the site is opened, so nobody has to
// press Connect each time. It only runs when the laptop helper is already paired
// with this browser (the token Connect saved), the account was connected before,
// the switch on Settings is not off, and the last read is older than 30 minutes.
// A site cannot look into another tab, so the helper's own TikTok window does the
// reading; nothing here ever starts the Allow prompt or a first sign-in.
// The same helper check also shows a bar, on any page but Settings, while the
// helper on this laptop is older than the one the site hands out, so nobody has to
// open Settings to find out. The bar stays until the helper is current, whatever
// the 30 minute clock or the Settings switch say. It checks again on a tab change
// and on coming back to the tab, and asks the site for its version then, so a tab
// left open while the site was updated notices too.
// Everything is written with textContent; nothing from the helper becomes HTML.
(function () {
  "use strict";
  var root = document.getElementById("autoread");
  if (!root) return;
  // The page may be opened on an account that is not linked yet and then switched
  // (no reload) to one that is, so this script always stays alive. Only the
  // automatic read at load is limited to a linked page; Read now and nyroReadFor
  // work whenever the account at hand is linked, and the update bar needs only
  // the saved token.
  var linkedAtLoad = root.dataset.linked === "1";
  // Settings has its own Connect button and status line. It is left to those for
  // the automatic read and the update bar (checked when /status answers), but
  // this script still shows a read in progress and answers Read now there.

  var TOKEN = "laptopHelperToken";
  var OFF = "autoReadChats";
  var EVERY = 30 * 60 * 1000;
  // The account on screen changes without a reload, so these are read from the
  // page each time they are used.
  function ACCOUNT() { return parseInt(root.dataset.account, 10) || 0; } // the TikTok account this page shows
  function PROFILE() { return root.dataset.profile || ""; } // its browser folder on the laptop
  function LAST(account) { return "autoReadAt" + account; } // each account has its own 30 minute clock
  var WANT = parseInt(root.dataset.version, 10) || 0; // the helper version the site hands out
  var RECHECK_MS = 30 * 1000; // the least time between two checks on coming back
  var QUICK_HELPER = 30; // the first helper version that takes the known chats for a quick read
  var QUICK_WARM = 35; // the first helper version that reads quickly in a ready warm window
  function FULL(account) { return "nyroFullReadAt" + account; } // when this account was last read in full
  var READ_ACCOUNT = "nyroReadAccount"; // the account of the last import from this browser
  var MAX_PLAN_BODY = 120000; // bytes; the helper takes 128 KB
  var RUN = "autoReadRun"; // {account, startedAt}: a read started here that is not imported yet

  function get(key) {
    try { return window.localStorage.getItem(key) || ""; } catch (e) { return ""; }
  }
  function put(key, value) {
    try { window.localStorage.setItem(key, value); } catch (e) { /* works without storage */ }
  }

  function call(method, path, body, seconds) {
    var token = get(TOKEN);
    if (!token) return Promise.reject(new Error("not connected"));
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, (seconds || 4) * 1000);
    var options = { method: method, signal: controller.signal, headers: { Authorization: "Bearer " + token } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(root.dataset.url + path, options)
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
    // Plain toasts share the site's stack so several at once do not overlap.
    if (!link && typeof window.showToast === "function") { window.showToast(text, bad); return; }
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

  // The update bar. It sits beside #main, so a tab change leaves it in place.
  var seenVersion = null; // the helper's version from its last answer; null: none yet
  var checkedAt = 0;

  function onSettings() { return !!document.getElementById("helper-connect"); }

  function paintOutdated() {
    var bar = document.querySelector("[data-nyro-old]");
    var show = seenVersion !== null && seenVersion < WANT && !!get(TOKEN) && !onSettings();
    if (!show) { if (bar) bar.remove(); return; }
    if (bar) return;
    bar = document.createElement("div");
    bar.className = "nyro-old";
    bar.setAttribute("data-nyro-old", "");
    bar.setAttribute("role", "status");
    var label = document.createElement("span");
    label.textContent = "Nyro on your laptop needs an update. Open Settings and press Update Nyro now.";
    var link = document.createElement("a");
    link.className = "btn sm line";
    link.href = root.dataset.settings;
    link.textContent = "Open Settings";
    bar.appendChild(label);
    bar.appendChild(link);
    var main = document.getElementById("main");
    if (main) main.before(bar); else root.before(bar);
  }

  function noteVersion(status) {
    seenVersion = status.version || 0; // a helper without a version is the oldest
    paintOutdated();
  }

  // The version the site hands out now; the page may be older than the last deploy.
  // The profile card carries it. A signed-out or failed answer changes nothing.
  function latestVersion() {
    if (!root.dataset.latest) return Promise.resolve();
    return fetch(root.dataset.latest, { credentials: "same-origin", headers: { "HX-Request": "true" } })
      .then(function (r) { return r.ok && !r.redirected ? r.text() : ""; })
      .then(function (html) {
        var line = new DOMParser().parseFromString(html, "text/html").querySelector("[data-card-nyro]");
        var version = line ? parseInt(line.getAttribute("data-version"), 10) || 0 : 0;
        if (version) WANT = version;
      })
      .catch(function () { /* offline: keep the version the page came with */ });
  }

  // A helper that does not answer leaves the bar as it is.
  function askHelper() {
    if (!get(TOKEN)) return;
    call("GET", "/status").then(function (res) {
      if (res.status === 200 && res.data) noteVersion(res.data);
    }, function () {});
  }

  function recheck() {
    paintOutdated();
    if (document.visibilityState === "hidden" || !get(TOKEN) || onSettings()) return;
    if (Date.now() - checkedAt < RECHECK_MS) return;
    checkedAt = Date.now();
    latestVersion().then(askHelper);
  }
  document.addEventListener("visibilitychange", recheck);
  window.addEventListener("focus", recheck);
  // A tab change: hide the bar on Settings, and after leaving it ask Nyro again at
  // once, as it may have just been updated there.
  var wasSettings = onSettings();
  document.addEventListener("htmx:afterSettle", function (event) {
    if (!event.target || event.target.id !== "main") return;
    if (wasSettings && !onSettings()) { seenVersion = null; checkedAt = 0; }
    wasSettings = onSettings();
    recheck();
  });

  // The page the owner is on shows the new chats without a reload.
  function refreshPage() {
    var path = window.location.pathname;
    if ((path === "/" || path === "/inbox/") && window.htmx) {
      window.htmx.ajax("GET", path + window.location.search, { target: "#main", select: "#main", swap: "outerHTML" });
    }
  }

  // A text from the helper or the server, cut short; "" when it is not a string.
  function text(value, max) {
    return typeof value === "string" ? value.slice(0, max) : "";
  }
  // A number from the helper, only if it really is one.
  function count(value) {
    return typeof value === "number" && isFinite(value) ? Math.max(0, Math.min(100000, Math.floor(value))) : 0;
  }

  // The read in progress: null, or {phase, found, saving}. The dashboard has a
  // panel for it; every other page has none and nothing is drawn.
  var reading = null;
  var busyRead = false; // a read started here has not ended yet
  var deadline = 0;
  // The read going now: {account, profile, done}. Never two at once. `done` takes
  // {ok, kind} when the read has ended; the panel shows it only on its own account.
  var job = null;

  // Tells the other scripts (the account rows) that a read began, moved on or ended.
  function changed(state) {
    window.dispatchEvent(new CustomEvent("nyro:run-changed", { detail: { kind: "read", state: state } }));
  }

  function paintRead() {
    // The dashboard's Read now button waits while a read is going.
    document.querySelectorAll("[data-read-now]").forEach(function (b) { b.disabled = busyRead || !!reading; });
    document.querySelectorAll("[data-read-progress]").forEach(paintPanel);
  }
  function paintPanel(panel) {
    var shown = !!reading && !quietRead && !!job && job.account === ACCOUNT();
    panel.hidden = !shown; // a read started by a list change, or of another account, draws nothing
    if (!shown) return;
    var label = panel.querySelector("[data-read-progress-text]");
    var tally = panel.querySelector("[data-read-progress-count]");
    var bar = panel.querySelector("[data-read-progress-bar]");
    var words, number = "";
    if (reading.saving) words = "Saving your chats\u2026";
    else if (reading.phase === "opening") words = "Nyro is opening TikTok\u2026";
    else words = "Nyro is reading your chats\u2026";
    if (!reading.saving && reading.found) number = reading.found + " found";
    var known = parseInt(panel.dataset.known, 10) || 0;
    if (reading.saving) bar.value = 100;
    else if (reading.phase === "reading" && known > 0 && reading.found > 0) bar.value = Math.min(95, Math.round(reading.found / known * 100));
    else bar.removeAttribute("value"); // nothing to measure against: a moving bar
    if (label && label.textContent !== words) label.textContent = words;
    if (tally && tally.textContent !== number) tally.textContent = number;
  }
  document.body.addEventListener("htmx:afterSwap", paintRead);
  document.body.addEventListener("htmx:afterSettle", paintRead);
  window.addEventListener("nyro:account-changed", paintRead);

  // The read this page started or picked up, kept in localStorage so a page that
  // was left does not lose its chats: the next page imports them (once).
  var polling = false; // one poll loop at a time
  var ownRead = false; // this page owes the site an import of the read in progress
  var misses = 0; // failed /scan calls in a row
  var grace = -1; // polls left after the 4 minute limit
  var quietRead = false; // the read in progress was started by a list change: no news, no toast

  function pendingRun(account) {
    try {
      var rec = JSON.parse(get(RUN) || "null");
      if (rec && rec.account === account && typeof rec.startedAt === "number") return rec;
    } catch (e) { /* none */ }
    return null;
  }
  function unsaved(rec, account) { return !!rec && Number(get(LAST(account)) || 0) < rec.startedAt; }
  function clearRun() {
    try { window.localStorage.removeItem(RUN); } catch (e) { /* works without storage */ }
  }

  // kind: "" the chats were imported, "signin", "check" or "stopped" (see nyroReadFor).
  function endRead(kind) {
    var ended = job;
    job = null;
    reading = null;
    busyRead = false;
    polling = false;
    // Only the page that owes the import clears the shared record; a page that
    // was just watching must not make the owner lose it.
    if (ownRead) clearRun();
    ownRead = false;
    quietRead = false;
    misses = 0;
    grace = -1;
    paintRead();
    changed("end");
    if (ended && ended.done) ended.done({ ok: !kind, kind: kind || "" });
  }

  // A quick read is only for the on-open read, and only when the last full read of
  // this account was today (local date) and under 3 days ago. Anything missing or
  // unreadable means a full read.
  function wantsQuick(account) {
    var at = Number(get(FULL(account)));
    if (!at || at > Date.now() || Date.now() - at >= 3 * 24 * 60 * 60 * 1000) return false;
    if (get(READ_ACCOUNT) !== String(account)) return false;
    return new Date(at).toDateString() === new Date().toDateString();
  }

  // The site's plan of the chats it knows, or null (a failure never blocks the read).
  function fetchPlan(account) {
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, 4000);
    return fetch(root.dataset.plan + "?account=" + account, { credentials: "same-origin", signal: controller.signal })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { return d && d.plan && typeof d.plan === "object" ? d.plan : null; })
      .catch(function () { return null; })
      .finally(function () { clearTimeout(stop); });
  }

  function save(account, chats, me, stats, quiet) {
    var partial = !!stats && stats.partial === true;
    var shown = text(me, 30);
    var began = Date.now();
    // A full read that was given the known chats says where a quick read would have stopped.
    var stop = !partial && stats ? stats.quick_stop_at : undefined;
    var compare = typeof stop === "number" && isFinite(stop) && stop >= 0 && Math.floor(stop) === stop;
    var sent = { account: account, chats: chats, me: shown, partial: partial };
    if (compare) sent.compare_at = stop;
    return fetch(root.dataset.import, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": root.dataset.csrf },
      body: JSON.stringify(sent)
    }).then(function (r) {
      if (!r.ok) return false;
      put(LAST(account), String(Date.now()));
      put(READ_ACCOUNT, String(account));
      if (!partial) put(FULL(account), String(Date.now()));
      put("nyroReadSave", JSON.stringify({ ms: Math.max(0, Date.now() - began), at: Date.now() }));
      return r.json().then(function (d) { return d; }, function () { return null; }).then(function (d) {
        var n = d && d.new;
        if (compare && d && typeof d.quick_miss === "number") {
          put("nyroQuickCheck" + account, JSON.stringify({ missed: count(d.quick_miss), at: Date.now() }));
        } else if (!partial && stop === null) {
          put("nyroQuickCheck" + account, JSON.stringify({ missed: null, at: Date.now() }));
        }
        var renames = d ? count(d.renames) : 0;
        var changes = d && Array.isArray(d.changed) && d.changed.length > 0;
        // A read started by a list change says nothing when nothing is new.
        if (quiet && !n && renames === 0 && !changes) return;
        toast(n ? n + " new TikTok chat" + (n === 1 ? "" : "s") + " found. Open Streaks to pick which have a streak." : partial ? "Your TikTok chats were refreshed (quick read)." : "Your TikTok chats were refreshed.");
        if (renames > 0) toast("Nyro found " + renames + " chat(s) that may have a new name. Check the dashboard.");
        if (d && Array.isArray(d.changed)) {
          d.changed.slice(0, 3).forEach(function (c) {
            var from = c ? text(c.from, 60) : "", to = c ? text(c.to, 60) : "";
            if (from && to) toast(from + " is now " + to);
          });
        }
        refreshPage();
        return true;
      });
    });
  }

  // The chats are read: import them, once.
  function importRead(d) {
    clearRun(); // a second page must not import the same read again
    ownRead = false;
    busyRead = true;
    reading = { phase: "done", found: count(d.found), saving: true };
    paintRead();
    var quiet = quietRead;
    return save(job.account, d.chats, d.me, d.stats, quiet).then(
      function (saved) { endRead(saved ? "" : "check"); },
      function () { endRead("check"); }
    );
  }

  // Why a read that is not running ended without chats for this page to import.
  // An older helper has no problem_kind: any problem text then counts as "check".
  function readKind(d) {
    if (d.problem_kind === "signin") return "signin";
    if (d.problem_kind === "check") return "check";
    var problem = text(d.problem, 300);
    // Only the owner's own Stop is "stopped"; any other text, even one that starts with
    // "Stopped" (such as "Stopped after 3 tries in a row failed"), is a problem to check.
    if (/^Stopped from the Settings page\.?$/i.test(problem.trim())) return "stopped";
    if (problem) return "check";
    // Nothing read and nothing said: another page imports it, or it was cut short.
    return d.chats && d.chats.length ? "" : "check";
  }

  function miss() {
    misses += 1;
    if (misses >= 3) endRead("check"); // the helper went away; try again on the next visit
    else poll();
  }

  function poll() {
    polling = true;
    setTimeout(function () {
      call("GET", "/scan").then(function (res) {
        var d = res.data;
        if (res.status !== 200 || !d) { miss(); return; }
        misses = 0;
        if (d.running && d.phase === "login") {
          // Signed out of TikTok: do not leave a window waiting; say what to do.
          call("POST", "/stop").catch(function () { /* nothing to undo */ });
          toast("TikTok needs you to sign in again. Press Read chats on Settings.", true);
          endRead("signin");
          return;
        }
        if (d.running) {
          if (Date.now() >= deadline) {
            // Over the limit: a few more looks for a finished result, then say so.
            if (grace < 0) grace = 2;
            if (grace === 0) {
              toast("Reading your chats is taking too long. Check Nyro on your laptop, then press Read now.", true);
              endRead("check");
              return;
            }
            grace -= 1;
          }
          reading = { phase: text(d.phase, 20), found: count(d.found), saving: false };
          paintRead();
          changed("progress");
          poll();
          return;
        }
        // Look at the shared record again: another tab may have imported this read already.
        if (d.chats && d.chats.length && ownRead && unsaved(pendingRun(job.account), job.account)) { importRead(d); return; }
        endRead(readKind(d)); // an error, nothing read, or a read someone else imports
      }, miss);
    }, 2000);
  }

  // The linked account that has this profile folder on the laptop, or null.
  function accountOfProfile(profile) {
    if (profile === PROFILE()) return { account: ACCOUNT(), profile: profile };
    var list = [];
    try { list = JSON.parse(document.getElementById("nyro-accounts").textContent); } catch (e) { list = []; }
    var found = Array.isArray(list) ? list.filter(function (a) {
      return a && a.profile === profile && typeof a.account === "number";
    })[0] : null;
    return found ? { account: found.account, profile: found.profile } : null;
  }
  // Whose read is going on the helper. The helper names it (busy.profile): that account,
  // or none (do not take it over) when the profile is not one of this page's. An older
  // helper has no busy key and cannot say: the read is taken to be the account on screen,
  // as it was before the helper could tell.
  function runningRead(s) {
    if (!("busy" in s)) return { account: ACCOUNT(), profile: PROFILE() };
    return s.busy && typeof s.busy.profile === "string" ? accountOfProfile(s.busy.profile) : null;
  }

  // A read already going (or finished while the page was away) when this page
  // opens. Resolves to true if it took the read over.
  function resume(s) {
    var account = ACCOUNT();
    var rec = pendingRun(account);
    var may = s.scanning || s.running;
    if (!may && !unsaved(rec, account)) { if (rec) clearRun(); return Promise.resolve(false); }
    return call("GET", "/scan").then(function (res) {
      var d = res.data;
      if (res.status !== 200 || !d) return false;
      if (d.running) {
        if (polling || busyRead) return true;
        var who = runningRead(s);
        if (!who) return false;
        var mine = who.account === account ? rec : pendingRun(who.account);
        busyRead = true;
        ownRead = unsaved(mine, who.account);
        job = { account: who.account, profile: who.profile, done: null };
        deadline = (mine ? mine.startedAt : Date.now()) + 4 * 60 * 1000;
        reading = { phase: text(d.phase, 20), found: count(d.found), saving: false };
        paintRead();
        changed("start");
        poll();
        return true;
      }
      if (d.chats && d.chats.length && unsaved(pendingRun(account), account) && !busyRead) {
        job = { account: account, profile: PROFILE(), done: null };
        importRead(d);
        return true;
      }
      if (rec) clearRun();
      return false;
    }, function () { return false; });
  }

  // Starts a read of one account when the helper at hand can take one. Resolves to
  // {started: true, finished} (finished: a promise of {ok, kind}) or
  // {started: false, kind}: "busy" (the helper has a run going, or answered 409) or
  // "check" (anything else that kept it from starting).
  function begin(s, account, profile, onOpen, quiet) {
    function no(kind) { return { started: false, kind: kind }; }
    if (s.running || s.scanning) return Promise.resolve(no("busy"));
    if (!s.can_scan) return Promise.resolve(no("check"));
    // A helper older than version 4 would read the first account's chats.
    if (profile && (s.version || 0) < 4) return Promise.resolve(no("check"));
    // Off the screen: nothing pops up while the chats are read (older helpers
    // ignore the flag and show the window as before).
    var body = { background: true };
    if (profile) body.profile = profile;
    // Every read sends the known chats to a helper that takes them; only the
    // on-open read after a full read today asks for a quick one.
    var planned = Promise.resolve(null);
    var asQuick = !!onOpen && wantsQuick(account);
    if (root.dataset.plan && (s.version || 0) >= QUICK_HELPER) planned = fetchPlan(account);
    return planned.then(function (plan) {
      if (plan) {
        var withPlan = { background: body.background, known: plan };
        if (asQuick) withPlan.quick = true;
        if (body.profile) withPlan.profile = body.profile;
        var size = 0;
        try { size = new Blob([JSON.stringify(withPlan)]).size; } catch (e) { size = MAX_PLAN_BODY + 1; }
        if (size <= MAX_PLAN_BODY) body = withPlan;
      }
      // A quiet read is only ever a quick one: no plan or too large a plan means no read.
      if (quiet && body.quick !== true) return null;
      return call("POST", "/scan", body);
    }).then(function (started) {
      if (!started) return no("check");
      if (started.status === 409) return no("busy");
      if (started.status !== 202) return no("check");
      var finished = new Promise(function (resolve) {
        job = { account: account, profile: profile, done: resolve };
      });
      deadline = Date.now() + 4 * 60 * 1000;
      ownRead = true;
      quietRead = !!quiet;
      put(RUN, JSON.stringify({ account: account, startedAt: Date.now() }));
      reading = { phase: "opening", found: 0, saving: false };
      paintRead();
      changed("start");
      poll();
      return { started: true, finished: finished };
    });
  }

  // In a ready warm window of this account (helper new enough) the read is quick.
  function warmReady(s, profile) {
    var list = Array.isArray(s.warm) ? s.warm : [];
    return (s.version || 0) >= QUICK_WARM && list.some(function (w) {
      return !!w && w.profile === profile && w.state === "ready";
    });
  }

  // Reads the chats of one account now, whatever the 30 minute clock or the
  // Settings switch say. Never two reads at once: a second call while one is going
  // is answered "busy". Resolves to {started: false, kind} or {started: true, finished}.
  // {quiet: true} (a list change seen by warm.js) only ever runs that quick read and
  // says nothing unless the import finds something new.
  function launch(account, profile, quiet) {
    function no(kind) { return { started: false, kind: kind }; }
    if (!get(TOKEN)) return Promise.resolve(no("check"));
    if (busyRead || polling) return Promise.resolve(no("busy"));
    busyRead = true;
    return call("GET", "/status").then(function (res) {
      if (res.status !== 200 || !res.data) return no("check");
      var quickWarm = warmReady(res.data, profile);
      if (quiet && !(quickWarm && wantsQuick(account))) return no("check");
      return begin(res.data, account, profile, quickWarm, quiet);
    }).catch(function () { return no("check"); }).then(function (r) {
      if (!r.started) busyRead = false;
      return r;
    });
  }

  // For other scripts (the "chat not found" pop-up, warm.js): read the account on
  // screen now. Resolves to true as soon as a read began, false if none did.
  window.nyroReadNow = function (opts) {
    var quiet = !!opts && opts.quiet === true;
    if (root.dataset.linked !== "1") return Promise.resolve(false);
    return launch(ACCOUNT(), PROFILE(), quiet).then(function (r) { return r.started; });
  };

  // For the all-accounts list: read exactly this account, then resolve once the
  // chats are imported or the read failed, with {ok, kind}. kind: "" (imported),
  // "signin" (the read reached the sign-in page, or problem_kind signin), "check"
  // (problem_kind check, any other problem text, or a failed import), "busy" (the
  // helper had a run going: nothing started), "stopped".
  window.nyroReadFor = function (opts) {
    var account = parseInt(opts && opts.account, 10) || 0;
    var profile = opts && typeof opts.profile === "string" ? opts.profile : "";
    if (!account) return Promise.resolve({ ok: false, kind: "check" });
    return launch(account, profile, false).then(function (r) {
      return r.started ? r.finished : { ok: false, kind: r.kind };
    });
  };

  // The dashboard's Read now button (the page body is swapped, so listen on document).
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-read-now]");
    if (!button || button.disabled) return;
    if (!get(TOKEN)) {
      // Not paired with Nyro in this browser: say so, not nothing.
      toast(
        "This browser is not connected to Nyro yet. Open Settings and press Connect.",
        true,
        { href: root.dataset.settings, text: "Open Settings" }
      );
      return;
    }
    var fail = function () { toast("Nyro could not start reading. Is Nyro running on your laptop? Check Settings.", true); paintRead(); };
    window.nyroReadNow().then(function (started) {
      if (started) paintRead(); else fail();
    }, fail);
    paintRead();
  });
  if (!linkedAtLoad) { if (!onSettings()) askHelper(); return; }
  if (!get(TOKEN)) return;
  // Read at load: pairing on Settings then changing tab must work without a reload.
  var due = get(OFF) !== "off" && Date.now() - Number(get(LAST(ACCOUNT())) || 0) >= EVERY;
  call("GET", "/status").then(function (res) {
    var s = res.data;
    if (res.status !== 200 || !s) return;
    // Settings has its own status line, Connect button and read; leave those to it.
    var settings = onSettings();
    noteVersion(s);
    return resume(s).then(function (taken) {
      if (taken || settings || !due || busyRead) return;
      busyRead = true;
      return begin(s, ACCOUNT(), PROFILE(), true).then(function (r) { if (!r.started) busyRead = false; });
    });
  }, function () { /* the helper is not running; stay quiet */ });
})();
