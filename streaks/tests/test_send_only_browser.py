"""The send-only controls in assets/js/send-all.js, driven in a real Chromium
against a fake helper (fetch is replaced; nothing leaves the page)."""

import json
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

from streaks.tests.test_missing_popup import FAKE, launch

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/send-all.js"

PAGE = """
<div class="send-split">
<button type="button" data-send-all data-helper="http://127.0.0.1:18765"
        data-sends="/inbox/sends/" data-csrf="t" data-account="1" data-profile=""
        data-emoji="1">Send now</button>
<button type="button" data-send-menu aria-haspopup="true" aria-expanded="false"
        aria-controls="send-menu">More</button>
<div id="send-menu" hidden>
  <button type="button" data-send-only="@sam">Only Sam</button>
  <button type="button" data-send-only-list="send-waiting-handles">All waiting</button>
</div>
</div>
<button type="button" id="ask" data-send-only="@zed">Send only to Zed</button>
<p id="outside">outside</p>
<script id="send-all-handles" type="application/json">["@mia", "@sam", "@zed"]</script>
<script id="send-waiting-handles" type="application/json">["@sam", "@zed", 5]</script>
"""


def drive(actions):
    """Load the page with the script, call `actions(page)`, return its result."""
    from playwright.sync_api import sync_playwright

    cfg = {
        "last": {},
        "reply": {"count": 0, "failed_names": [], "missing": []},
        "readNow": True,
    }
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
            page.goto("http://site.test/", wait_until="load")
            page.evaluate(FAKE, cfg)
            page.add_script_tag(path=str(SCRIPT))
            return actions(page)
        finally:
            browser.close()


def run_body(page):
    page.wait_for_timeout(100)
    calls = [c for c in page.evaluate("window.calls") if c["url"].endswith("/run")]
    return json.loads(calls[0]["body"]) if calls else None


class SendOnlyBrowserTests(SimpleTestCase):
    def test_a_chat_button_sends_to_that_chat_only(self):
        def go(page):
            page.click("#ask")
            return run_body(page)

        body = drive(go)
        self.assertEqual(body["handles"], ["@zed"])
        self.assertIs(body["emoji"], True)
        self.assertIs(body["dry_run"], False)

    def test_the_menu_item_sends_to_one_chat(self):
        def go(page):
            page.click("[data-send-menu]")
            page.click("[data-send-only='@sam']")
            return run_body(page)

        self.assertEqual(drive(go)["handles"], ["@sam"])

    def test_the_waiting_list_item_sends_the_waiting_handles_only(self):
        def go(page):
            page.click("[data-send-menu]")
            page.click("[data-send-only-list]")
            return run_body(page)

        # The non-string entry is dropped; @mia (already sent) is not in the list.
        self.assertEqual(drive(go)["handles"], ["@sam", "@zed"])

    def test_send_now_still_sends_to_every_streak_chat(self):
        def go(page):
            page.click("[data-send-all]")
            return run_body(page)

        self.assertEqual(drive(go)["handles"], ["@mia", "@sam", "@zed"])

    def test_the_arrow_opens_and_closes_the_menu(self):
        def go(page):
            seen = []
            menu = page.locator("#send-menu")
            seen.append(menu.is_hidden())
            page.click("[data-send-menu]")
            seen.append(menu.is_visible())
            seen.append(page.get_attribute("[data-send-menu]", "aria-expanded"))
            page.click("#outside")
            seen.append(menu.is_hidden())
            page.click("[data-send-menu]")
            page.keyboard.press("Escape")
            seen.append(menu.is_hidden())
            seen.append(page.get_attribute("[data-send-menu]", "aria-expanded"))
            return seen

        self.assertEqual(drive(go), [True, True, "true", True, True, "false"])

    def test_controls_are_disabled_while_a_send_runs(self):
        def go(page):
            page.click("#ask")
            page.wait_for_timeout(100)
            return [
                page.is_disabled("#ask"),
                page.is_disabled("[data-send-menu]"),
                page.is_disabled("[data-send-all]"),
            ]

        self.assertEqual(drive(go), [True, True, True])

    def test_a_second_press_during_a_run_sends_nothing_more(self):
        def go(page):
            page.click("#ask")
            page.wait_for_timeout(100)
            page.evaluate("document.querySelector('#ask').click()")
            page.wait_for_timeout(100)
            return [
                c for c in page.evaluate("window.calls") if c["url"].endswith("/run")
            ]

        self.assertEqual(len(drive(go)), 1)

    def test_an_empty_waiting_list_says_so_and_sends_nothing(self):
        def go(page):
            page.evaluate(
                "document.getElementById('send-waiting-handles').textContent = '[]'"
            )
            page.click("[data-send-menu]")
            page.click("[data-send-only-list]")
            page.wait_for_timeout(100)
            return page.evaluate("window.toasts"), run_body(page)

        toasts, body = drive(go)
        self.assertEqual(toasts, ["No streak chats to send to."])
        self.assertIsNone(body)
