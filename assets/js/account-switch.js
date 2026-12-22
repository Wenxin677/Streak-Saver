// Switches the TikTok account on screen without a page reload. The server answers
// the switch with an HX-Trigger event, nyro:account, holding the account, its
// browser folder on the laptop, whether it is linked, and its label. This script
// then moves the new account into #autoread (which the other scripts read when
// they act), tells them with nyro:account-changed, and asks nav.js to show the page
// the owner is on again (nav.js swaps #main, and keeps one navigation at a time, so a
// tab click and a switch cannot put an old page in place of a new one). Anything that
// goes wrong loads the page the usual way, which is what the switch did before. A run
// of a list (run-all.js) goes on across a switch: nothing here stops it.
// account-cache.js can show a page it fetched ahead of time before the answer
// comes; it then tells this script to leave the answer alone.
// Once the new page is in place, focus moves to the account now in use and the
// change is announced once, so keyboard and screen reader users are not left on a
// button that is gone.
(function () {
  "use strict";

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

  // The account in use: its row in the Accounts box, or its tab on the Streaks page.
  function focusInUse() {
    var item = document.querySelector('[data-account-row] [aria-current], .acct-seg [aria-current="true"]') ||
      document.getElementById("main");
    if (!item) return;
    if (!item.hasAttribute("tabindex")) item.setAttribute("tabindex", "-1");
    item.focus();
  }

  function announce(label) {
    var live = document.querySelector("[data-run-all-live]");
    if (live) live.textContent = "Now using " + (label || "the other account");
  }

  // account-cache.js uses these to show a page it already holds, at once.
  window.streakAccountSwitch = { apply: apply, focusInUse: focusInUse, announce: announce };

  document.addEventListener("nyro:account", function (event) {
    var detail = event.detail;
    if (!detail || typeof detail !== "object" || !(parseInt(detail.account, 10) > 0)) { reload(); return; }
    // The page for this account was already shown (or a later click supersedes
    // this answer): nothing more to fetch or swap.
    var cache = window.streakAccountCache;
    if (cache && cache.confirmed(parseInt(detail.account, 10), detail)) return;
    var label = typeof detail.label === "string" ? detail.label : "";
    try {
      var nav = window.streakNav;
      if (!window.htmx || !nav || typeof nav.refresh !== "function" || !apply(detail)) {
        reload();
        return;
      }
      nav.refresh(function () {
        focusInUse();
        announce(label);
      });
    } catch (error) {
      reload();
    }
  });
})();
