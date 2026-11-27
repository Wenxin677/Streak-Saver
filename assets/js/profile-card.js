// The profile card: after its body loads it checks which account the page shows,
// asks Nyro how it is, holds the account buttons while Nyro is busy, and reopens
// the card after an account switch reloads the page.
// Everything is written with textContent; the Nyro token is only read, never
// shown, logged or written.
(function () {
  "use strict";
  var TOKEN_KEY = "laptopHelperToken"; // the token Connect on Settings saves
  var REOPEN_KEY = "profileCardReopen";

  function readToken() {
    try { return window.localStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; }
  }

  function reopenFlag(on) {
    try {
      if (on) window.sessionStorage.setItem(REOPEN_KEY, "1");
      else window.sessionStorage.removeItem(REOPEN_KEY);
    } catch (e) { /* works without storage: the card just stays closed */ }
  }
  function reopenWanted() {
    try { return window.sessionStorage.getItem(REOPEN_KEY) === "1"; } catch (e) { return false; }
  }

  function all(card, selector) { return Array.prototype.slice.call(card.querySelectorAll(selector)); }

  // The line under the buttons. `reload` adds a Reload button after the words.
  function say(card, text, reload) {
    var box = card.querySelector("[data-card-busy]");
    if (!box) return;
    box.textContent = text;
    if (reload) {
      box.appendChild(document.createTextNode(" "));
      var b = document.createElement("button");
      b.type = "button";
      b.className = "btn sm line";
      b.textContent = "Reload";
      b.addEventListener("click", function () { window.location.reload(); });
      box.appendChild(b);
    }
    box.hidden = false;
  }

  function holdAccountButtons(card, text) {
    all(card, "[data-card-switch] button, [data-card-add] button").forEach(function (b) { b.disabled = true; });
    var box = card.querySelector("[data-card-busy]");
    if (box && box.hidden) say(card, text);
  }

  function runButtonBusy(card) {
    return all(card, "[data-read-now], [data-send-all]").some(function (b) { return b.disabled; });
  }

  function setNyro(card, text, bad, showLink) {
    var line = card.querySelector("[data-card-nyro]");
    if (!line) return;
    line.dataset.state = bad === null ? "ok" : bad ? "bad" : "warn";
    line.querySelector("[data-card-nyro-text]").textContent = text;
    var link = line.querySelector("[data-card-nyro-link]");
    if (link) link.hidden = !showLink;
  }

  function checkNyro(card) {
    var line = card.querySelector("[data-card-nyro]");
    if (!line) return;
    var token = readToken();
    if (!token) {
      var link = line.querySelector("[data-card-nyro-link]");
      if (link) link.textContent = "Open Settings";
      setNyro(card, "Nyro is not connected to this browser.", false, true);
      return;
    }
    var controller = new AbortController();
    var stop = setTimeout(function () { controller.abort(); }, 4000);
    var wanted = parseInt(line.dataset.version, 10) || 0;
    fetch(line.dataset.url + "/status", { headers: { Authorization: "Bearer " + token }, signal: controller.signal })
      .then(function (r) {
        return r.text().then(function (body) {
          var data = null;
          try { data = body ? JSON.parse(body) : null; } catch (e) { /* not JSON */ }
          return { status: r.status, data: data };
        });
      })
      .then(function (res) {
        if (!card.isConnected) return;
        if (res.status === 403) {
          setNyro(card, "Nyro does not trust this browser any more. Press Read chats on Settings.", true, false);
          return;
        }
        if (res.status !== 200 || !res.data) {
          setNyro(card, "Nyro is not running on this laptop.", true, false);
          return;
        }
        var version = typeof res.data.version === "number" && isFinite(res.data.version) ? res.data.version : 0;
        if (version < wanted) {
          setNyro(card, "Nyro needs an update (version " + version + ", this site has " + wanted + ").", false, true);
        } else {
          setNyro(card, "Nyro is running and up to date (version " + version + ").", null, false);
        }
        if (res.data.running || res.data.scanning || runButtonBusy(card)) {
          holdAccountButtons(card, "Nyro is busy. Switch accounts when it is done.");
        }
      })
      .catch(function () {
        if (!card.isConnected) return;
        setNyro(card, "Nyro is not running on this laptop.", true, false);
      })
      .then(function () { clearTimeout(stop); });
  }

  function setup(card) {
    var page = document.getElementById("autoread");
    if (page && card.dataset.cardAccount !== (page.dataset.account || "")) {
      say(card, "This page shows another account. Reload to use it.", true);
      all(card, "[data-card-run]").forEach(function (row) { row.hidden = true; });
    } else if (document.getElementById("helper-connect")) {
      all(card, "[data-card-run]").forEach(function (row) { row.hidden = true; });
      var hint = card.querySelector("[data-card-run-hint]");
      if (hint) { hint.textContent = "Use Read chats on this page."; hint.hidden = false; }
    }
    if (runButtonBusy(card)) holdAccountButtons(card, "Nyro is busy. Switch accounts when it is done.");
    checkNyro(card);
  }

  document.addEventListener("htmx:afterSettle", function (event) {
    if (!event.target || event.target.id !== "profile-body") return;
    var card = event.target.querySelector(".profile-card");
    if (card) setup(card);
  });

  // A switch: hold the other buttons (no double tap) and remember to reopen the card.
  document.addEventListener("htmx:beforeRequest", function (event) {
    var form = event.target;
    if (!form || !form.matches || !form.matches("[data-card-switch]")) return;
    var card = form.closest(".profile-card");
    if (card) all(card, "[data-card-switch] button").forEach(function (b) { b.disabled = true; });
    reopenFlag(true);
  });
  // A switch that did not ask the page to reload (an error, a timeout, an expired
  // sign-in that answered with a login page) failed: the page stays, so the card
  // must work again and must not reopen on some later load.
  document.addEventListener("htmx:afterRequest", function (event) {
    var form = event.target;
    if (!form || !form.matches || !form.matches("[data-card-switch]")) return;
    var xhr = event.detail && event.detail.xhr;
    // htmx leaves `successful` unset on a refresh answer, so only the header counts.
    if (xhr && xhr.getResponseHeader("HX-Refresh") === "true") return;
    reopenFlag(false);
    var card = form.closest(".profile-card");
    if (!card) return;
    all(card, "[data-card-switch] button").forEach(function (b) { b.disabled = false; });
    say(card, "Could not switch accounts. Try again.");
    var again = form.querySelector("button");
    if (again) again.focus();
  });

  // After the reload, open the card the way a tap on the profile chip does.
  window.addEventListener("DOMContentLoaded", function () {
    if (!reopenWanted()) return;
    reopenFlag(false);
    var chip = document.querySelector("[data-profile-open]");
    if (chip) chip.click();
  });
})();
