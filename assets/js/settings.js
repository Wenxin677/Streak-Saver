// Settings: a link to #sending (and so on) opens that row, and the auto-read switch
// is saved in this browser. Without this script the rows still open by hand.
(function () {
  "use strict";

  function init() {
    var root = document.querySelector(".set[data-settings]");
    if (!root) return;
    // A link to #sending, #accounts, #help or #advanced opens that row.
    var open = function () {
      var row = window.location.hash ? root.querySelector(".set-d" + window.location.hash.replace("#", "#set-")) : null;
      if (row) { row.open = true; row.scrollIntoView({ block: "start" }); }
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
