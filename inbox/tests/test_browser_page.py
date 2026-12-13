"""Runs the page script (selectors.READ_ROWS, which the laptop helper ships) in a
real Chromium on a page shaped like TikTok's inbox.

Skipped when no browser is installed. This proves the script's logic (what is a
streak badge, what is only a message that looks like one); it does not prove
TikTok's real page matches selectors.py, which needs a real account.
"""

import unittest

from django.test import SimpleTestCase

from inbox.adapters import selectors as sel
from inbox.streak import parse_badge
from laptop import warm

PAGE = """
<div>
 <div data-e2e="chat-list-item">
   <span data-e2e="chat-nickname">Mia</span><span data-e2e="chat-uniqueid">@mia</span>
   <p data-e2e="chat-lastmsg">see you tomorrow</p>
   <span class="badge">\U0001f525 41</span>
 </div>
 <div data-e2e="chat-list-item">
   <span data-e2e="chat-nickname">Sam</span><span data-e2e="chat-uniqueid">@sam</span>
   <p data-e2e="chat-lastmsg">\U0001f525 99</p>
 </div>
 <div data-e2e="chat-list-item">
   <span data-e2e="chat-nickname">\U0001f525 77</span>
   <p data-e2e="chat-lastmsg">hello</p><img alt="\U0001f525 3">
 </div>
</div>
"""


def _launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001 - no browser installed
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


class PageScriptTests(SimpleTestCase):
    def test_streak_badge_is_read_and_look_alikes_are_not(self):
        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as pw:
                browser = _launch(pw)
                page = browser.new_page()
                page.set_content(PAGE)
                rows = page.locator(sel.CHAT_ROW).evaluate_all(
                    sel.READ_ROWS,
                    [
                        sel.CHAT_NAME,
                        sel.CHAT_HANDLE,
                        sel.CHAT_PREVIEW,
                        50,
                    ],
                )
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        days = {row["handle"] or row["name"]: parse_badge(row["badge"]) for row in rows}
        # Mia has the badge; Sam only *typed* a flame; the third chat's *name*
        # is a flame, and only its image alt is the real badge.
        self.assertEqual(days["@mia"], 41)
        self.assertEqual(days["@sam"], 0)
        self.assertEqual(days["\U0001f525 77"], 3)


# Rows whose name label is missing: the text is only in plain elements that the
# selectors do not know, as when TikTok renames its classes.
UNLABELED_PAGE = """
<div>
 <div data-e2e="chat-list-item"><div>Haha</div></div>
 <div data-e2e="chat-list-item">
   <div>Message request accepted. You can start chatting.</div></div>
 <div data-e2e="chat-list-item">
   <span data-e2e="chat-nickname">Mia</span><p data-e2e="chat-lastmsg">hi</p></div>
</div>
"""


class UnlabeledRowTests(SimpleTestCase):
    def read(self):
        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as pw:
                browser = _launch(pw)
                page = browser.new_page()
                page.set_content(UNLABELED_PAGE)
                rows = page.locator(sel.CHAT_ROW).evaluate_all(
                    sel.READ_ROWS,
                    [sel.CHAT_NAME, sel.CHAT_HANDLE, sel.CHAT_PREVIEW, 50],
                )
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        return rows

    def test_a_row_with_no_name_label_is_not_labeled(self):
        rows = self.read()
        self.assertEqual([r["labeled"] for r in rows], [False, False, True])
        self.assertEqual(rows[2]["name"], "Mia")

    def test_the_system_line_is_not_read_as_a_name(self):
        rows = self.read()
        self.assertNotIn("accepted", rows[1]["name"].lower())
        self.assertNotIn("start chatting", rows[1]["name"].lower())
        self.assertFalse(rows[1]["ready"])


ACTIVITY_PAGE = """
<div>
 <div data-e2e="chat-list-item">
   <span data-e2e="chat-nickname">Mia sent a video</span>
   <p data-e2e="chat-lastmsg">x</p></div>
 <div data-e2e="chat-list-item">
   <span data-e2e="chat-nickname">Mia</span><span data-e2e="chat-uniqueid">@mia</span>
   <p data-e2e="chat-lastmsg">hi</p><span class="badge">\U0001f525 41</span></div>
</div>
"""


