import contextlib
import io
import json
import os
import stat
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from unittest import TestCase, mock

from laptop import helper, updater
from laptop.test_helper import CoreCase, FakeBot, good_headers

LAPTOP = Path(helper.__file__).resolve().parent
SELECTORS = LAPTOP.parent / "inbox" / "adapters" / "selectors.py"
HELPER_TEXT = (LAPTOP / "helper.py").read_text(encoding="utf-8")
PYPROJECT = '[project]\nname = "streak-saver-laptop"\nversion = "0.1.0"\n'


def real_files(version=None):
    """The files the site hands out, as the installer unpacks them."""
    files = {"pyproject.toml": PYPROJECT.encode(), "laptop/__init__.py": b""}
    for name in ("helper", "scan", "sender", "streak_bot", "updater", "warm"):
        files[f"laptop/{name}.py"] = (LAPTOP / f"{name}.py").read_bytes()
    files["laptop/tiktok_selectors.py"] = SELECTORS.read_bytes()
    if version is not None:
        text = HELPER_TEXT.replace(
            f"HELPER_VERSION = {helper.HELPER_VERSION}\n",
            f"HELPER_VERSION = {version}\n",
        )
        files["laptop/helper.py"] = text.encode()
    return files


def make_zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def installed_copy(version=None):
    """A folder like ~/StreakSaverLaptop, plus a picture that must survive."""
    root = Path(tempfile.mkdtemp())
    for name, data in real_files(version or 1).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (root / "laptop" / "images").mkdir()
    (root / "laptop" / "images" / "streak.png").write_bytes(b"picture")
    return root


class ReadBundleTests(TestCase):
    def refused(self, files):
        with self.assertRaises(updater.UpdateError):
            updater.read_bundle(make_zip(files))

    def test_a_good_bundle_is_read_and_has_a_version(self):
        files = updater.read_bundle(make_zip(real_files()))
        self.assertEqual(set(files), set(real_files()))
        self.assertEqual(updater.bundle_version(files), helper.HELPER_VERSION)

    def test_names_outside_the_allowed_shape_are_refused(self):
        base = real_files()
        for bad in (
            "../evil.py",
            "/etc/evil.py",
            "laptop/../evil.py",
            "laptop/images/streak.png",
            "laptop/Evil.py",
            "laptop/sub/evil.py",
            "evil.py",
            "laptop/run.sh",
            "pyproject.toml.bak",
        ):
            with self.subTest(bad):
                self.refused({**base, bad: b"x"})

    def test_a_missing_required_file_is_refused(self):
        for gone in updater.REQUIRED:
            files = real_files()
            del files[gone]
            with self.subTest(gone):
                self.refused(files)

    def test_not_a_zip_is_refused(self):
        with self.assertRaises(updater.UpdateError):
            updater.read_bundle(b"not a zip")

    def test_a_link_or_folder_entry_is_refused(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, data in real_files().items():
                archive.writestr(name, data)
            link = zipfile.ZipInfo("laptop/link.py")
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(link, "/etc/passwd")
        with self.assertRaises(updater.UpdateError):
            updater.read_bundle(buffer.getvalue())

    def test_too_many_or_too_large_is_refused(self):
        many = {f"laptop/m{chr(97 + i)}.py": b"" for i in range(26)}
        many.update({f"laptop/n{chr(97 + i)}.py": b"" for i in range(10)})
        self.refused({**real_files(), **many})
        with mock.patch.object(updater, "MAX_UNPACKED", 100):
            self.refused(real_files())

    def test_a_bundle_with_no_version_is_refused(self):
        files = real_files()
        files["laptop/helper.py"] = b"x = 1\n"
        with self.assertRaises(updater.UpdateError):
            updater.bundle_version(files)


class FakeResponse:
    def __init__(self, data, status=200):
        self.data, self.status = data, status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n=-1):
        return self.data if n < 0 else self.data[:n]


