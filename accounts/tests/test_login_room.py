"""The sign-in page's living room (assets/js/streak-pet.js, data-room="login"),
drawn in a real Chromium against the live test server.

Skipped when no browser is installed, or when it has no WebGL 2 (then the page
shows its flame fallback instead of the room).
"""

import unittest

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse

# SwiftShader draws on the CPU, so the tests also run where there is no graphics card.
GL_ARGS = ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--no-sandbox"]


def _launch(pw):
    try:
        return pw.chromium.launch(args=GL_ARGS)
    except Exception:  # noqa: BLE001 - no bundled browser; try the system one
        return pw.chromium.launch(
            executable_path="/opt/pw-browsers/chromium", args=GL_ARGS
        )


class LoginRoomTests(StaticLiveServerTestCase):
    def setUp(self):
        # At one o'clock, whatever the real time is: daylight in the window.
        self.url = self.live_server_url + reverse("login") + "?tod=13:00"

    def _run(self, check, **context_options):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("Playwright is not installed") from None
        with sync_playwright() as pw:
            try:
                browser = _launch(pw)
            except Exception as exc:  # noqa: BLE001 - any launch failure
                raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
            try:
                context = browser.new_context(
                    viewport={"width": 1280, "height": 720}, **context_options
                )
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                # (Browsers ask for /favicon.ico on their own; the site has none there.)
                page.on(
                    "console",
                    lambda m: (
                        errors.append(m.text)
                        if m.type == "error"
                        and not m.location["url"].endswith("/favicon.ico")
                        else None
                    ),
                )
                page.goto(self.url)
                page.wait_for_load_state("load")
                # The room is built on DOMContentLoaded; give it a moment to draw.
                page.wait_for_selector("[data-pet][data-pet-on]", state="attached")
                page.wait_for_timeout(1500)
                # Skip only when the browser itself has no WebGL 2; a shader
                # that fails to build would also show .no-gl, and must fail.
                has_gl = page.evaluate(
                    "!!document.createElement('canvas').getContext('webgl2')"
                )
                if not has_gl:
                    raise unittest.SkipTest("this Chromium has no WebGL 2")
                self.assertEqual(page.locator(".pet.no-gl").count(), 0)
                check(page)
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_sign_in_room_draws_without_errors(self):
        def check(page):
            pet = page.locator(".pet")
            self.assertEqual(pet.get_attribute("data-room"), "login")
            self.assertEqual(pet.get_attribute("data-tod-phase"), "day")

        self._run(check)

    def test_sign_in_room_is_still_with_reduced_motion(self):
        def check(page):
            canvas = page.locator(".pet canvas")
            first = canvas.screenshot()
            page.wait_for_timeout(2000)
            self.assertEqual(canvas.screenshot(), first)

        self._run(check, reduced_motion="reduce")
