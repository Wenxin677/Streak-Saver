// Settings: the section list on the left picks one panel; the choice is kept in
// the address (#sending) so a redirect or a link can open a section. Without
// this script every panel shows. The auto-read switch is saved in this browser.
(function () {
  "use strict";
  var SECTIONS = ["start", "accounts", "sending", "help", "advanced"];

  function pick(root, name) {
    if (SECTIONS.indexOf(name) < 0) name = SECTIONS[0];
    root.dataset.section = name;
    root.querySelectorAll("[data-set-section]").forEach(function (link) {
      link.setAttribute("aria-current", String(link.dataset.setSection === name));
    });
  }

  function init() {
    var root = document.querySelector(".set[data-settings]");
    if (!root) return;
    pick(root, window.location.hash.slice(1));
    root.addEventListener("click", function (event) {
      var link = event.target.closest("[data-set-section]");
      if (!link) return;
      event.preventDefault();
      pick(root, link.dataset.setSection);
      window.history.replaceState(null, "", "#" + link.dataset.setSection);
    });
    // Download Nyro: one step on screen at a time. Without this script all four show.
    var stepper = root.querySelector("[data-stepper]");
    var steps = root.querySelector("[data-steps]");
    if (stepper && steps) {
      var show = function (n) {
        steps.dataset.current = String(n);
        stepper.querySelectorAll("[data-go]").forEach(function (b) {
          var k = Number(b.dataset.go);
          b.setAttribute("aria-current", k === n ? "step" : "false");
          b.classList.toggle("done", k < n);
        });
      };
      stepper.addEventListener("click", function (event) {
        var b = event.target.closest("[data-go]");
        if (b) show(Number(b.dataset.go));
      });
      steps.addEventListener("click", function (event) {
        var b = event.target.closest("[data-next]");
        if (b) show(Number(b.dataset.next));
      });
      show(stepper.dataset.linked ? 2 : 1);
    }
    var toggle = document.getElementById("autoread-toggle");
    if (toggle) {
      try { toggle.checked = window.localStorage.getItem("autoReadChats") !== "off"; } catch (e) { /* default on */ }
      toggle.addEventListener("change", function () {
        try { window.localStorage.setItem("autoReadChats", toggle.checked ? "on" : "off"); } catch (e) { /* works without storage */ }
      });
    }
  }

  // A link from another page part (a shortcut, the address bar) changes only the hash.
  window.addEventListener("hashchange", function () {
    var root = document.querySelector(".set[data-settings]");
    if (root) pick(root, window.location.hash.slice(1));
  });
  window.addEventListener("DOMContentLoaded", init);
  document.addEventListener("htmx:afterSettle", function (event) {
    if (event.target.id === "main" || event.target === document.body) init();
  });
})();
