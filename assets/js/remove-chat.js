// Remove a chat that has no streak, with 5 seconds to undo. The row is hidden and
// replaced by an Undo bar with a Confirm remove button to skip the wait; only when the 5 seconds run out is the removal sent to
// the site. Closing the page in that time removes nothing. Text is set with
// textContent only.
(function () {
  "use strict";
  var SECONDS = 5;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }

  function start(button) {
    var row = button.closest(".convo, .pick-tile, .chat-card");
    if (!row || row.classList.contains("removing")) return;
    var name = button.dataset.name || "this chat";
    var left = SECONDS;
    var bar = el("div", "convo undo-bar");
    bar.setAttribute("role", "status");
    var label = el("span", "convo-text");
    var actions = el("span", "undo-actions");
    var undo = el("button", "btn sm line", "Undo");
    undo.type = "button";
    var confirm = el("button", "btn sm", "Confirm remove");
    confirm.type = "button";
    actions.appendChild(undo);
    actions.appendChild(confirm);
    bar.appendChild(label);
    bar.appendChild(actions);
    row.classList.add("removing");
    row.hidden = true;
    row.parentNode.insertBefore(bar, row.nextSibling);

    function paint() { label.textContent = name + " removed. Undo in " + left + "s"; }
    paint();

    var timer = setInterval(function () {
      left -= 1;
      if (left > 0) { paint(); return; }
      clearInterval(timer);
      commit();
    }, 1000);

    undo.addEventListener("click", function () {
      clearInterval(timer);
      bar.remove();
      row.hidden = false;
      row.classList.remove("removing");
    });

    confirm.addEventListener("click", function () {
      clearInterval(timer);
      commit();
    });

    function commit() {
      label.textContent = "Removing " + name + "...";
      undo.disabled = true;
      confirm.disabled = true;
      fetch(button.dataset.url, {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": button.dataset.csrf }
      }).then(function (r) {
        if (r.ok) { bar.remove(); row.remove(); return; }
        return r.json().then(function (d) { return d && d.error; }, function () { return ""; })
          .then(function (msg) { fail(msg || "Could not remove " + name + "."); });
      }, function () { fail("Could not reach the site. " + name + " was not removed."); });
    }

    function fail(text) {
      label.textContent = text;
      confirm.hidden = true;
      undo.textContent = "Dismiss";
      undo.disabled = false;
      undo.onclick = function () { bar.remove(); row.hidden = false; row.classList.remove("removing"); };
    }
  }

  document.addEventListener("click", function (e) {
    var button = e.target.closest("[data-remove-chat]");
    if (button) { e.preventDefault(); start(button); }
  });
})();
