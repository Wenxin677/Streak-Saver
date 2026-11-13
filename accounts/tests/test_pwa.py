"""Installable app: manifest, service worker, offline page, base.html links."""

import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from inbox.tests.helpers import PASSWORD, make_user


class ManifestTests(TestCase):
    def test_fields_and_icons(self):
        response = self.client.get("/manifest.json")
        self.assertEqual(response["Content-Type"], "application/manifest+json")
        data = response.json()
        self.assertEqual(data["name"], "Streak Saver")
        self.assertEqual(data["short_name"], "Streaks")
        self.assertEqual(data["start_url"], "/")
        self.assertEqual(data["display"], "standalone")
        css = (settings.BASE_DIR / "assets/css/app.css").read_text()
        self.assertIn(f"--bg: {data['background_color']};", css)
        self.assertIn(f"--ink: {data['theme_color']};", css)
        sizes = {icon["sizes"]: icon for icon in data["icons"]}
        self.assertEqual(set(sizes), {"192x192", "512x512"})
        self.assertEqual(sizes["512x512"]["purpose"], "any maskable")
        for icon in data["icons"]:
            name = icon["src"].removeprefix("/static/")
            self.assertTrue((Path(settings.BASE_DIR) / "assets" / name).is_file())


class ServiceWorkerTests(TestCase):
    def test_headers(self):
        response = self.client.get("/sw.js")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/javascript")
        self.assertEqual(response["Service-Worker-Allowed"], "/")
        self.assertEqual(response["Cache-Control"], "no-cache")

    def test_precache_holds_only_offline_and_static_urls(self):
        body = self.client.get("/sw.js").content.decode()
        self.assertIn('const CACHE_NAME = "streak-saver-v2";', body)
        block = re.search(r"const PRECACHE = \[(.*?)\];", body, re.S).group(1)
        urls = re.findall(r'"([^"]+)"', block)
        self.assertEqual(len(urls), 5)
        for url in urls:
            self.assertTrue(url == "/offline/" or url.startswith("/static/"), url)


class OfflinePageTests(TestCase):
    def test_same_for_everyone_and_no_username(self):
        anonymous = self.client.get(reverse("offline")).content
        make_user("ana-the-user")
        self.client.login(username="ana-the-user", password=PASSWORD)
        signed_in = self.client.get(reverse("offline")).content
        self.assertEqual(anonymous, signed_in)
        self.assertNotIn(b"ana-the-user", signed_in)


class BaseTemplateTests(TestCase):
    def test_head_links_manifest_and_script(self):
        body = self.client.get(reverse("login")).content.decode()
        self.assertIn('<link rel="manifest" href="/manifest.json">', body)
        self.assertIn('name="theme-color"', body)
        self.assertIn("js/pwa.js", body)


class ThemeToggleTests(TestCase):
    def test_script_loads_before_paint_and_signed_in_header_has_toggle(self):
        anonymous = self.client.get(reverse("login")).content.decode()
        self.assertRegex(anonymous, r'<script src="[^"]*js/theme\.js"></script>')
        make_user("ana-the-user")
        self.client.login(username="ana-the-user", password=PASSWORD)
        body = self.client.get(reverse("home"), follow=True).content.decode()
        self.assertIn("data-theme-toggle", body)
