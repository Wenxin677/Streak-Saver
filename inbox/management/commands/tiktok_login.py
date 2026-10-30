"""Sign in to TikTok once, in a real browser window, and save the session.

Run this on your own computer (a window must open):

    uv run python manage.py tiktok_login

It writes tiktok-session.json. Upload that file on the site's TikTok page. The
file is as powerful as your TikTok password: do not share it, do not commit it.
"""

import json
import os
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from inbox.adapters import selectors as sel

WAIT_MS = 5 * 60 * 1000


class Command(BaseCommand):
    help = "Open TikTok in a browser window, sign in, and save the session to a file."

    def add_arguments(self, parser):
        parser.add_argument("--out", default="tiktok-session.json")

    def handle(self, *args, out, **options):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        from playwright.sync_api import sync_playwright

        path = Path(out)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=False)
            context = browser.new_context(locale="en-US")
            page = context.new_page()
            page.goto(sel.LOGIN_URL)
            self.stdout.write(
                "Sign in to TikTok in the window. Waiting up to 5 minutes..."
            )
            try:
                self._wait_for_cookie(context, page)
            except PlaywrightTimeout as exc:
                browser.close()
                raise CommandError("No sign-in within 5 minutes.") from exc
            state = context.storage_state()
            browser.close()
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle)
        self.stdout.write(
            f"Saved {path}. Upload it on the site's TikTok page, then delete it."
        )

    def _wait_for_cookie(self, context, page):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        waited = 0
        while waited < WAIT_MS:
            if any(c["name"] == sel.SESSION_COOKIE for c in context.cookies()):
                page.wait_for_timeout(2000)  # let TikTok finish setting cookies
                return
            page.wait_for_timeout(1000)
            waited += 1000
        raise PlaywrightTimeout("sign-in")