class FakeOpener:
    def __init__(self, result):
        self.result, self.urls = result, []

    def open(self, url, timeout=None):
        self.urls.append((url, timeout))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FetchTests(TestCase):
    def test_it_asks_only_the_site_for_the_bundle_with_a_timeout(self):
        opener = FakeOpener(FakeResponse(b"zip"))
        self.assertEqual(updater.fetch("https://s.example.com", opener), b"zip")
        self.assertEqual(
            opener.urls,
            [("https://s.example.com/inbox/laptop/bundle.zip", updater.FETCH_SECONDS)],
        )

    def test_network_errors_and_bad_answers_become_owner_text(self):
        for result in (
            OSError("boom"),
            FakeResponse(b"", status=500),
            FakeResponse(b"x" * (updater.MAX_ZIP + 1)),
        ):
            with self.subTest(result):
                with self.assertRaises(updater.UpdateError) as caught:
                    updater.fetch("https://s.example.com", FakeOpener(result))
                self.assertNotIn("boom", str(caught.exception))

    def test_a_redirect_to_another_origin_is_refused(self):
        handler = updater._SameOrigin("https://s.example.com")
        request = urllib.request.Request(
            "https://s.example.com/inbox/laptop/bundle.zip"
        )
        with self.assertRaises(updater.UpdateError):
            handler.redirect_request(
                request, None, 302, "Found", {}, "https://evil.example.net/x.zip"
            )
        same = handler.redirect_request(
            request, None, 302, "Found", {}, "https://s.example.com/other"
        )
        self.assertEqual(same.full_url, "https://s.example.com/other")


class InstalledCopyTests(TestCase):
    def test_only_the_installer_made_folder_counts(self):
        self.assertTrue(updater.is_installed_copy(installed_copy()))
        project = Path(tempfile.mkdtemp())
        (project / "pyproject.toml").write_text('[project]\nname = "streak-saver"\n')
        self.assertFalse(updater.is_installed_copy(project))
        self.assertFalse(updater.is_installed_copy(Path(tempfile.mkdtemp())))


class SelftestTests(TestCase):
    """These start the staged code in a real separate Python."""

    def test_the_real_new_code_passes_its_start_up_check(self):
        folder = updater.stage(installed_copy(), real_files(version=77))
        updater.selftest(folder, 77)

    def test_code_that_cannot_start_fails_and_says_nothing_of_its_error(self):
        files = real_files(version=77)
        files["laptop/scan.py"] = b"this is not python (\n"
        folder = updater.stage(installed_copy(), files)
        with self.assertRaises(updater.UpdateError) as caught:
            updater.selftest(folder, 77)
        self.assertNotIn("SyntaxError", str(caught.exception))

    def test_a_version_that_differs_from_the_bundle_fails(self):
        folder = updater.stage(installed_copy(), real_files(version=77))
        with self.assertRaises(updater.UpdateError):
            updater.selftest(folder, 78)


class ApplyTests(TestCase):
    def apply(self, root, files, current=1, **extra):
        return updater.apply(
            root,
            "https://s.example.com",
            current,
            fetch_fn=lambda site: make_zip(files),
            **extra,
        )

    def test_a_project_folder_is_never_touched(self):
        project = Path(tempfile.mkdtemp())
        (project / "pyproject.toml").write_text('[project]\nname = "streak-saver"\n')
        fetched = []
        with self.assertRaises(updater.UpdateError):
            updater.apply(project, "https://s", 1, fetch_fn=lambda s: fetched.append(s))
        self.assertEqual(fetched, [])
        self.assertEqual(
            (project / "pyproject.toml").read_text().count("streak-saver"), 1
        )

    def test_nothing_newer_changes_nothing(self):
        root = installed_copy(version=5)
        before = (root / "laptop/helper.py").read_bytes()
        out = self.apply(root, real_files(version=5), current=5)
        self.assertEqual(out, {"updated": False, "version": 5})
        self.assertEqual((root / "laptop/helper.py").read_bytes(), before)
        self.assertFalse((root / updater.STAGING).exists())

    def test_an_older_bundle_is_not_installed(self):
        root = installed_copy(version=5)
        out = self.apply(root, real_files(version=4), current=5)
        self.assertFalse(out["updated"])

    def test_a_newer_bundle_is_swapped_in_and_keeps_the_pictures(self):
        root = installed_copy(version=5)
        old = (root / "laptop/helper.py").read_bytes()
        out = self.apply(root, real_files(version=77), current=5)
        self.assertEqual(out, {"updated": True, "from": 5, "to": 77})
        self.assertIn(b"HELPER_VERSION = 77", (root / "laptop/helper.py").read_bytes())
        self.assertEqual((root / updater.BACKUP / "laptop/helper.py").read_bytes(), old)
        self.assertEqual((root / "laptop/images/streak.png").read_bytes(), b"picture")
        self.assertFalse((root / updater.STAGING).exists())
        self.assertEqual(list(root.rglob("*.new")), [])

    def test_a_bundle_that_fails_its_start_up_check_changes_nothing(self):
        root = installed_copy(version=5)
        before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        files = real_files(version=77)
        files["laptop/scan.py"] = b"this is not python (\n"
        with self.assertRaises(updater.UpdateError):
            self.apply(root, files, current=5)
        after = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        self.assertEqual(after, before)

    def test_a_failing_swap_puts_the_old_files_back(self):
        root = installed_copy(version=5)
        before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        real_replace = os.replace
        calls = []

        def flaky(src, dst):
            calls.append(dst)
            if len(calls) == 3:
                raise OSError("disk full")
            return real_replace(src, dst)

        with mock.patch.object(updater.os, "replace", flaky):
            with self.assertRaises(updater.UpdateError) as caught:
                self.apply(
                    root,
                    real_files(version=77),
                    current=5,
                    selftest_fn=lambda folder, version: None,
                )
        self.assertNotIn("disk full", str(caught.exception))
        files = {
            p: p.read_bytes()
            for p in root.rglob("*")
            if p.is_file() and updater.BACKUP not in p.parts
        }
        self.assertEqual(files, before)


