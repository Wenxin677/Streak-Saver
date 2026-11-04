// Streak picker: search, All / Lit filter and the live "lit" count. The tiles
// work without this script (the checkboxes are real form fields); this only
// narrows the list and counts. No HTML is built from page text.
(function () {
  "use strict";
  var form = document.querySelector("[data-picker]");
  if (!form) return;
  var tiles = Array.prototype.slice.call(form.querySelectorAll("[data-pick-tile]"));
  var search = form.querySelector("[data-pick-search]");
  var count = form.querySelector("[data-pick-count]");
  var none = form.querySelector("[data-pick-none]");
  var buttons = form.querySelectorAll("[data-pick-filter]");
  var filter = "all";

  function lit(tile) { return tile.querySelector(".pick-streak").checked; }

  function apply() {
    var q = (search.value || "").trim().toLowerCase();
    var shown = 0;
    tiles.forEach(function (tile) {
      if (tile.classList.contains("removing")) return;
      var ok = (!q || tile.dataset.name.indexOf(q) !== -1) && (filter === "all" || lit(tile));
      tile.hidden = !ok;
      if (ok) shown += 1;
    });
    none.hidden = shown > 0;
    count.textContent = tiles.filter(function (t) { return t.isConnected && lit(t); }).length;
  }

  search.addEventListener("input", apply);
  form.addEventListener("change", function (e) {
    if (e.target.classList.contains("pick-streak")) apply();
  });
  buttons.forEach(function (button) {
    button.addEventListener("click", function () {
      filter = button.dataset.pickFilter;
      buttons.forEach(function (b) { b.setAttribute("aria-pressed", b === button ? "true" : "false"); });
      apply();
    });
  });
  // Pressing Enter in the search box must not submit the form.
  search.addEventListener("keydown", function (e) { if (e.key === "Enter") e.preventDefault(); });
  apply();
})();
