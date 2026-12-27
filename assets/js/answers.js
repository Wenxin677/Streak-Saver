// The dashboard's "Same person?" and "New chats" answers feel instant: the card
// goes at once and the answer is saved in the background (a 204 means saved).
// Anything else puts the card back with a message. keepalive lets the request
// finish when the owner leaves the page. Without this script the forms post as
// usual.
(() => {
  const CARD = "[data-answer]"; // its value is the chat's number
  const TIMEOUT_MS = 30000;
  const pending = new Set(); // chats whose answer is on its way
  const saved = new Set(); // chats answered; a page fetched earlier may still list them
  let stale = false; // the page's figures or its "more" list are out of date
  let newest = 0; // only the newest refresh is used

  const main = () => document.getElementById("main");

  // Hides every answered card, whichever copy of the page is on screen, and the
  // New chats section once nothing is left in it.
  function sync() {
    document.querySelectorAll(CARD).forEach((card) => {
      card.hidden = pending.has(card.dataset.answer) || saved.has(card.dataset.answer);
    });
    document.querySelectorAll("[data-answer-list]").forEach((list) => {
      list.hidden = !list.querySelector(CARD + ":not([hidden]), .more");
    });
  }

  // The card with the focus is about to go: move on to the next one.
  function moveFocus(card) {
    const cards = Array.from(document.querySelectorAll(CARD)).filter((c) => c === card || !c.hidden);
    const at = cards.indexOf(card);
    const next = cards[at + 1] || cards[at - 1];
    const target = next ? next.querySelector("button") : main();
    if (!target) return;
    if (!next) target.setAttribute("tabindex", "-1");
    target.focus({ preventScroll: true });
    return target;
  }

  function send(form, card, button) {
    const chat = card.dataset.answer;
    if (pending.has(chat)) return;
    const name = card.dataset.name;
    const body = new URLSearchParams(new FormData(form));
    // The account the card belongs to, even if the owner switches right after.
    body.set("account", card.dataset.account);
    const changesStreaks = body.get("streak") === "1" || "merged" in form.dataset;
    const hasMore = Boolean(card.closest("section").querySelector(".more"));
    const focused = card.contains(document.activeElement);
    pending.add(chat);
    const movedTo = focused ? moveFocus(card) : null;
    sync();

    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), TIMEOUT_MS);
    window
      .fetch(form.getAttribute("action"), {
        method: "POST",
        body,
        credentials: "same-origin",
        headers: { "X-Background": "1" },
        redirect: "manual", // a login page is a failure, not an answer
        keepalive: true,
        signal: abort.signal,
      })
      .then((response) => {
        if (response.status !== 204) throw response.status;
        pending.delete(chat);
        saved.add(chat);
        sync();
        if ("merged" in form.dataset) window.showToast(name + ": kept the streak and history.");
        if (changesStreaks || hasMore) stale = true;
        refresh();
      })
      .catch((status) => {
        pending.delete(chat);
        sync();
        window.showToast(
          status === 409
            ? "That suggestion about " + name + " is no longer there. Reload the page to see the list."
            : "Could not save your answer about " + name + ". Please try again.",
          true,
        );
        const lost = document.activeElement === document.body || document.activeElement === movedTo;
        if (focused && lost && button && button.isConnected) button.focus({ preventScroll: true });
        refresh();
      })
      .finally(() => clearTimeout(timer));
  }

  // Once nothing is on its way, brings in today's figures, who Send now goes to
  // and the next cards, without redrawing the rest of the page.
  function refresh() {
    const nav = window.streakNav;
    if (!stale || pending.size || !nav) return;
    const account = () => {
      const button = document.querySelector("#main .dash [data-send-all]");
      return button && button.dataset.account;
    };
    const mine = ++newest;
    const before = account();
    if (!before) return; // not on the dashboard: it is drawn fresh next time
    nav
      .fetchPage(nav.address())
      .then((html) => {
        if (html === null || mine !== newest || pending.size || account() !== before) return;
        const page = new DOMParser().parseFromString(html, "text/html");
        const button = page.querySelector("[data-send-all]");
        if (!button || button.dataset.account !== before) return;
        stale = false;
        update(page);
        sync();
      })
      .catch(() => {}); // the answers are saved; the next page load shows the rest
  }

  function update(page) {
    const copy = (node) => {
      const out = document.importNode(node, true);
      out.classList.remove("rise");
      return out;
    };
    ["#send-all-handles", "#send-waiting-handles"].forEach((id) => {
      const old = document.querySelector(id);
      const now = page.querySelector(id);
      if (old && now) old.textContent = now.textContent;
    });
    // Today's figures, the words under Nyro and the send menu; never the canvas.
    [".today", ".pet-copy", ".pet > .pet-ask, .pet > .pet-say"].forEach((selector) => {
      const old = document.querySelector("#main :is(" + selector + ")");
      const now = page.querySelector(selector);
      if (old && now) old.replaceWith(copy(now));
    });
    const menu = document.querySelector("#main .send-menu");
    const menuNow = page.querySelector(".send-menu");
    if (menu && menuNow) menu.replaceChildren(...copy(menuNow).childNodes);

    const rename = document.querySelector("#main .rename[data-answer]");
    const renameNow = page.querySelector(".rename[data-answer]");
    if (rename && saved.has(rename.dataset.answer)) {
      if (renameNow) rename.replaceWith(copy(renameNow));
      else rename.remove();
    }

    const list = document.querySelector("#main [data-answer-list]");
    if (!list) return;
    const listNow = page.querySelector("[data-answer-list]");
    const more = list.querySelector(".more");
    if (more) more.remove();
    if (!listNow) return;
    listNow.querySelectorAll(CARD).forEach((card) => {
      if (!list.querySelector('[data-answer="' + Number(card.dataset.answer) + '"]')) list.append(copy(card));
    });
    const moreNow = listNow.querySelector(".more");
    if (moreNow) list.append(copy(moreNow));
  }

  document.addEventListener("submit", (event) => {
    const form = event.target.closest("form[data-answer-form]");
    const card = form && form.closest(CARD);
    if (!card || event.defaultPrevented || !window.showToast) return;
    event.preventDefault();
    send(form, card, event.submitter);
  });
  document.addEventListener("htmx:afterSwap", sync);
  document.addEventListener("htmx:afterSettle", sync);
})();
