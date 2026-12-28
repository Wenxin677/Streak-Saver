"""The "Nyro needs an update" bar from assets/js/autoread.js, driven in a
real Chromium against a fake helper (fetch is replaced; nothing leaves the page)."""

from contextlib import contextmanager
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
     data-settings="/inbox/connection/" data-latest="/latest" data-import="/x"
     data-csrf="t"></div>
<main id="main"></main>
"""
FAKE_FETCH = """
window.helperReply = {reply};
window.siteVersion = null;
window.fetch = (url) => {{
  if (url === "/latest") {{
    const card = `<div data-card-nyro data-version="${{window.siteVersion}}"></div>`;
    const text = () => Promise.resolve(card);
    return Promise.resolve({{ ok: true, redirected: false, text }});
  }}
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


@contextmanager
def site(want, reply, *, token=True, settings_page=False, linked=True):
    """A tab with the script running: yields (page, load). `load()` opens the
    page again in the same tab."""
    from playwright.sync_api import sync_playwright

    body = PAGE.format(want=want)
    if not linked:
        body = body.replace('data-linked="1"', 'data-linked=""')
    if settings_page:
        body = body.replace(
            '<main id="main">', '<main id="main"><div id="helper-connect"></div>'
        )
    html = "<!doctype html><html><body>" + body + "</body></html>"
    with sync_playwright() as pw:
        try:
            browser = launch(pw)
        except Exception as exc:  # noqa: BLE001
            raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        try:
            page = browser.new_page()
            # A real origin, so localStorage works.
            page.route(
                "http://site.test/**",
                lambda route: route.fulfill(content_type="text/html", body=html),
            )

            def load():
                page.goto("http://site.test/", wait_until="load")
                page.evaluate(FAKE_FETCH.format(reply=reply))
                if not token:
                    page.evaluate("localStorage.removeItem('laptopHelperToken')")
                page.add_script_tag(path=str(SCRIPT))
                page.wait_for_timeout(400)

            load()
            yield page, load
        finally:
            browser.close()


def bar(page):
    """The link in the update bar, or None when there is no bar."""
    link = page.locator("[data-nyro-old] a")
    assert page.locator("[data-nyro-old]").count() <= 1
    return link.get_attribute("href") if link.count() else None


def come_back(page):
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(300)


def change_tab(page, settings):
    page.evaluate(
        """(settings) => {
          const main = document.getElementById("main");
          main.innerHTML = settings ? '<div id="helper-connect"></div>' : "";
          main.dispatchEvent(new Event("htmx:afterSettle", { bubbles: true }));
        }""",
        settings,
    )
    page.wait_for_timeout(300)


SETTINGS = "/inbox/connection/"


class HelperUpdateNoticeTests(SimpleTestCase):
    def first_bar(self, want, reply, **options):
        with site(want, reply, **options) as (page, _):
            return bar(page)

    def test_an_older_helper_shows_a_bar_that_links_to_settings(self):
        self.assertEqual(self.first_bar(9, '{"version": 8}'), SETTINGS)

    def test_a_helper_with_no_version_counts_as_older(self):
        self.assertEqual(self.first_bar(9, '{"can_scan": true}'), SETTINGS)

    def test_an_up_to_date_helper_shows_nothing(self):
        self.assertIsNone(self.first_bar(9, '{"version": 9}'))
        self.assertIsNone(self.first_bar(9, '{"version": 10}'))

    def test_a_helper_that_is_not_running_shows_nothing(self):
        self.assertIsNone(self.first_bar(9, "null"))

    def test_no_saved_token_shows_nothing(self):
        self.assertIsNone(self.first_bar(9, '{"version": 1}', token=False))

    def test_an_account_not_linked_yet_still_shows_the_bar(self):
        self.assertEqual(self.first_bar(9, '{"version": 8}', linked=False), SETTINGS)

    def test_the_settings_page_is_left_to_its_own_update_button(self):
        self.assertIsNone(self.first_bar(9, '{"version": 1}', settings_page=True))

    def test_the_bar_stays_and_comes_back_on_every_load(self):
        with site(9, '{"version": 8}') as (page, load):
            page.wait_for_timeout(16000)  # longer than the old pop-up lasted
            self.assertEqual(bar(page), SETTINGS)
            load()
            self.assertEqual(bar(page), SETTINGS)

    def test_the_bar_goes_once_the_helper_is_updated(self):
        with site(9, '{"version": 8}') as (page, _):
            page.evaluate("window.helperReply = {version: 9}")
            come_back(page)
            self.assertIsNone(bar(page))

    def test_a_tab_left_open_notices_a_newer_site_version(self):
        with site(9, '{"version": 9}') as (page, _):
            page.evaluate("window.siteVersion = 10")
            come_back(page)
            self.assertEqual(bar(page), SETTINGS)

    def test_the_bar_hides_on_settings_and_is_checked_again_after_it(self):
        with site(9, '{"version": 8}') as (page, _):
            change_tab(page, settings=True)
            self.assertIsNone(bar(page))
            page.evaluate("window.helperReply = {version: 9}")  # updated there
            change_tab(page, settings=False)
            self.assertIsNone(bar(page))

    def test_the_bar_is_back_after_settings_if_nothing_was_updated(self):
        with site(9, '{"version": 8}') as (page, _):
            change_tab(page, settings=True)
            change_tab(page, settings=False)
            self.assertEqual(bar(page), SETTINGS)


class HelperVersionOnPageTests(TestCase):
    def test_every_signed_in_page_carries_the_version_the_site_hands_out(self):
        from django.contrib.auth import get_user_model

        get_user_model().objects.create_user("owner", password="pw-for-tests-1")
        self.client.login(username="owner", password="pw-for-tests-1")
        body = self.client.get(reverse("home")).content.decode()
        self.assertIn(f'data-version="{laptop_install.helper_version()}"', body)
        self.assertIn(f'data-settings="{reverse("inbox:connection")}"', body)
        self.assertIn(f'data-latest="{reverse("inbox:profile")}"', body)

    def test_the_profile_card_carries_the_version_for_a_tab_left_open(self):
        from django.contrib.auth import get_user_model

        get_user_model().objects.create_user("owner", password="pw-for-tests-1")
        self.client.login(username="owner", password="pw-for-tests-1")
        body = self.client.get(reverse("inbox:profile")).content.decode()
        self.assertRegex(
            body,
            f'data-card-nyro [^>]*data-version="{laptop_install.helper_version()}"',
        )
