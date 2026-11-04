// Streaks page: the "Send now" button on each chat. It asks the laptop helper
// (127.0.0.1) to send a flame emoji to that one chat in the signed-in TikTok
// window, then tells the site so the chat shows "Sent today".
// Everything is written with textContent; nothing from the helper becomes HTML.
(function () {
  "use strict";
  var list = document.getElementById("chat-list");
  var status = document.getElementById("chat-send-status");
  if (!list || !status) return;

  var KEY = "laptopHelperToken"; // the same token Connect on Settings saves
  var base = list.dataset.helper;
  var working = false;

  function load() {
    try { return window.localStorage.getItem(KEY) || ""; } catch (e) { return ""; }
  }
  function save(value) {
    try {
      if (value) window.localStorage.setItem(KEY, value);
      else window.localStorage.removeItem(KEY);
    } catch (e) { /* works without storage */ }
  }
  function say(text, state) {
    status.hidden = false;
    status.textContent = text;
    status.dataset.state = state || "";
  }
  function buttons(disabled) {
    list.querySelectorAll("[data-send-chat]").forEach(function (b) { b.disabled = disabled; });
  }
  function done() { working = false; buttons(false); }

  function call(method, path, token, body, seconds) {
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

  function notRunning() {
    say("Cannot reach the helper on this laptop. Open Settings and press Connect first.", "error");
    done();
  }

  // The saved token, or one fetched from the helper (the laptop shows an Allow prompt).
  function token() {
    var saved = load();
    if (saved) return Promise.resolve(saved);
    say("Look at your laptop: choose Allow on the Streak Saver prompt.", "busy");
    return call("GET", "/pair", "", undefined, 75).then(function (res) {
      if (res.status === 200 && res.data && res.data.token) {
        save(res.data.token);
        return res.data.token;
      }
      say("The helper did not let this browser connect. Press Connect on Settings, then try again.", "error");
      return "";
    }, function () { notRunning(); return ""; });
  }

  function record(handle) {
    // The flame went out as the message itself, so it is logged as a normal send.
    return fetch(list.dataset.sends, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": list.dataset.csrf },
      body: JSON.stringify({ sent: [handle], emoji: [], failed: [] })
    });
  }

  function finish(button, name, handle, last) {
    if (last && last.sent > 0 && !last.problem) {
      say("Sent 🔥 to " + name + ".", "ok");
      record(handle).catch(function () { /* sent; only the page note is missing */ })
        .then(function () { button.textContent = "Sent"; button.dataset.sent = "1"; });
    } else {
      say((last && last.problem) || "Could not send to " + name + ". Is the TikTok window signed in?", "error");
    }
    done();
  }

  function poll(token, button, name, handle) {
    setTimeout(function () {
      call("GET", "/status", token).then(function (res) {
        if (res.status === 200 && res.data && res.data.running) { poll(token, button, name, handle); return; }
        if (res.status === 200 && res.data && res.data.last) { finish(button, name, handle, res.data.last); return; }
        if (res.status === 403) { save(""); say("The helper no longer trusts this browser. Press Connect on Settings.", "error"); }
        else say("The send ended without a result. Look at the helper's window.", "error");
        done();
      }, function () {
        say("Lost contact with the helper. Is the laptop awake and the helper still running?", "error");
        done();
      });
    }, 2000);
  }

  function start(button) {
    var handle = button.dataset.handle;
    var name = button.dataset.name || handle;
    if (button.dataset.sent === "1" &&
        !window.confirm(name + " already got a message today. Send another 🔥?")) return;
    working = true;
    buttons(true);
    say("Sending 🔥 to " + name + " in the TikTok window. Leave it open.", "busy");
    token().then(function (tok) {
      if (!tok) { done(); return; }
      return call("POST", "/run", tok, { dry_run: false, emoji: true, handles: [handle] }).then(function (res) {
        if (res.status === 202) { poll(tok, button, name, handle); return; }
        if (res.status === 403) { save(""); say("The helper no longer trusts this browser. Press Connect on Settings.", "error"); }
        else if (res.status === 409) say("The helper is busy with another run. Try again in a minute.", "error");
        else say((res.data && res.data.error) || "The helper refused the request (it may be out of date: run the setup again).", "error");
        done();
      }, function () { notRunning(); });
    });
  }

  list.addEventListener("click", function (event) {
    var button = event.target.closest("[data-send-chat]");
    if (!button || working) return;
    start(button);
  });
})();
