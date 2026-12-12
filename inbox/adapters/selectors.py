"""Everything that depends on how TikTok's Messages page is built.

TikTok changes its page without notice, and none of these were checked against
the live site when this was written. When a check or a send stops working, run
`manage.py tiktok_snapshot`, look at the saved page, and fix the values here.
This is the only file that should need to change.
"""

MESSAGES_URL = "https://www.tiktok.com/messages?lang=en"
LOGIN_URL = "https://www.tiktok.com/login"

# One chat in the list on the left.
CHAT_ROW = '[data-e2e="dm-new-conversation-item"], [data-e2e="chat-list-item"]'
# Inside a row: the display name and the @name (the @name may be missing).
CHAT_NAME = '[data-e2e="dm-new-conversation-nickname"], [data-e2e="chat-nickname"]'
CHAT_HANDLE = '[data-e2e="chat-uniqueid"]'
# The scrolling box that holds the chat rows.
CHAT_LIST = (
    '[data-e2e="dm-new-conversation-list"], [data-e2e="chat-list"], [class*="ChatList"]'
)
# Inside a row: the link to the contact's profile; its @user is the stable key.
CHAT_PROFILE_LINK = 'a[href*="/@"]'
# Inside a row: the contact's profile picture (an <img> with an https link).
CHAT_AVATAR = (
    '[data-e2e*="avatar" i] img[src^="http"], img[class*="Avatar" i][src^="http"], '
    'img[src^="http"]'
)
# Inside a row: the last message and its time.
CHAT_PREVIEW = '[data-e2e="chat-lastmsg"], [class*="LastMessage"], [class*="PText"]'
# The box you type in, once a chat is open.
MESSAGE_INPUT = (
    '[data-e2e="message-input-area"] [contenteditable="true"], '
    'div[contenteditable="true"]'
)
# The sticker button next to the box, and the stickers in the panel it opens.
STICKER_BUTTON = '[data-e2e="sticker-button"], [aria-label*="ticker" i]'
STICKER_ITEM = '[data-e2e="sticker-item"], [class*="Sticker"] img'
# One message bubble in the open chat; counted to confirm a send (unverified).
MESSAGE_ITEM = '[data-e2e="chat-item"], [class*="ChatItem"], [class*="MessageItem"]'

# A captcha / "verify you are human" puzzle covering the page.
CAPTCHA = (
    '#captcha-verify-container, [id*="captcha" i], [class*="captcha" i], '
    'iframe[src*="captcha"]'
)

# The signed-in account's own profile link in the page's navigation (best guess,
# unverified like the others). Never a link inside a chat row.
OWN_PROFILE_LINK = (
    'a[data-e2e="nav-profile"], a[data-e2e="profile-icon"], [data-e2e="nav-profile"] a'
)

# The cookie that says "signed in".
SESSION_COOKIE = "sessionid"

# Runs in the page on the rows Playwright found (its lookup reaches into shadow
# DOM, where document.querySelectorAll does not). For each chat row it returns
# the name, @name, last message and the text of the streak badge. The badge is
# a small element of its own that holds only a flame and a number; the name and
# the last message are excluded,
# so a contact typing "🔥 99" cannot fake a streak (inbox/streak.py).
READ_ROWS = """
(found, [
  nameSel, handleSel, previewSel, limit,
  linkSel = 'a[href*="/@"]', avatarSel = 'img[src^="http"]', withBadge = true,
]) => {
  const text = (el) => (el ? el.textContent.trim() : "");
  const flame = /^\\s*(\\u{1F525}\\s*\\d{1,4}|\\d{1,4}\\s*\\u{1F525})\\s*$/u;
  return found.slice(0, limit).map((row) => {
    const skip = withBadge ? new Set(row.querySelectorAll(
      `${nameSel}, ${handleSel}, ${previewSel}`)) : null;
    let badge = "";
    // The laptop read passes withBadge false: it never uses the badge, and this
    // walk over every element of every row is the costliest part of the script.
    for (const el of (withBadge ? row.querySelectorAll("*") : [])) {
      if (el.children.length) continue;
      let inside = false;
      for (const s of skip) if (s.contains(el)) { inside = true; break; }
      if (inside) continue;
      const own = el.tagName === "IMG" ? (el.alt || "") : text(el);
      if (flame.test(own)) { badge = own.trim(); break; }
    }
    // TikTok's name label changes; fall back to the row's first line of text
    // that is not the last message, the time, or the badge. Text that reads like
    // an activity line ("You sent a sticker") or repeats the last message is
    // never a name.
    const previewText = text(row.querySelector(previewSel));
    const activity = new RegExp(
      "^(you\\\\s+)?(sent|shared|replied|reacted|liked|forwarded)\\\\b"
      + "|^\\\\S+\\\\s+(sent|shared|replied to|reacted to)\\\\s+"
      + "(a|an|you|your|the)\\\\b",
      "i");
    const system = new RegExp(
      "this message type isn.t supported|download tiktok app"
      + "|message request accepted|you can start chatting", "i");
    const wrong = (s) => !s || activity.test(s) || system.test(s) || s === previewText;
    // A time or date ("· 10:57", "· 11/5/2026") is never a name either.
    const notName = (s) => wrong(s) || flame.test(s)
      || /^[\\s\\u00b7\\u2022.\\-\\u2013\\u2014]*(\\d|$)/.test(s);
    let name = text(row.querySelector(nameSel));
    // "ready" means the row's own name label has loaded; until then the row only
    // shows its last message, which must not be read as a name.
    const ready = !wrong(name);
    // "labeled": the name came from the row's own name label, so it is the
    // contact's name even if it is only symbols ("^.^", a lone emoji).
    const labeled = ready && !!name;
    if (wrong(name)) {
      name = "";
      // On screen the name is the first line of the row, above the last message.
      for (const line of (row.innerText || "").split("\\n")) {
        const own = line.trim();
        if (own && !notName(own) && !(previewText && own.includes(previewText))) {
          name = own;
        }
        if (own) break;
      }
      const prev = new Set(row.querySelectorAll(previewSel));
      for (const el of (name ? [] : row.querySelectorAll("*"))) {
        if (el.children.length) continue;
        let inPrev = false;
        for (const p of prev) if (p.contains(el)) { inPrev = true; break; }
        const own = text(el);
        if (inPrev || notName(own)) continue;
        name = own;
        break;
      }
    }
    const a = row.querySelector(linkSel);
    const m = /@([A-Za-z0-9._-]+)/.exec(a ? a.getAttribute("href") || "" : "");
    const img = row.querySelector(avatarSel);
    return {
      name,
      avatar: img ? img.getAttribute("src") || "" : "",
      link: m ? m[1] : "",
      handle: text(row.querySelector(handleSel)),
      preview: text(row.querySelector(previewSel)),
      unread: !!row.querySelector('[class*="nread"], [data-e2e*="unread"]'),
      badge,
      ready,
      labeled,
    };
  });
}
"""

# Runs in the page with [OWN_PROFILE_LINK, CHAT_ROW]. Returns the signed-in
# account's own username (no "@") from the first matching link that is not inside
# a chat row, else "". The helper checks the value again.
READ_ME = """
([linkSel, rowSel]) => {
  const host = "(?:https://www[.]tiktok[.]com)?";
  const own = new RegExp("^" + host + "/@([A-Za-z0-9_.]{2,24})(?:[/?#]|$)");
  for (const a of document.querySelectorAll(linkSel)) {
    if (a.closest(rowSel)) continue;
    const m = own.exec(a.getAttribute("href") || "");
    if (m) return m[1];
  }
  return "";
}
"""