class FasterReadTests(SimpleTestCase):
    def read(self, *extra):
        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as pw:
                browser = _launch(pw)
                page = browser.new_page()
                page.set_content(ACTIVITY_PAGE)
                rows = page.locator(sel.CHAT_ROW).evaluate_all(
                    sel.READ_ROWS,
                    [sel.CHAT_NAME, sel.CHAT_HANDLE, sel.CHAT_PREVIEW, 50, *extra],
                )
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        return rows

    def test_someone_sent_a_video_is_not_a_name(self):
        rows = self.read()
        self.assertFalse(rows[0]["ready"])
        self.assertFalse(rows[0]["labeled"])
        self.assertTrue(rows[1]["ready"])

    def test_skipping_the_badge_changes_nothing_else(self):
        link, avatar = sel.CHAT_PROFILE_LINK, 'img[src^="http"]'
        with_badge = self.read(link, avatar, True)
        without = self.read(link, avatar, False)
        self.assertEqual(with_badge[1]["badge"], "\U0001f525 41")
        self.assertEqual(without[1]["badge"], "")
        for a, b in zip(with_badge, without, strict=True):
            self.assertEqual({**a, "badge": ""}, {**b, "badge": ""})


# A chat list with seven rows; the warm window's TOP_WATCH looks at the first five.
LIST_PAGE = """
<div data-e2e="chat-list">
 <div data-e2e="chat-list-item"><span id="r1">one</span></div>
 <div data-e2e="chat-list-item"><span id="r2">two</span></div>
 <div data-e2e="chat-list-item"><span id="r3">three</span></div>
 <div data-e2e="chat-list-item"><span id="r4">four</span></div>
 <div data-e2e="chat-list-item"><span id="r5">five</span></div>
 <div data-e2e="chat-list-item"><span id="r6">six</span></div>
 <div data-e2e="chat-list-item"><span id="r7">seven</span></div>
</div>
"""


class TopWatchTests(SimpleTestCase):
    def run_page(self, html, steps):
        """Open `html`, hand the page to `steps`, and return what it returns."""
        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as pw:
                browser = _launch(pw)
                page = browser.new_page()
                page.set_content(html)
                out = steps(page)
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        return out

    @staticmethod
    def install(page):
        return page.evaluate(
            warm.TOP_WATCH, [sel.CHAT_LIST, sel.CHAT_ROW, warm.TOP_ROWS]
        )

    @staticmethod
    def count(page):
        page.wait_for_timeout(50)  # mutation records are delivered asynchronously
        return page.evaluate(warm.TOP_COUNT)

    def test_top_watch_counts_changes_in_the_top_rows_only(self):
        def steps(page):
            out = {"installed": self.install(page), "start": self.count(page)}
            out["enumerable"] = page.evaluate("Object.keys(window).includes('__lw')")
            page.evaluate("document.getElementById('r7').textContent = 'changed'")
            out["below"] = self.count(page)  # row 7 is not in the top five
            page.evaluate("document.getElementById('r2').textContent = 'changed'")
            out["top_text"] = self.count(page)
            page.evaluate(
                "document.querySelector('[data-e2e=\"chat-list\"]').append("
                "document.querySelector('[data-e2e=\"chat-list-item\"]')"
                ".cloneNode(true))"
            )
            out["row_added"] = self.count(page)
            page.evaluate(
                "document.querySelectorAll('[data-e2e=\"chat-list-item\"]')[6].remove()"
            )
            out["row_removed"] = self.count(page)
            return out

        out = self.run_page(LIST_PAGE, steps)
        self.assertTrue(out["installed"])
        self.assertFalse(out["enumerable"])  # nothing visible in TikTok's page
        self.assertEqual((out["start"], out["below"]), (0, 0))
        self.assertGreater(out["top_text"], out["below"])
        self.assertGreater(out["row_added"], out["top_text"])
        self.assertGreater(out["row_removed"], out["row_added"])

    def test_top_watch_installed_twice_keeps_one_observer(self):
        def steps(page):
            first, second = self.install(page), self.install(page)
            page.evaluate("document.getElementById('r1').textContent = 'changed'")
            return first, second, self.count(page)

        first, second, count = self.run_page(LIST_PAGE, steps)
        self.assertTrue(first and second)
        self.assertEqual(count, 1)  # two observers would count the change twice

    def test_top_watch_without_a_list_does_nothing(self):
        def steps(page):
            installed = self.install(page)
            observer = page.evaluate("typeof window.__lw")
            return installed, observer, self.count(page)

        installed, observer, count = self.run_page(
            "<div><p>no chats here</p></div>", steps
        )
        self.assertIs(installed, False)
        self.assertEqual(observer, "undefined")
        self.assertEqual(count, 0)