class UpdateRouteTests(CoreCase):
    def setUp(self):
        self.restarts = []
        self.outcome = {"updated": True, "from": 10, "to": 11}

    def make_core(self, apply_update="default", **extra):
        core = self.make(**extra)
        if apply_update == "default":

            def apply_update(site, current):
                self.seen = (site, current)
                if isinstance(self.outcome, Exception):
                    raise self.outcome
                return self.outcome

        core.apply_update = apply_update
        core.on_restart = lambda: self.restarts.append(True)
        return core

    def update(self, **headers):
        return self.call("POST", "/update", good_headers(**headers))

    def test_it_needs_the_token_like_every_route(self):
        self.make_core()
        self.assertEqual(self.update(authorization=None).status, 403)
        self.assertEqual(self.update(origin="https://evil.example").status, 403)
        self.assertEqual(self.restarts, [])

    def test_not_an_installed_copy_means_no_update_route(self):
        core = self.make_core(apply_update=None)
        self.assertEqual(self.update().status, 404)
        self.assertFalse(self.call("GET", "/status").body["can_update"])
        self.assertTrue(core)

    def test_status_says_the_helper_can_update(self):
        self.make_core()
        self.assertTrue(self.call("GET", "/status").body["can_update"])

    def test_a_good_update_uses_the_saved_site_and_restarts_once(self):
        self.make_core()
        response = self.update()
        self.assertEqual(response.status, 200)
        self.assertEqual(response.body, self.outcome)
        self.assertEqual(
            self.seen,
            (self.core.site, helper.HELPER_VERSION),
        )
        self.assertEqual(self.restarts, [True])
        # while the restart is pending nothing else may start
        self.assertEqual(self.update().status, 409)
        body = json.dumps({"dry_run": True}).encode()
        run = self.call(
            "POST", "/run", {**good_headers(), "content-length": str(len(body))}, body
        )
        self.assertEqual(run.status, 409)

    def test_nothing_newer_does_not_restart_and_frees_the_helper(self):
        self.outcome = {"updated": False, "version": 10}
        self.make_core()
        self.assertEqual(self.update().body, self.outcome)
        self.assertEqual(self.restarts, [])
        self.assertEqual(self.run_it().status, 202)

    def test_a_refusal_shows_its_fixed_text_and_frees_the_helper(self):
        self.outcome = updater.UpdateError(
            "The Nyro bundle holds an unexpected file. Refused."
        )
        self.make_core()
        response = self.update()
        self.assertEqual(response.status, 502)
        self.assertIn("unexpected file", response.body["error"])
        self.assertEqual(self.restarts, [])
        self.assertEqual(self.run_it().status, 202)

    def test_an_unexpected_crash_is_a_plain_500_without_detail(self):
        self.outcome = RuntimeError("secret path /home/x")
        self.make_core()
        with mock.patch("laptop.helper.traceback.print_exc"):
            response = self.update()
        self.assertEqual(response.status, 500)
        self.assertNotIn("secret", json.dumps(response.body))
        self.assertEqual(self.restarts, [])

    def test_a_run_in_progress_blocks_the_update(self):
        bot = FakeBot(hold=True)
        self.make_core(bot=bot)
        self.assertEqual(self.run_it(dry_run=False).status, 202)
        bot.started.wait(5)
        self.assertEqual(self.update().status, 409)
        self.assertEqual(self.restarts, [])
        bot.release.set()
        self.core.wait(5)

    def test_get_is_not_allowed(self):
        self.make_core()
        self.assertEqual(self.call("GET", "/update").status, 405)


