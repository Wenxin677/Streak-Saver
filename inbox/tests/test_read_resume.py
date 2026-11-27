"""A read that outlives its page, and Read now after Settings was the first page,
for assets/js/autoread.js in a real Chromium against a fake helper (fetch is
replaced; nothing leaves the page). Time is a fake clock."""

import json
from unittest import SkipTest

from django.test import SimpleTestCase

from inbox.tests.test_autoread_progress import (
    FAKE_FETCH,
    IDLE,
    PAGE,
    SCRIPT,
    calls,
    done,
    launch,
    panel,
    reading,
    tick,
)

FAKE_HTMX = """
() => {
  window.swaps = [];
  window.htmx = { ajax: (method, url, opts) => {
    window.swaps.push(opts);
    const target = document.querySelector(opts.target);
    const html = '<main id="main">fresh</main>';
    if (opts.swap === "outerHTML") target.outerHTML = html;
    else target.innerHTML = html;
    return Promise.resolve();
  } };
}
"""


def cfg_for(scans, status=None, storage=None):
    return {
        "scans": scans,
        "status": status or IDLE,
        "storage": storage or {},
        "importReply": {"new": 1, "renames": 0, "changed": []},
    }


def load(page, cfg, extra=""):
    """Open the site page once more (localStorage stays) and start the script."""
    html = (
        "<!doctype html><html><body>" + PAGE.format(known=5) + extra + "</body></html>"
    )
    page.route(
        "http://site.test/**",
        lambda route: route.fulfill(content_type="text/html", body=html),
    )
    page.goto("http://site.test/", wait_until="load")
    page.evaluate(FAKE_FETCH, cfg)


def imports(page):
    return [c for c in calls(page) if c["url"] == "/inbox/import/"]


def browse(then):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        try:
            browser = launch(pw)
        except Exception as exc:  # noqa: BLE001
            raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        try:
            page = browser.new_page()
            page.clock.install()
            return then(page)
        finally:
            browser.close()


class ResumeTests(SimpleTestCase):
    def test_a_read_is_picked_up_and_imported_after_a_full_reload(self):
        def check(page):
            load(page, cfg_for([reading(1)]))
            page.add_script_tag(path=str(SCRIPT))
            tick(page)
            started = page.evaluate("localStorage.getItem('autoReadRun')")
            # The owner follows a link: a full load, the read ends meanwhile.
            busy = {**IDLE, "scanning": True}
            load(page, cfg_for([reading(1), done(2)], status=busy))
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(100)
            seen = panel(page)
            tick(page)
            page.wait_for_timeout(100)
            return (
                started,
                seen,
                imports(page),
                panel(page),
                page.evaluate("localStorage.getItem('autoReadRun')"),
            )

        started, seen, sent, after, record = browse(check)
        self.assertEqual(json.loads(started)["account"], 1)
        self.assertFalse(seen["hidden"])  # progress shown at once after the reload
        self.assertEqual(len(sent), 1)
        self.assertEqual(len(json.loads(sent[0]["body"])["chats"]), 2)
        self.assertTrue(after["hidden"])
        self.assertIsNone(record)

    def test_a_finished_unimported_read_is_imported_once_on_the_next_load(self):
        def check(page):
            load(page, cfg_for([reading(1)]))
            page.add_script_tag(path=str(SCRIPT))
            tick(page)
            load(page, cfg_for([done(2)]))  # status idle: the read already ended
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(200)
            first = len(imports(page))
            load(page, cfg_for([done(2)]))  # a later load: nothing left to import
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(200)
            return first, len(imports(page))

        self.assertEqual(browse(check), (1, 0))

    def test_a_read_another_tab_already_imported_is_not_imported_again(self):
        def check(page):
            # This tab started the read, so it owes the import ...
            load(page, cfg_for([reading(1), done(2)]))
            page.add_script_tag(path=str(SCRIPT))
            tick(page)
            # ... but another tab got there first: it imports a read by clearing
            # the shared record and noting the time (what importRead does).
            page.evaluate(
                "localStorage.removeItem('autoReadRun');"
                " localStorage.setItem('autoReadAt1', String(Date.now() + 1000))"
            )
            tick(page)
            page.wait_for_timeout(100)
            return len(imports(page)), panel(page)

        sent, after = browse(check)
        self.assertEqual(sent, 0)
        self.assertTrue(after["hidden"])

    def test_a_read_started_elsewhere_shows_as_progress_and_is_not_imported(self):
        def check(page):
            busy = {**IDLE, "scanning": True}
            load(
                page,
                cfg_for(
                    [reading(3), done(2)],
                    status=busy,
                    storage={"autoReadAt1": "9999999999999"},
                ),
            )
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(100)
            seen = panel(page)
            tick(page, 2)
            return seen, panel(page), imports(page)

        seen, after, sent = browse(check)
        self.assertFalse(seen["hidden"])
        self.assertTrue(after["hidden"])
        self.assertEqual(sent, [])  # the page that started it imports it

    def test_two_poll_loops_never_run(self):
        def check(page):
            busy = {**IDLE, "scanning": True}
            load(page, cfg_for([reading(3)], status=busy))
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(100)
            page.evaluate("window.calls.length = 0")
            tick(page)
            return [c for c in calls(page) if c["url"].endswith("/scan")]

        self.assertEqual(len(browse(check)), 1)


