from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase

BASE_DIR = Path(__file__).resolve().parents[2]


class SecurityHeadersTests(TestCase):
    def test_csp_restricts_base_form_and_object(self):
        csp = self.client.get("/login/")["Content-Security-Policy"]
        self.assertIn("base-uri 'self'", csp)
        self.assertIn("form-action 'self'", csp)
        self.assertIn("object-src 'none'", csp)

    def assert_hardened(self, response):
        self.assertEqual(
            response["Permissions-Policy"],
            "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        )
        self.assertEqual(response["Cross-Origin-Resource-Policy"], "same-origin")

    def test_login_page_has_headers(self):
        self.assert_hardened(self.client.get("/login/"))

    def test_service_worker_and_manifest_have_headers(self):
        for path in ("/sw.js", "/manifest.json"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assert_hardened(response)

    def test_headers_middleware_is_outermost_so_static_files_get_them(self):
        # WhiteNoise answers /static/ requests itself, so the headers must be
        # added by a layer outside it.
        self.assertEqual(
            settings.MIDDLEWARE[0], "config.middleware.browser_feature_limits"
        )
        self.assert_hardened(self.client.get("/static/css/missing.css"))


class AsyncGuardTests(SimpleTestCase):
    def test_settings_do_not_disable_async_guard(self):
        source = (BASE_DIR / "config" / "settings.py").read_text(encoding="utf-8")
        self.assertNotIn("DJANGO_ALLOW_ASYNC_UNSAFE", source)