class RestartTests(TestCase):
    def test_the_restart_command_is_the_login_command(self):
        self.assertEqual(
            helper.restart_command("/u/uv", helper.DEFAULT_PORT),
            helper.service_args("/u/uv", helper.DEFAULT_PORT),
        )
        self.assertEqual(
            helper.restart_command(None, 9000, python="/p/python"),
            ["/p/python", "laptop/helper.py", "--port", "9000"],
        )

    def run_restart(self, platform, environ, execv=None, popen=None):
        """Call restart_helper in a scratch folder; return (code, root, calls)."""
        calls = {"execv": [], "popen": []}
        root = Path(tempfile.mkdtemp())
        cwd = os.getcwd()

        def fake_execv(path, args):
            calls["execv"].append((path, args, os.getcwd()))
            if execv:
                execv()

        def fake_popen(args, **kw):
            calls["popen"].append((args, kw))
            if popen:
                popen()

        try:
            code = helper.restart_helper(
                ["/u/uv", "run"],
                root,
                platform=platform,
                environ=environ,
                execv=fake_execv,
                popen=fake_popen,
            )
        finally:
            os.chdir(cwd)
        return code, root, calls

    def test_windows_starts_the_new_one_with_a_hidden_console(self):
        code, root, calls = self.run_restart("win32", {})
        self.assertEqual(code, 0)
        self.assertEqual(calls["execv"], [])
        args, kw = calls["popen"][0]
        self.assertEqual(args, ["/u/uv", "run"])
        self.assertEqual(kw["creationflags"], 0x08000000)
        self.assertEqual(kw["creationflags"] & 0x8, 0)
        for name in ("stdin", "stdout", "stderr"):
            self.assertIs(kw[name], subprocess.DEVNULL)
        self.assertEqual(kw["cwd"], str(root))

    def test_mac_under_launchd_replaces_the_process_in_place(self):
        code, root, calls = self.run_restart(
            "darwin", {"XPC_SERVICE_NAME": helper.LABEL}
        )
        self.assertEqual(code, 1)
        self.assertEqual(calls["popen"], [])
        self.assertEqual(len(calls["execv"]), 1)
        path, args, cwd = calls["execv"][0]
        self.assertEqual((path, args), ("/u/uv", ["/u/uv", "run"]))
        self.assertEqual(Path(cwd).resolve(), root.resolve())

    def test_terminal_start_detaches_the_new_helper(self):
        for platform in ("darwin", "linux"):
            for environ in ({}, {"XPC_SERVICE_NAME": "0"}):
                with self.subTest(platform=platform, environ=environ):
                    code, root, calls = self.run_restart(platform, environ)
                    self.assertEqual(code, 0)
                    self.assertEqual(calls["execv"], [])
                    args, kw = calls["popen"][0]
                    self.assertEqual(args, ["/u/uv", "run"])
                    self.assertIs(kw["start_new_session"], True)
                    for name in ("stdin", "stdout", "stderr"):
                        self.assertIs(kw[name], subprocess.DEVNULL)
                    self.assertEqual(kw["cwd"], str(root))

    def test_a_restart_that_cannot_start_returns_1(self):
        def fail():
            raise OSError("secret-token-123")

        cases = (
            ("win32", {}, {"popen": fail}),
            ("linux", {}, {"popen": fail}),
            ("darwin", {}, {"popen": fail}),
            ("darwin", {"XPC_SERVICE_NAME": helper.LABEL}, {"execv": fail}),
        )
        for platform, environ, hooks in cases:
            with self.subTest(platform=platform, environ=environ):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code, _, _ = self.run_restart(platform, environ, **hooks)
                self.assertEqual(code, 1)
                self.assertEqual(
                    out.getvalue(),
                    "Nyro could not restart itself. Run the setup again.\n",
                )
