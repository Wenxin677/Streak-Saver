import unittest
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from inbox import checks
from inbox.adapters.fake import FakeConnector
from inbox.tests.helpers import PASSWORD, make_account

STEPS = [
    "Opened a chat",
    "Found the message box",
    "Found the sticker button",
]


class Base(TestCase):
    def setUp(self):
        self.account = make_account("cy")
        self.launched = []
        patcher = mock.patch.object(checks, "launcher", self.launched.append)
        patcher.start()
        self.addCleanup(patcher.stop)
        cache.clear()
        self.assertTrue(self.client.login(username="cy", password=PASSWORD))

    def run_job(self, connector, probe=False):
        checks.execute(self.launched.pop(), connector, probe=probe)


class InboxPageTests(Base):
    def test_button_shown_when_connected_only(self):
        url = reverse("inbox:inbox")
        body = self.client.get(url).content.decode()
        self.assertIn("Check inbox now", body)
        self.assertIn("Press Check inbox now.", body)
        make_account("zed", connected=False)
        self.client.login(username="zed", password=PASSWORD)
        body = self.client.get(url).content.decode()
        self.assertNotIn("Check inbox now", body)
        self.assertIn("Connect TikTok", body)

    def test_post_starts_one_check(self):
        self.client.post(reverse("inbox:check"))
        self.client.post(reverse("inbox:check"), HTTP_HX_REQUEST="true")
        self.assertEqual(len(self.launched), 1)

    def test_htmx_post_returns_the_polled_panel(self):
        response = self.client.post(reverse("inbox:check"), HTTP_HX_REQUEST="true")
        self.assertContains(response, 'id="inbox-check"')
        self.assertContains(response, "hx-trigger")

    def test_status_refreshes_the_page_once_finished(self):
        self.client.post(reverse("inbox:check"))
        url = reverse("inbox:check_status")
        running = self.client.get(url)
        self.assertContains(running, "hx-trigger")
        self.assertNotIn("HX-Refresh", running)
        self.run_job(FakeConnector())
        done = self.client.get(url)
        self.assertEqual(done["HX-Refresh"], "true")
        self.assertNotContains(done, "hx-trigger")

    def test_not_connected_cannot_start(self):
        make_account("zed", connected=False)
        self.client.login(username="zed", password=PASSWORD)
        self.client.post(reverse("inbox:check"))
        self.assertEqual(self.launched, [])

    def test_another_users_state_never_shows(self):
        self.client.post(reverse("inbox:check"))  # cy is running
        make_account("dee")
        self.client.login(username="dee", password=PASSWORD)
        body = self.client.get(reverse("inbox:check_status")).content.decode()
        self.assertNotIn("hx-trigger", body)
        self.assertNotIn("Checking your inbox", body)
        page = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertNotIn("Checking your inbox", page)


class DryRunTests(Base):
    def test_test_connection_stores_and_shows_the_steps(self):
        self.client.post(reverse("inbox:test"))
        self.assertEqual(cache.get(f"inbox-test-running:{self.account.pk}"), "probe")
        fake = FakeConnector()
        self.run_job(fake, probe=True)
        steps = cache.get(f"inbox-test-probe:{self.account.pk}")["steps"]
        self.assertEqual([label for label, _ in steps], STEPS)
        self.assertTrue(all(ok for _, ok in steps))
        body = self.client.get(reverse("inbox:test_status")).content.decode()
        for label in STEPS:
            self.assertIn(f"{label}: ok", body)
        self.assertIn("Nothing was sent.", body)
        self.assertEqual(fake.sent, [])

    def test_the_thread_gets_the_probe_flag(self):
        self.client.post(reverse("inbox:test"))
        with (
            mock.patch.object(checks, "execute") as execute,
            mock.patch.object(checks.threading, "Thread") as thread,
        ):
            checks._in_thread(self.account.pk)
            thread.call_args.kwargs["target"]()
        execute.assert_called_once_with(self.account.pk, probe=True)

    def test_inbox_button_does_no_probe(self):
        self.client.post(reverse("inbox:check"))
        self.assertEqual(cache.get(f"inbox-test-running:{self.account.pk}"), True)

    def test_a_missing_element_shows_not_found(self):
        class NoButton(FakeConnector):
            def probe(self):
                return [(STEPS[0], True), (STEPS[1], True), (STEPS[2], False)]

        self.client.post(reverse("inbox:test"))
        self.run_job(NoButton(), probe=True)
        body = self.client.get(reverse("inbox:test_status")).content.decode()
        self.assertIn("Found the sticker button: not found", body)

    def test_the_connector_is_made_and_closed_when_probing(self):
        fake = FakeConnector()
        fake.close = mock.Mock()
        with (
            mock.patch.object(checks, "connector_for", return_value=fake),
            mock.patch("inbox.services.connector_for", return_value=fake),
        ):
            self.client.post(reverse("inbox:test"))
            checks.execute(self.launched.pop(), probe=True)
        fake.close.assert_called_once()
        self.assertTrue(cache.get(f"inbox-test-probe:{self.account.pk}")["steps"])

    def test_a_held_send_lock_gives_the_busy_note_and_no_check(self):
        cache.add(f"streak-run:{self.account.pk}", True, 60)
        self.client.post(reverse("inbox:test"))
        self.run_job(FakeConnector(), probe=True)
        self.account.refresh_from_db()
        self.assertIsNone(self.account.checked_at)
        self.assertFalse(checks.is_running(self.account))
        body = self.client.get(reverse("inbox:test_status")).content.decode()
        self.assertIn("already running", body)

    def test_a_failed_check_skips_the_probe(self):
        fake = FakeConnector()
        fake.inbox = mock.Mock(side_effect=checks.TikTokError("down"))
        self.client.post(reverse("inbox:test"))
        self.run_job(fake, probe=True)
        self.assertIsNone(checks.probe_result(self.account))


PAGE = """
<div data-e2e="chat-list-item"><span data-e2e="chat-nickname">Mia</span></div>
<div contenteditable="true"></div>
<button data-e2e="sticker-button"
  onclick="window.clicked = true">sticker</button>
"""


class BrowserProbeTests(SimpleTestCase):
    def run_probe(self, html):
        from playwright.sync_api import sync_playwright

        from inbox.adapters.browser import BrowserConnector
        from inbox.tests.test_browser_page import _launch

        try:
            with sync_playwright() as pw:
                browser = _launch(pw)
                page = browser.new_page()
                page.set_content(html)
                connector = BrowserConnector({})
                connector._messages_page = lambda: page
                steps = connector.probe()
                clicked = page.evaluate("!!window.clicked")
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        return steps, clicked

    def test_finds_the_box_and_button_and_does_not_click_it(self):
        steps, clicked = self.run_probe(PAGE)
        self.assertEqual(steps, [(label, True) for label in STEPS])
        self.assertFalse(clicked)

    def test_missing_elements_are_not_ok(self):
        row = PAGE.split("\n")[1]
        steps, _ = self.run_probe(f"{row}<div contenteditable='true'></div>")
        self.assertEqual([ok for _, ok in steps], [True, True, False])
