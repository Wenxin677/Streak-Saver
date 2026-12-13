// Switches the TikTok account on screen without a page reload. The server answers
// the switch with an HX-Trigger event, nyro:account, holding the account, its
// browser folder on the laptop, whether it is linked, and its label. This script
// then moves the new account into #autoread (which the other scripts read when
// they act), tells them with nyro:account-changed, and puts the page the owner is
// on back in place of #main. Anything that goes wrong loads the page the usual
// way, which is what the switch did before. A run of a list (run-all.js) goes on
// across a switch: nothing here stops it.
(function () {
  "use strict";
  var current = 0; // the newest switch; an older page is dropped
  var fetching = null; // AbortController of the page being fetched

  function reload() {
    window.location.reload();
  }

  function apply(detail) {
    var root = document.getElementById("autoread");
    if (!root) return false;
    root.dataset.account = String(detail.account);
    root.dataset.profile = typeof detail.profile === "string" ? detail.profile : "";
    root.dataset.linked = detail.linked ? "1" : "";
    window.dispatchEvent(new CustomEvent("nyro:account-changed", { detail: detail }));
    return true;
  }

  document.addEventListener("nyro:account", function (event) {
    var detail = event.detail;
    if (!detail || typeof detail !== "object" || !(parseInt(detail.account, 10) > 0)) { reload(); return; }
    current += 1;
    var id = current;
    if (fetching) fetching.abort();
    fetching = null;
    try {
      var nav = window.streakNav;
      if (!window.htmx || !nav || typeof nav.fetchPage !== "function" || typeof nav.swapMain !== "function" || !apply(detail)) {
        reload();
        return;
      }
      var control = new AbortController();
      fetching = control;
      nav.fetchPage(window.location.href, control.signal).then(function (html) {
        if (id !== current) return;
        fetching = null;
        if (typeof html !== "string" || !/\bid=["']main["']/.test(html)) { reload(); return; }
        nav.swapMain(html);
      }).catch(function (error) {
        if (id !== current || (error && error.name === "AbortError")) return;
        fetching = null;
        reload();
      });
    } catch (error) {
      reload();
    }
  });
})();
