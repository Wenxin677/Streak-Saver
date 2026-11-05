"""The "helper needs an update" notice from assets/js/autoread.js, driven in a
real Chromium against a fake helper (fetch is replaced; nothing leaves the page)."""

from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from inbox import laptop_install

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/autoread.js"

# `state` says what the fake helper answers; /scan is never reached in these
# pages because the 30 minute clock has not run out.
PAGE = """
<div id="autoread" hidden data-linked="1" data-account="1" data-profile=""
     data-url="http://127.0.0.1:18765" data-version="{want}"
     data-settings="/inbox/connection/" data-import="/x" data-csrf="t"></div>
"""
FAKE_FETCH = """
window.helperReply = {reply};
window.fetch = (url) => {{
  if (window.helperReply === null) return Promise.reject(new Error("down"));
  return Promise.resolve({{
    status: 200,
    text: () => Promise.resolve(JSON.stringify(window.helperReply)),
  }});
}};
localStorage.setItem("laptopHelperToken", "tok");
localStorage.setItem("autoReadAt1", String(Date.now()));
"""


def launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


def run(want, reply, *, token=True, settings_page=False, visits=1):
    """For each of `visits` page loads in one tab: (error notices shown, the link
    in the notice or None)."""
    from playwright.sync_api import sync_playwright

    body = PAGE.format(want=want)
    if settings_page:
        body += '<div id="helper-connect"></div>'
    html = "<!doctype html><html><body>" + body + "</body></html>"
    with sync_playwright() as pw:
        try:
            browser = launch(pw)
        except Exception as exc:  # noqa: BLE001
            raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        try:
            page = browser.new_page()
            # A real origin, so localStorage and sessionStorage work.
            page.route(
                "http://site.test/**",
                lambda route: route.fulfill(content_type="text/html", body=html),
            )
            seen = []
            for _ in range(visits):
                page.goto("http://site.test/", wait_until="load")
                page.evaluate(FAKE_FETCH.format(reply=reply))
                if not token:
                    page.evaluate("localStorage.removeItem('laptopHelperToken')")
                page.add_script_tag(path=str(SCRIPT))
                page.wait_for_timeout(400)
                link = page.locator(".toast-link")
                seen.append(
                    (
                        page.locator(".toast-error").count(),
                        link.get_attribute("href") if link.count() else None,
                    )
                )
            return seen
        finally:
            browser.close()


class HelperUpdateNoticeTests(SimpleTestCase):
    def test_an_older_helper_shows_a_notice_that_links_to_settings(self):
        self.assertEqual(
            run(9, '{"version": 8, "can_scan": true}'), [(1, "/inbox/connection/")]
        )

    def test_a_helper_with_no_version_counts_as_older(self):
        self.assertEqual(run(9, '{"can_scan": true}'), [(1, "/inbox/connection/")])

    def test_an_up_to_date_helper_shows_nothing(self):
        self.assertEqual(run(9, '{"version": 9}'), [(0, None)])
        self.assertEqual(run(9, '{"version": 10}'), [(0, None)])

    def test_a_helper_that_is_not_running_shows_nothing(self):
        self.assertEqual(run(9, "null"), [(0, None)])

    def test_no_saved_token_shows_nothing(self):
        self.assertEqual(run(9, '{"version": 1}', token=False), [(0, None)])

    def test_the_settings_page_is_left_to_its_own_check_helper_button(self):
        self.assertEqual(run(9, '{"version": 1}', settings_page=True), [(0, None)])

    def test_the_notice_shows_once_per_tab(self):
        seen = run(9, '{"version": 8}', visits=2)
        self.assertEqual([n for n, _ in seen], [1, 0])


class HelperVersionOnPageTests(TestCase):
    def test_every_signed_in_page_carries_the_version_the_site_hands_out(self):
        from django.contrib.auth import get_user_model

        get_user_model().objects.create_user("owner", password="pw-for-tests-1")
        self.client.login(username="owner", password="pw-for-tests-1")
        body = self.client.get(reverse("home")).content.decode()
        self.assertIn(f'data-version="{laptop_install.helper_version()}"', body)
        self.assertIn(f'data-settings="{reverse("inbox:connection")}"', body)
