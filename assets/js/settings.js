// Settings: the auto-read switch is saved in this browser, and a link to #advanced
// opens that section. Without this script every section still shows.
(function () {
  "use strict";

  function init() {
    var root = document.querySelector(".set[data-settings]");
    if (!root) return;
    var open = function () {
      if (window.location.hash === "#advanced") {
        var adv = root.querySelector(".set-adv");
        if (adv) adv.open = true;
      }
    };
    open();
    window.addEventListener("hashchange", open);
    var toggle = document.getElementById("autoread-toggle");
    if (toggle) {
      try { toggle.checked = window.localStorage.getItem("autoReadChats") !== "off"; } catch (e) { /* default on */ }
      toggle.addEventListener("change", function () {
        try { window.localStorage.setItem("autoReadChats", toggle.checked ? "on" : "off"); } catch (e) { /* works without storage */ }
      });
    }
  }

  window.addEventListener("DOMContentLoaded", init);
  document.addEventListener("htmx:afterSettle", function (event) {
    if (event.target.id === "main" || event.target === document.body) init();
  });
})();
