// Settings: the bar on the left picks one section and only it shows. The choice
// is kept in the address (#sending), so a redirect or a link can open a section.
// Without this script every section shows. The auto-read and aura switches are saved in this browser.
(function () {
  "use strict";
  var SECTIONS = ["start", "accounts", "sending", "help", "advanced"];

  function pick(root, name) {
    if (SECTIONS.indexOf(name) < 0) name = SECTIONS[0];
    root.dataset.section = name;
    root.querySelectorAll("[data-set-section]").forEach(function (link) {
      link.setAttribute("aria-current", String(link.dataset.setSection === name));
      if (link.dataset.setSection === name && link.parentNode.scrollWidth > link.parentNode.clientWidth) link.scrollIntoView({ inline: "nearest", block: "nearest" });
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
      // Land on the new content: a screen reader announces the section name.
      var heading = root.querySelector("#set-" + link.dataset.setSection + " h2");
      if (heading) heading.focus({ preventScroll: true });
      window.history.replaceState(null, "", "#" + link.dataset.setSection);
    });
    window.addEventListener("hashchange", function () { pick(root, window.location.hash.slice(1)); });
    var toggle = document.getElementById("autoread-toggle");
    if (toggle) {
      try { toggle.checked = window.localStorage.getItem("autoReadChats") !== "off"; } catch (e) { /* default on */ }
      toggle.addEventListener("change", function () {
        try { window.localStorage.setItem("autoReadChats", toggle.checked ? "on" : "off"); } catch (e) { /* works without storage */ }
      });
    }
    var warm = document.getElementById("warm-toggle");
    if (warm) {
      try { warm.checked = window.localStorage.getItem("nyroWarm") !== "off"; } catch (e) { /* default on */ }
      warm.addEventListener("change", function () {
        try { window.localStorage.setItem("nyroWarm", warm.checked ? "on" : "off"); } catch (e) { /* works without storage */ }
        window.dispatchEvent(new CustomEvent("nyro:warm", { detail: { on: warm.checked } }));
      });
    }
    var modes = root.querySelectorAll('input[name="power-mode"]');
    if (modes.length) {
      var saved = "auto";
      try { saved = window.localStorage.getItem("nyroPowerMode") || "auto"; } catch (e) { /* default auto */ }
      modes.forEach(function (radio) {
        radio.checked = radio.value === saved;
        radio.addEventListener("change", function () {
          if (!radio.checked) return;
          try { window.localStorage.setItem("nyroPowerMode", radio.value); } catch (e) { /* works without storage */ }
          window.dispatchEvent(new CustomEvent("nyro:power"));
        });
      });
      if (!root.querySelector('input[name="power-mode"]:checked')) document.getElementById("power-auto").checked = true;
    }
    var warmAll = document.getElementById("warm-all-toggle");
    if (warmAll) {
      try { warmAll.checked = window.localStorage.getItem("nyroWarmAllOnBattery") === "on"; } catch (e) { /* default off */ }
      warmAll.addEventListener("change", function () {
        try { window.localStorage.setItem("nyroWarmAllOnBattery", warmAll.checked ? "on" : "off"); } catch (e) { /* works without storage */ }
        window.dispatchEvent(new CustomEvent("nyro:power"));
      });
    }
    var aura = document.getElementById("aura-toggle");
    if (aura) {
      try { aura.checked = window.localStorage.getItem("nyroAura") !== "off"; } catch (e) { /* default on */ }
      aura.addEventListener("change", function () {
        try { window.localStorage.setItem("nyroAura", aura.checked ? "on" : "off"); } catch (e) { /* works without storage */ }
        window.dispatchEvent(new CustomEvent("nyro:aura", { detail: { on: aura.checked } }));
      });
    }
  }

  window.addEventListener("DOMContentLoaded", init);
  document.addEventListener("htmx:afterSettle", function (event) {
    if (event.target.id === "main" || event.target === document.body) init();
  });
})();
