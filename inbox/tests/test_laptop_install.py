import io
import stat
import zipfile

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from inbox import laptop_install
from inbox.tests.helpers import make_account

SITE = "https://streak-saver-xykh.onrender.com"


class ScriptTests(SimpleTestCase):
    def test_bundle_has_the_helper_and_only_the_laptop_packages(self):
        archive = zipfile.ZipFile(io.BytesIO(laptop_install.bundle_zip()))
        names = set(archive.namelist())
        self.assertEqual(
            names,
            {
                "pyproject.toml",
                "laptop/__init__.py",
                "laptop/helper.py",
                "laptop/scan.py",
                "laptop/sender.py",
                "laptop/streak_bot.py",
                "laptop/tiktok_selectors.py",
                "laptop/updater.py",
                "laptop/warm.py",
            },
        )
        project = archive.read("pyproject.toml").decode()
        for package in ("pyautogui", "opencv-python", "pillow", "playwright"):
            self.assertIn(package, project)
        for server_only in ("django", "psycopg"):
            self.assertNotIn(server_only, project)

    def test_bundle_carries_warm_py(self):
        archive = zipfile.ZipFile(io.BytesIO(laptop_install.bundle_zip()))
        self.assertIn("laptop/warm.py", archive.namelist())
        self.assertIn(b"class WarmPool", archive.read("laptop/warm.py"))

    def test_mac_zip_holds_an_executable_script_with_the_site(self):
        archive = zipfile.ZipFile(io.BytesIO(laptop_install.mac_zip(SITE)))
        (info,) = archive.infolist()
        self.assertEqual(info.filename, laptop_install.MAC_NAME)
        self.assertTrue(stat.S_IMODE(info.external_attr >> 16) & stat.S_IXUSR)
        text = archive.read(info).decode()
        self.assertTrue(text.startswith("#!/bin/bash"))
        self.assertIn(f'SITE="{SITE}"', text)
        self.assertIn("/inbox/laptop/bundle.zip", text)
        self.assertIn("helper.py install --site", text)
        self.assertNotIn("--port", text)

    def test_windows_script_downloads_unpacks_and_installs(self):
        text = laptop_install.windows_script(SITE)
        self.assertIn(f'set "SITE={SITE}"', text)
        self.assertIn("curl.exe", text)
        self.assertIn("tar -xf", text)
        self.assertIn("helper.py install --site", text)
        self.assertTrue(text.startswith("@echo off\r\n"))

    def test_a_non_default_port_is_passed_on(self):
        self.assertIn("--port 9000", laptop_install.mac_script(SITE, 9000))
        self.assertIn("--port 9000", laptop_install.windows_script(SITE, 9000))

    def test_an_address_that_is_not_a_plain_origin_is_refused(self):
        for bad in (
            'https://x.com"; rm -rf ~; "',
            "https://x.com/path",
            "https://x.com & calc",
            "ftp://x.com",
            "https://x.com\nboom",
            "",
        ):
            with self.assertRaises(ValueError, msg=bad):
                laptop_install.mac_script(bad)
            with self.assertRaises(ValueError, msg=bad):
                laptop_install.windows_script(bad)


