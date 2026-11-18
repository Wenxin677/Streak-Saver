"""The "Chat not found" pop-up that assets/js/send-all.js opens after Send now,
driven in a real Chromium against a fake helper and a fake site (fetch is
replaced; nothing leaves the page). Time is a fake clock."""

import json
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/send-all.js"

PAGE = """
<button type="button" data-send-all data-helper="http://127.0.0.1:18765"
        data-sends="/inbox/sends/" data-csrf="t" data-account="1" data-profile=""
        data-emoji="1">Send now</button>
<script id="send-all-handles" type="application/json">["a", "b", "c"]</script>
"""

# `cfg.last` is the helper's last-run result; `cfg.reply` is what the site answers
# to the sends POST (null makes the site unreachable).
FAKE = """
(cfg) => {
  window.calls = [];
  window.toasts = [];
  window.readNowCalls = 0;
  window.showToast = (text, bad) => window.toasts.push(text);
  if (cfg.readNow !== null) {
    window.nyroReadNow = () => {
      window.readNowCalls += 1;
      return Promise.resolve(cfg.readNow);
    };
  }
  window.fetch = (url, opts) => {
    opts = opts || {};
    const method = opts.method || "GET";
    window.calls.push({ method, url, body: opts.body || null });
    let status = 200, data = {};
    if (url.startsWith("http://127.0.0.1")) {
      const path = url.replace("http://127.0.0.1:18765", "");
      if (path === "/run") status = 202;
      else if (path === "/status") data = { running: false, last: cfg.last };
    } else if (cfg.reply === null) {
      return Promise.reject(new Error("down"));
    } else {
      data = cfg.reply;
    }
    return Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  localStorage.setItem("laptopHelperToken", "tok");
}
"""

LAST = {
    "sent_handles": ["a"],
    "emoji_handles": [],
    "failed_handles": ["b", "c"],
    "missing_handles": ["b", "c"],
    "problem": "",
}


def launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


def chat(pk, name, *candidates):
    return {
        "pk": pk,
        "name": name,
        "candidates": [{"pk": 90 + pk, "name": c} for c in candidates],
    }


def run(reply, *, last=LAST, read_now=True, path="/", then=None):
    """Press Send now with a helper that finishes at once, then return `then(page)`."""
    from playwright.sync_api import sync_playwright

    cfg = {"last": last, "reply": reply, "readNow": read_now}
    html = "<!doctype html><html><body>" + PAGE + "</body></html>"
    with sync_playwright() as pw:
        try:
            browser = launch(pw)
        except Exception as exc:  # noqa: BLE001
            raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        try:
            page = browser.new_page()
            page.clock.install()
            page.route(
                "http://site.test/**",
                lambda route: route.fulfill(content_type="text/html", body=html),
            )
            page.goto("http://site.test" + path, wait_until="load")
            page.evaluate(FAKE, cfg)
            page.add_script_tag(path=str(SCRIPT))
            page.click("[data-send-all]")
            for _ in range(3):
                page.wait_for_timeout(50)
                page.clock.run_for(2100)
            page.wait_for_timeout(100)
            return then(page)
        finally:
            browser.close()


def dialog_text(page):
    return page.locator("dialog.missing-dialog").inner_text()


def sends_body(page):
    sent = [c for c in page.evaluate("window.calls") if c["url"] == "/inbox/sends/"]
    return json.loads(sent[0]["body"])


