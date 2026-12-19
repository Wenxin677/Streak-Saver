// "Stop background activity" on the dashboard: closes the hidden TikTok window(s)
// the laptop helper keeps open, and keeps them closed until the owner starts them
// again. It uses the same switch as Settings (localStorage "nyroWarm") and the same
// "nyro:warm" event, which warm.js turns into POST /warm/close or a heartbeat. The
// box shows only in a browser paired with the helper. Pages swap only #main, so the
// click is delegated and the box is drawn again after a swap. Nothing here throws.
(function () {
  "use strict";
  var TOKEN = "laptopHelperToken";
  var SWITCH = "nyroWarm";
  var TEXT_ON = "Nyro keeps a hidden TikTok window ready so reads and sends start fast.";
  var TEXT_OFF = "Background activity is stopped. Reads and sends open TikTok when you press them.";
  var LABEL_ON = "Stop background activity";
  var LABEL_OFF = "Start background activity";
  var TOAST = "Background window closed. Nyro will not open it again until you press Start background activity.";

  function get(key) {
    try { return window.localStorage.getItem(key) || ""; } catch (e) { return ""; }
  }
  function set(key, value) {
    try { window.localStorage.setItem(key, value); } catch (e) { /* works without storage */ }
  }

  function isOff() { return get(SWITCH) === "off"; }

  function paint() {
    try {
      var off = isOff();
      var paired = !!get(TOKEN);
      Array.prototype.forEach.call(document.querySelectorAll("[data-bg-box]"), function (box) {
        box.hidden = !paired;
        var text = box.querySelector("[data-bg-text]");
        var button = box.querySelector("[data-bg-toggle]");
        var want = off ? TEXT_OFF : TEXT_ON;
        if (text && text.textContent !== want) text.textContent = want;
        if (button) {
          var label = off ? LABEL_OFF : LABEL_ON;
          if (button.textContent !== label) button.textContent = label;
        }
      });
    } catch (e) { /* never throws */ }
  }

  function tell(on) {
    try { window.dispatchEvent(new CustomEvent("nyro:warm", { detail: { on: on } })); } catch (e) { /* silent */ }
  }

  document.addEventListener("click", function (event) {
    try {
      var button = event.target.closest && event.target.closest("[data-bg-toggle]");
      if (!button) return;
      if (isOff()) {
        set(SWITCH, "on");
        tell(true);
        paint();
      } else {
        set(SWITCH, "off");
        tell(false);
        paint();
        if (typeof window.showToast === "function") window.showToast(TOAST);
      }
    } catch (e) { /* never throws */ }
  });

  document.addEventListener("htmx:afterSwap", paint);
  document.addEventListener("htmx:afterSettle", paint);
  window.addEventListener("nyro:account-changed", paint);
  paint();
})();