class ViewTests(TestCase):
    def test_setup_downloads_need_a_login(self):
        for system in ("mac", "windows"):
            response = self.client.get(reverse("inbox:laptop_setup", args=[system]))
            self.assertEqual(response.status_code, 302)
            self.assertIn("/login/", response["Location"])

    def test_setup_downloads_when_signed_in(self):
        self.client.force_login(make_account("kim", connected=False).owner)
        mac = self.client.get(reverse("inbox:laptop_setup", args=["mac"]))
        self.assertEqual(mac.status_code, 200)
        self.assertIn("attachment", mac["Content-Disposition"])
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(mac.content)))
        windows = self.client.get(reverse("inbox:laptop_setup", args=["windows"]))
        self.assertIn(".bat", windows["Content-Disposition"])
        self.assertIn(b"http://testserver", windows.content)

    def test_an_unknown_system_is_404(self):
        self.client.force_login(make_account("kim", connected=False).owner)
        response = self.client.get(reverse("inbox:laptop_setup", args=["linux"]))
        self.assertEqual(response.status_code, 404)

    def test_the_bundle_and_shell_script_are_public(self):
        bundle = self.client.get(reverse("inbox:laptop_bundle"))
        self.assertEqual(bundle.status_code, 200)
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(bundle.content)))
        script = self.client.get(reverse("inbox:laptop_install_sh"))
        self.assertEqual(script.status_code, 200)
        self.assertIn(b"http://testserver", script.content)

    def test_downloads_that_embed_the_host_are_not_cached(self):
        public = (
            reverse("inbox:laptop_bundle"),
            reverse("inbox:laptop_install_sh"),
        )
        for url in public:  # signed out: no middleware default hides a gap
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("attachment", self.client.get(public[0])["Content-Disposition"])
        self.client.force_login(make_account("kim", connected=False).owner)
        for system in ("mac", "windows"):
            response = self.client.get(reverse("inbox:laptop_setup", args=[system]))
            self.assertIn("no-store", response["Cache-Control"])

    @override_settings(LAPTOP_HELPER_PORT=9000)
    def test_the_settings_port_reaches_the_installer(self):
        script = self.client.get(reverse("inbox:laptop_install_sh"))
        self.assertIn(b"--port 9000", script.content)

    def test_only_get_is_allowed(self):
        self.assertEqual(
            self.client.post(reverse("inbox:laptop_bundle")).status_code, 405
        )

    def test_the_site_knows_the_version_of_the_helper_it_hands_out(self):
        self.assertGreaterEqual(laptop_install.helper_version(), 3)
        self.client.force_login(make_account("kim", connected=False).owner)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn(f'data-version="{laptop_install.helper_version()}"', body)

    def test_the_settings_page_has_steps_help_and_advanced(self):
        self.client.force_login(make_account("kim", connected=False).owner)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        for section in ("start", "sending", "help", "advanced"):
            self.assertIn(f'data-set-section="{section}"', body)
            self.assertIn(f'id="set-{section}"', body)
        self.assertIn('id="helper-check"', body)
        self.assertIn("Pictures are missing", body)  # a Help answer

    def test_the_settings_page_links_the_downloads(self):
        self.client.force_login(make_account("kim", connected=False).owner)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn(reverse("inbox:laptop_setup", args=["mac"]), body)
        self.assertIn(reverse("inbox:laptop_setup", args=["windows"]), body)
        self.assertIn("laptop/install.sh | bash", body)

    def test_the_settings_page_guides_the_setup(self):
        self.client.force_login(make_account("kim", connected=False).owner)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        # the no-warning line comes first on a Mac, with a copy button
        self.assertLess(
            body.index('id="helper-curl"'), body.index('id="helper-setup-mac"')
        )
        self.assertIn('id="helper-curl-copy"', body)
        # what the OS warning looks like and how to get past it
        self.assertIn("right-click Streak Saver Setup and choose Open", body)
        self.assertIn("Windows protected your PC", body)
        self.assertIn("Run anyway", body)
        # the page watches for the helper after the setup is started
        self.assertIn('id="helper-setup-wait"', body)
        self.assertEqual(body.count("data-setup-link"), 2)

    def test_missing_uv_is_installed_only_after_the_owner_says_yes(self):
        mac = laptop_install.mac_script(SITE)
        windows = laptop_install.windows_script(SITE)
        for text, ask in (
            (mac, "Install uv now? [y/N]"),
            (windows, "Install uv now? [y/N]"),
        ):
            self.assertIn(ask, text)
        # the installer runs inside the yes branch, after the question
        self.assertLess(mac.index("Install uv now?"), mac.rindex(laptop_install.UV_SH))
        self.assertLess(
            windows.index("Install uv now?"), windows.rindex(laptop_install.UV_PS1)
        )
        self.assertIn("goto nouv", windows)  # anything but y stops
        self.assertTrue(laptop_install.UV_SH.startswith("https://astral.sh/"))
        self.assertTrue(laptop_install.UV_PS1.startswith("https://astral.sh/"))

    def test_the_settings_page_has_the_one_click_update(self):
        self.client.force_login(make_account("kim", connected=False).owner)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn('id="helper-update"', body)
        self.assertIn("Update Nyro now", body)
        # the manual setup is still on the page for helpers that cannot update
        self.assertIn('id="helper-curl"', body)
