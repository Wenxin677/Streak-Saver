"""Database and cache calls work while a Playwright browser is open.

Playwright's sync API keeps an event loop running in its thread, which makes
Django refuse database and cache calls there (SynchronousOnlyOperation). A
failed check then neither saved its error nor released its lock. This runs a
real Chromium; skipped when no browser is installed.
"""

import unittest

from django.core.cache import cache
from django.test import TransactionTestCase

from inbox import services
from inbox.adapters.base import Connector, TikTokError
from inbox.tests.helpers import make_account

_CHROMIUM = "/opt/pw-browsers/chromium"


class SignedOut(Connector):
    def inbox(self):
        raise TikTokError("TikTok signed you out. Connect your account again.")


class CheckWithBrowserOpenTests(TransactionTestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright

        self.account = make_account()  # before the browser: see the docstring
        pw = sync_playwright().start()
        self.addCleanup(pw.stop)
        try:
            try:
                browser = pw.chromium.launch()
            except Exception:  # noqa: BLE001 - no browser on the default path
                browser = pw.chromium.launch(executable_path=_CHROMIUM)
        except Exception as exc:  # noqa: BLE001 - no browser installed
            raise unittest.SkipTest(f"no browser available: {exc}") from exc
        self.addCleanup(browser.close)

    def test_a_failed_check_saves_its_error_and_frees_the_lock(self):
        account = self.account
        with self.assertRaises(TikTokError):
            services.check(account, SignedOut())
        account.refresh_from_db()
        self.assertEqual(
            account.last_error, "TikTok signed you out. Connect your account again."
        )
        self.assertIsNone(cache.get(f"inbox-check:{account.pk}"))
