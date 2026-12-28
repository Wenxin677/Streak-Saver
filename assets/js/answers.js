// Answers on the dashboard and the Streaks page feel instant: the card or notice
// goes at once and the answer is saved in the background (a 204 means saved).
// Anything else puts it back with a message. keepalive lets the request finish
// when the owner leaves the page. Without this script the forms post as usual.
(() => {
  const CARD = "[data-answer]"; // its value: the chat's number, or "number:list"
  const TIMEOUT_MS = 30000;
  const pending = new Set(); // chats whose answer is on its way
  const saved = new Set(); // cards answered; a page fetched earlier may still list them
  const unsent = new Map(); // card -> handle that Send now must no longer go to
  let stale = false; // the page's figures or its "more" list are out of date
  let newest = 0; // only the newest refresh is used
  let mergedSince = false; // a merge changed chats the next refresh must redraw

  const main = () => document.getElementById("main");

  const chatOf = (key) => key.split(":")[0];

  // Takes a handle out of the Streaks page's Send now list, or puts it back.
  function sendTo(handle, on) {
    const list = document.getElementById("send-all-handles");
    if (!list || !document.querySelector("#main [data-streaks-page]")) return;
    const handles = JSON.parse(list.textContent);
    if (handles.includes(handle) === on) return;
    list.textContent = JSON.stringify(on ? handles.concat(handle) : handles.filter((h) => h !== handle));
  }

  // A ticked chat that has gone must not stay chosen for "Send to 1 selected".
  function untick(card) {
    const box = card.querySelector("[data-pick-send]:checked");
    if (!box) return;
    box.checked = false;
    box.dispatchEvent(new Event("change", { bubbles: true }));
  }

  // Hides every answered card, whichever copy of the page is on screen, and a
  // section once nothing is left in it.
  function sync() {
    document.querySelectorAll(CARD).forEach((card) => {
      card.hidden = pending.has(card.dataset.answer) || saved.has(card.dataset.answer);
      if (card.hidden) untick(card);
    });
    unsent.forEach((handle) => sendTo(handle, false));
    document.querySelectorAll("[data-answer-list]").forEach((list) => {
      list.hidden = !list.querySelector(CARD + ":not([hidden]), .more, [data-keep]");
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
    // A newer answer about this chat: what an older one hid may show again.
    [saved, unsent].forEach((done) =>
      Array.from(done.keys()).forEach((key) => chatOf(key) === chatOf(chat) && done.delete(key)),
    );
    const name = card.dataset.name;
    const body = new URLSearchParams(new FormData(form));
    // The account the card belongs to, even if the owner switches right after.
    body.set("account", card.dataset.account);
    const merged = "merged" in form.dataset;
    const onStreaks = Boolean(card.closest("#main") && document.querySelector("#main [data-streaks-page]"));
    const changesStreaks = onStreaks || body.get("streak") === "1" || merged;
    const section = card.closest("section");
    const hasMore = Boolean(section && section.querySelector(".more"));
    const handle = "unsend" in form.dataset ? card.dataset.handle : null;
    const wasSent = handle && sendHandles().includes(handle);
    if (wasSent) unsent.set(chat, handle);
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
        // A "number:list" card can come back (the chat is marked again elsewhere),
        // so it is taken out of the page, not remembered. Pages fetched ahead of
        // time are dropped on every save, so the next one is up to date.
        if (chat.includes(":")) {
          document.querySelectorAll('[data-answer="' + chat + '"]').forEach((el) => {
            untick(el);
            el.remove();
          });
        } else {
          saved.add(chat);
        }
        sync();
        unsent.delete(chat); // the list on screen is right; later pages are fresh
        if (merged) {
          mergedSince = true;
          window.showToast(name + ": kept the streak and history.");
        }
        if (changesStreaks || hasMore) stale = true;
        refresh();
      })
      .catch((status) => {
        pending.delete(chat);
        if (unsent.delete(chat)) sendTo(handle, true);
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

  function sendHandles() {
    const list = document.getElementById("send-all-handles");
    return list ? JSON.parse(list.textContent) : [];
  }

  // Once nothing is on its way, brings in today's figures, who Send now goes to
  // and the next cards, without redrawing the rest of the page.
  function refresh() {
    const nav = window.streakNav;
    if (!stale || pending.size || !nav) return;
    const onPage = (root) => {
      const marker = root.querySelector("[data-streaks-page]");
      if (marker) return { kind: "streaks:" + marker.dataset.account, update: updateStreaks };
      const button = root.querySelector(".dash [data-send-all]");
      return button && { kind: "home:" + button.dataset.account, update };
    };
    const account = () => {
      const here = main() && onPage(document);
      return here && here.kind;
    };
    const mine = ++newest;
    const before = account();
    if (!before) return; // another page: it is drawn fresh next time
    const address = nav.address();
    nav
      .fetchPage(address)
      .then((html) => {
        if (html === null || mine !== newest || pending.size || account() !== before) return;
        if (nav.address() !== address) return;
        const page = new DOMParser().parseFromString(html, "text/html");
        const now = onPage(page);
        if (!now || now.kind !== before) return;
        stale = false;
        now.update(page);
        sync();
      })
      .catch(() => {}); // the answers are saved; the next page load shows the rest
  }

  function copy(node) {
    const out = document.importNode(node, true);
    [out, ...out.querySelectorAll(".rise")].forEach((el) => el.classList.remove("rise"));
    return out;
  }

  // Makes the part of the page that `selector` names the same as in `page`,
  // adding it before `next` or taking it away as needed.
  function swapPart(page, selector, next) {
    const old = document.querySelector("#main " + selector);
    const now = page.querySelector("#main " + selector);
    if (old && now) old.replaceWith(copy(now));
    else if (old) old.remove();
    else if (now && next) next.before(copy(now));
  }

  // The Streaks page: counts, hint, Send now list and notices. The cards stay as
  // they are unless the server now lists different ones (or two chats merged).
  function updateStreaks(page) {
    const handles = page.getElementById("send-all-handles");
    const list = document.getElementById("send-all-handles");
    if (handles && list) list.textContent = handles.textContent;
    swapPart(page, "[data-filter]");
    swapPart(page, ".toolbar-hint", document.querySelector("#main .chats-main"));
    swapPart(page, ".attention", document.querySelector("#main .chats-main"));

    const grid = document.querySelector("#main #chat-list");
    const gridNow = page.querySelector("#main #chat-list");
    const keys = (root) => Array.from(root.querySelectorAll(CARD + ":not([hidden])"), (c) => c.dataset.answer).join();
    if (!grid || !gridNow || mergedSince || keys(grid) !== keys(gridNow) || !keys(gridNow)) {
      const ticked = Array.from(document.querySelectorAll("#main [data-pick-send]:checked"), (b) => b.value);
      swapPart(page, ".chats-main");
      document.querySelectorAll("#main [data-pick-send]").forEach((box) => {
        box.checked = ticked.includes(box.value);
      });
    }
    mergedSince = false;
    const first = document.querySelector("#main [data-pick-send]");
    if (first) first.dispatchEvent(new Event("change", { bubbles: true })); // relabels Send now
    if (document.activeElement === document.body) {
      const target = document.querySelector("#main #chat-list button") || main();
      if (target === main()) target.setAttribute("tabindex", "-1");
      target.focus({ preventScroll: true });
    }
  }

  function update(page) {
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

    swapPart(page, '[data-answer-list="notfound"]');

    const list = document.querySelector('#main [data-answer-list="new"]');
    if (!list) return;
    const listNow = page.querySelector('[data-answer-list="new"]');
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