class MissingPopupTests(SimpleTestCase):
    def test_missing_chats_open_the_popup_with_their_names(self):
        reply = {
            "count": 1,
            "failed_names": ["Bo", "Cy"],
            "missing": [chat(2, "Bo"), chat(3, "Cy")],
        }

        def check(page):
            return (
                page.locator("dialog.missing-dialog[open]").count(),
                page.locator("dialog.missing-dialog h2").inner_text(),
                dialog_text(page),
            )

        shown, title, text = run(reply, then=check)
        self.assertEqual(shown, 1)
        self.assertEqual(title, "Chat not found")
        self.assertIn(
            "Nyro could not find Bo, Cy in your TikTok inbox. "
            "Did they change their username or picture?",
            text,
        )
        self.assertNotIn("Possible match", text)
        self.assertNotIn("Keep trying", text)
        self.assertNotIn("skip", text)

    def test_the_missing_handles_are_sent_with_the_sends(self):
        reply = {"count": 1, "failed_names": [], "missing": []}
        last = {**LAST, "missing_handles": ["b", 7, None, "c"]}
        body = run(reply, last=last, then=sends_body)
        self.assertEqual(body["missing"], ["b", "c"])
        self.assertEqual(body["failed"], ["b", "c"])

    def test_no_missing_no_popup(self):
        reply = {"count": 1, "failed_names": [], "missing": []}
        count = run(reply, then=lambda p: p.locator("dialog").count())
        self.assertEqual(count, 0)

    def test_a_helper_without_missing_handles_sends_an_empty_list_and_shows_no_popup(
        self,
    ):
        old = {"sent_handles": ["a"], "emoji_handles": [], "failed_handles": ["b"]}
        reply = {"count": 1, "failed_names": ["Bo"], "missing": []}

        def check(page):
            return sends_body(page)["missing"], page.locator("dialog").count()

        self.assertEqual(run(reply, last=old, then=check), ([], 0))

    def test_an_old_server_reply_without_missing_shows_the_old_toast(self):
        reply = {"count": 1, "failed_names": ["Bo", "Cy"]}

        def check(page):
            return page.locator("dialog").count(), page.evaluate("window.toasts")

        dialogs, toasts = run(reply, then=check)
        self.assertEqual(dialogs, 0)
        self.assertEqual(len(toasts), 2)  # "Sending in ..." and the result
        self.assertIn("Sent to 1, 2 could not be sent (Bo, Cy).", toasts[-1])

    def test_the_popup_lists_possible_matches(self):
        reply = {
            "count": 1,
            "failed_names": ["Bo"],
            "missing": [chat(2, "Bo", "Bobby", "Bo B", "Bo Bee", "Fourth One")],
        }
        items = run(
            reply,
            then=lambda p: (
                p.locator("dialog.missing-dialog li").all_inner_texts(),
                dialog_text(p),
            ),
        )
        lines, text = items
        self.assertEqual(lines, ["Possible match: Bobby, Bo B, Bo Bee"])
        self.assertNotIn("Fourth One", text)
        self.assertIn("Check the dashboard to confirm if it is the same person.", text)

    def test_no_candidates_means_no_check_the_dashboard_sentence(self):
        reply = {"count": 1, "failed_names": ["Bo"], "missing": [chat(2, "Bo")]}
        text = run(reply, then=dialog_text)
        self.assertNotIn("Check the dashboard", text)

    def test_the_popup_links_to_the_dashboard(self):
        reply = {"count": 1, "failed_names": ["Bo"], "missing": [chat(2, "Bo")]}

        def link(page):
            found = page.locator("dialog.missing-dialog a")
            return found.get_attribute("href") if found.count() else None

        self.assertEqual(run(reply, path="/inbox/", then=link), "/")

    def test_the_popup_has_no_dashboard_link_on_the_dashboard(self):
        reply = {"count": 1, "failed_names": ["Bo"], "missing": [chat(2, "Bo")]}
        found = run(
            reply, path="/", then=lambda p: p.locator("dialog.missing-dialog a").count()
        )
        self.assertEqual(found, 0)

    def test_yes_calls_read_now(self):
        reply = {"count": 1, "failed_names": ["Bo"], "missing": [chat(2, "Bo")]}

        def check(page):
            page.get_by_role("button", name="Yes, read my chats").click()
            page.wait_for_timeout(100)
            return (
                page.locator("dialog").count(),
                page.evaluate("window.readNowCalls"),
                page.evaluate("window.toasts"),
            )

        dialogs, calls, toasts = run(reply, read_now=True, then=check)
        self.assertEqual((dialogs, calls), (0, 1))
        self.assertNotIn("Open Settings and press Read chats.", toasts)

    def test_yes_says_where_to_go_when_no_read_could_start(self):
        reply = {"count": 1, "failed_names": ["Bo"], "missing": [chat(2, "Bo")]}

        def check(page):
            page.get_by_role("button", name="Yes, read my chats").click()
            page.wait_for_timeout(100)
            return page.evaluate("window.toasts")

        toasts = run(reply, read_now=False, then=check)
        self.assertEqual(toasts[-1], "Open Settings and press Read chats.")

    def test_the_popup_has_no_read_button_without_read_now(self):
        reply = {"count": 1, "failed_names": ["Bo"], "missing": [chat(2, "Bo")]}

        def check(page):
            return (
                page.get_by_role("button", name="Yes, read my chats").count(),
                page.get_by_role("button", name="Close").count(),
            )

        self.assertEqual(run(reply, read_now=None, then=check), (0, 1))

    def test_close_and_escape_remove_the_popup(self):
        reply = {"count": 1, "failed_names": ["Bo"], "missing": [chat(2, "Bo")]}

        def by_button(page):
            page.get_by_role("button", name="Close").click()
            page.wait_for_timeout(100)
            return page.locator("dialog").count()

        def by_escape(page):
            page.keyboard.press("Escape")
            page.wait_for_timeout(100)
            return page.locator("dialog").count()

        self.assertEqual(run(reply, then=by_button), 0)
        self.assertEqual(run(reply, then=by_escape), 0)

    def test_the_first_button_has_focus(self):
        reply = {"count": 1, "failed_names": ["Bo"], "missing": [chat(2, "Bo")]}
        label = run(
            reply, then=lambda p: p.evaluate("document.activeElement.textContent")
        )
        self.assertEqual(label, "Yes, read my chats")

    def test_malformed_entries_in_the_reply_are_dropped(self):
        reply = {
            "count": 1,
            "failed_names": [],
            "missing": [None, {"pk": "2", "name": "Str"}, {"pk": 3}, chat(4, "Good")],
        }
        text = run(reply, then=dialog_text)
        self.assertIn("Nyro could not find Good in your TikTok inbox.", text)

    def test_helper_text_is_never_html(self):
        evil = "<img src=x onerror=window.hacked=1>"
        reply = {
            "count": 1,
            "failed_names": [evil],
            "missing": [chat(2, evil, evil, "<b>x</b>")],
        }

        def check(page):
            return (
                page.locator("dialog img, dialog b").count(),
                page.evaluate("window.hacked === undefined"),
                page.locator("dialog.missing-dialog li").all_inner_texts(),
                dialog_text(page),
            )

        tags, safe, lines, text = run(reply, then=check)
        self.assertEqual(tags, 0)
        self.assertTrue(safe)
        self.assertEqual(lines, [f"Possible match: {evil}, <b>x</b>"])
        self.assertIn(f"Nyro could not find {evil} in your TikTok inbox.", text)