class SettingsFirstTests(SimpleTestCase):
    def test_read_now_works_after_settings_was_the_first_page(self):
        def check(page):
            load(
                page,
                cfg_for([reading(1)]),
                extra='<button id="helper-connect">Connect</button>',
            )
            page.evaluate("localStorage.removeItem('laptopHelperToken')")
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(100)
            # Pairing happens on Settings, then the owner changes tab.
            page.evaluate(
                """() => {
                  localStorage.setItem("laptopHelperToken", "tok");
                  const b = document.createElement("button");
                  b.setAttribute("data-read-now", "");
                  document.body.appendChild(b);
                }"""
            )
            page.click("[data-read-now]")
            page.wait_for_timeout(100)
            return [c for c in calls(page) if c["method"] == "POST"]

        posts = browse(check)
        self.assertEqual([c["url"] for c in posts], ["http://127.0.0.1:18765/scan"])

    def test_settings_does_not_read_by_itself_or_warn_but_resumes(self):
        def check(page):
            load(
                page,
                cfg_for([reading(1)], status={**IDLE, "version": 1}),
                extra='<button id="helper-connect">Connect</button>',
            )
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(200)
            return [c for c in calls(page) if c["method"] == "POST"], page.locator(
                ".toast"
            ).count()

        posts, toasts = browse(check)
        self.assertEqual(posts, [])
        self.assertEqual(toasts, 0)

    def test_read_now_says_not_connected_when_the_token_is_still_missing(self):
        def check(page):
            load(
                page, cfg_for([reading(1)]), extra="<button data-read-now>Read</button>"
            )
            page.evaluate("localStorage.removeItem('laptopHelperToken')")
            page.add_script_tag(path=str(SCRIPT))
            page.click("[data-read-now]")
            return page.locator(".toast").inner_text()

        self.assertIn("not connected to Nyro", browse(check))


class RefreshTests(SimpleTestCase):
    def test_one_main_remains_after_the_read_refreshes_the_page(self):
        def check(page):
            load(page, cfg_for([done(1)]), extra='<main id="main">old</main>')
            page.evaluate(FAKE_HTMX)
            page.add_script_tag(path=str(SCRIPT))
            tick(page)
            page.wait_for_timeout(100)
            return page.locator("main#main").count(), page.evaluate("window.swaps")

        mains, swaps = browse(check)
        self.assertEqual(len(swaps), 1)
        self.assertEqual(swaps[0]["swap"], "outerHTML")
        self.assertEqual(mains, 1)
