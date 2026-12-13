import http.client
import json
import subprocess
import tempfile
import threading
from pathlib import Path
from unittest import TestCase

from laptop import helper, streak_bot

TOKEN = "t" * 43
SITE = "https://streaks.example.com"
PORT = 18765


class FakeBot:
    """Stands in for streak_bot: records calls, optionally waits to be released."""

    def __init__(self, result=None, error=None, hold=False):
        self.calls = []
        self.result = result or streak_bot.Result(sent=[1, 2], failed=[3])
        self.error = error
        self.started = threading.Event()
        self.release = threading.Event()
        if not hold:
            self.release.set()

    def __call__(self, dry_run, should_stop=None):
        self.calls.append(dry_run)
        self.should_stop = should_stop
        self.started.set()
        self.release.wait(5)
        if self.error:
            raise self.error
        return self.result


def make_images(names=streak_bot.NEEDED):
    folder = Path(tempfile.mkdtemp())
    for name in names:
        (folder / name).write_bytes(b"x")
    return folder


def good_headers(**extra):
    headers = {
        "host": f"127.0.0.1:{PORT}",
        "origin": SITE,
        "authorization": f"Bearer {TOKEN}",
    }
    headers.update(extra)
    return {k: v for k, v in headers.items() if v is not None}


def post_headers(body, **extra):
    return good_headers(**{"content-length": str(len(body)), **extra})


class CoreCase(TestCase):
    def make(self, *, bot=None, images=None, gui=True):
        self.bot = bot or FakeBot()
        self.core = helper.HelperCore(
            token=TOKEN,
            site=SITE,
            images=images or make_images(),
            run_bot=self.bot,
            port=PORT,
            gui_installed=lambda: gui,
        )
        return self.core

    def call(self, method, path, headers=None, body=b""):
        headers = good_headers() if headers is None else headers
        return self.core.handle(method, path, headers, lambda n: body[:n])

    def run_it(self, dry_run=True):
        body = json.dumps({"dry_run": dry_run}).encode()
        return self.call("POST", "/run", post_headers(body), body)


class StopAndQuitTests(CoreCase):
    def test_stop_while_running_sets_the_flag_the_bot_sees(self):
        self.make(bot=FakeBot(hold=True))
        self.run_it()
        self.assertTrue(self.bot.started.wait(5))
        self.assertFalse(self.bot.should_stop())
        response = self.call("POST", "/stop")
        self.assertEqual((response.status, response.body), (202, {"stopping": True}))
        self.assertTrue(self.bot.should_stop())
        self.bot.release.set()
        self.core.wait(5)

    def test_stop_with_nothing_running_is_harmless(self):
        self.make()
        response = self.call("POST", "/stop")
        self.assertEqual((response.status, response.body), (200, {"stopping": False}))

    def test_a_new_run_starts_with_the_flag_cleared(self):
        self.make(bot=FakeBot(hold=True))
        self.run_it()
        self.bot.started.wait(5)
        self.call("POST", "/stop")
        self.bot.release.set()
        self.core.wait(5)
        self.bot.started.clear()
        self.run_it()
        self.bot.started.wait(5)
        self.assertFalse(self.bot.should_stop())
        self.core.wait(5)

    def test_quit_stops_a_run_and_calls_the_shutdown_hook(self):
        self.make(bot=FakeBot(hold=True))
        quits = []
        self.core.on_quit = lambda: quits.append(1)
        self.run_it()
        self.bot.started.wait(5)
        response = self.call("POST", "/quit")
        self.assertEqual((response.status, response.body), (202, {"quitting": True}))
        self.assertEqual(quits, [1])
        self.assertTrue(self.bot.should_stop())
        self.bot.release.set()
        self.core.wait(5)

    def test_quit_without_a_hook_is_not_available(self):
        self.make()
        self.assertEqual(self.call("POST", "/quit").status, 404)

    def test_stop_and_quit_need_token_origin_and_host(self):
        self.make()
        self.core.on_quit = lambda: self.fail("must not quit")
        for path in ("/stop", "/quit"):
            for headers in (
                good_headers(authorization="Bearer nope"),
                good_headers(origin="https://evil.example"),
                good_headers(host="evil.example"),
            ):
                self.assertEqual(self.call("POST", path, headers).status, 403, path)

    def test_get_on_stop_or_quit_is_405(self):
        self.make()
        for path in ("/stop", "/quit"):
            self.assertEqual(self.call("GET", path).status, 405)


class SiteMemoryTests(TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "streak-saver" / "helper-site"

    def test_a_given_site_is_saved_and_reused(self):
        self.assertEqual(helper.resolve_site("https://A.example/", self.path), SITE_A)
        self.assertEqual(helper.resolve_site(None, self.path), SITE_A)

    def test_it_asks_when_nothing_is_saved_and_a_terminal_is_there(self):
        site = helper.resolve_site(None, self.path, lambda prompt: "https://b.example")
        self.assertEqual(site, "https://b.example")
        self.assertEqual(helper.resolve_site(None, self.path), site)

    def test_nothing_saved_and_no_way_to_ask_is_an_error(self):
        with self.assertRaises(ValueError):
            helper.resolve_site(None, self.path)

    def test_a_bad_site_is_refused_and_not_saved(self):
        with self.assertRaises(ValueError):
            helper.resolve_site("http://evil.example", self.path)
        self.assertFalse(self.path.exists())


SITE_A = "https://a.example"


class AuthTests(CoreCase):
    def setUp(self):
        self.make()

    def test_a_request_with_token_origin_and_host_is_answered(self):
        self.assertEqual(self.call("GET", "/status").status, 200)

    def test_missing_or_wrong_token_is_refused_with_no_detail(self):
        for value in (None, "", "Bearer", "Bearer nope", "Basic " + TOKEN, TOKEN):
            headers = good_headers(authorization=value)
            response = self.call("GET", "/status", headers)
            self.assertEqual(response.status, 403, value)
            self.assertIsNone(response.body)

    def test_a_token_with_odd_characters_is_refused_not_a_crash(self):
        headers = good_headers(authorization="Bearer éé")
        self.assertEqual(self.call("GET", "/status", headers).status, 403)

    def test_a_wrong_token_still_lets_the_page_read_the_refusal(self):
        response = self.call("GET", "/status", good_headers(authorization="Bearer x"))
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], SITE)

    def test_wrong_or_missing_origin_is_refused_everywhere(self):
        for origin in (None, "", "null", "https://evil.example", SITE + ".evil.io"):
            for method, path in (
                ("GET", "/status"),
                ("GET", "/result"),
                ("POST", "/run"),
            ):
                headers = good_headers(origin=origin)
                response = self.call(method, path, headers)
                self.assertEqual(response.status, 403, (origin, method))
                self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_a_different_host_header_is_refused_dns_rebinding(self):
        for host in (
            None,
            "evil.example",
            "evil.example:18765",
            "127.0.0.1",
            "127.0.0.1:1",
        ):
            response = self.call("GET", "/status", good_headers(host=host))
            self.assertEqual(response.status, 403, host)

    def test_localhost_is_an_allowed_host(self):
        headers = good_headers(host=f"localhost:{PORT}")
        self.assertEqual(self.call("GET", "/status", headers).status, 200)

    def test_nothing_runs_without_auth(self):
        body = b'{"dry_run": true}'
        headers = post_headers(body, authorization=None)
        self.assertEqual(self.call("POST", "/run", headers, body).status, 403)
        self.assertEqual(self.bot.calls, [])

    def test_the_body_of_an_unauthenticated_request_is_not_read(self):
        def read(n):
            raise AssertionError("body read")

        headers = good_headers(authorization=None, **{"content-length": "5"})
        self.assertEqual(self.core.handle("POST", "/run", headers, read).status, 403)

    def test_unknown_paths_and_wrong_methods(self):
        self.assertEqual(self.call("GET", "/nope").status, 404)
        self.assertEqual(self.call("GET", "/run").status, 405)
        self.assertEqual(self.call("DELETE", "/status").status, 405)


class PreflightTests(CoreCase):
    def setUp(self):
        self.make()

    def test_preflight_for_the_site_allows_what_the_browser_needs(self):
        headers = good_headers(authorization=None)
        response = self.call("OPTIONS", "/run", headers)
        self.assertEqual(response.status, 204)
        sent = response.headers
        self.assertEqual(sent["Access-Control-Allow-Origin"], SITE)
        self.assertEqual(sent["Access-Control-Allow-Private-Network"], "true")
        self.assertIn("POST", sent["Access-Control-Allow-Methods"])
        self.assertIn("Authorization", sent["Access-Control-Allow-Headers"])
        self.assertIn("Content-Type", sent["Access-Control-Allow-Headers"])
        self.assertEqual(sent["Vary"], "Origin")

    def test_preflight_from_another_origin_gets_nothing(self):
        for origin in ("https://evil.example", None):
            response = self.call("OPTIONS", "/run", good_headers(origin=origin))
            self.assertEqual(response.status, 403)
            self.assertEqual(response.headers, {})

    def test_preflight_with_a_rebinding_host_is_refused(self):
        response = self.call("OPTIONS", "/run", good_headers(host="evil.example"))
        self.assertEqual(response.status, 403)

    def test_answers_carry_the_cors_headers_for_the_site_only(self):
        response = self.call("GET", "/status")
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], SITE)


class RunTests(CoreCase):
    def test_a_run_starts_in_the_background_and_reports_counts(self):
        self.make()
        response = self.run_it(dry_run=False)
        self.assertEqual((response.status, response.body["dry_run"]), (202, False))
        self.core.wait(5)
        self.assertEqual(self.bot.calls, [False])
        last = self.call("GET", "/result")
        self.assertEqual(last.status, 200)
        self.assertEqual(
            last.body,
            {
                "dry_run": False,
                "ok": False,
                "sent": 2,
                "skipped": 1,
                "problem": "",
                "problem_kind": "",
            },
        )

    def test_a_dry_run_is_passed_on(self):
        self.make()
        self.run_it(dry_run=True)
        self.core.wait(5)
        self.assertEqual(self.bot.calls, [True])

    def test_a_second_run_while_busy_is_409_and_does_not_start(self):
        self.make(bot=FakeBot(hold=True))
        self.assertEqual(self.run_it().status, 202)
        self.bot.started.wait(5)
        self.assertEqual(self.run_it().status, 409)
        self.assertEqual(self.call("GET", "/result").status, 409)
        self.assertTrue(self.call("GET", "/status").body["running"])
        self.bot.release.set()
        self.core.wait(5)
        self.assertEqual(self.bot.calls, [True])
        self.assertFalse(self.call("GET", "/status").body["running"])
        self.assertEqual(self.run_it().status, 202)
        self.core.wait(5)

    def test_result_before_any_run_is_404(self):
        self.make()
        self.assertEqual(self.call("GET", "/result").status, 404)

    def test_missing_pictures_stop_the_run_and_are_listed(self):
        self.make(images=make_images(["streak.png"]))
        response = self.run_it()
        self.assertEqual(response.status, 422)
        self.assertEqual(
            response.body["missing"], ["sticker_button.png", "sticker.png"]
        )
        self.assertEqual(self.bot.calls, [])

    def test_missing_gui_packages_stop_the_run(self):
        self.make(gui=False)
        self.assertEqual(self.run_it().status, 422)
        self.assertEqual(self.bot.calls, [])

    def test_the_run_needs_an_explicit_true_or_false(self):
        self.make()
        for body in (
            b"",
            b"{}",
            b"[]",
            b"nope",
            b'{"dry_run": "yes"}',
            b'{"dry_run": 1}',
        ):
            response = self.call("POST", "/run", post_headers(body), body)
            self.assertEqual(response.status, 400, body)
        self.assertEqual(self.bot.calls, [])

    def test_a_missing_or_bad_content_length_is_400(self):
        self.make()
        for value in (None, "", "abc", "-1", "1.5"):
            headers = good_headers(**{"content-length": value})
            self.assertEqual(self.call("POST", "/run", headers).status, 400, value)

    def test_a_body_over_the_cap_is_413_and_not_read(self):
        self.make()

        def read(n):
            raise AssertionError("body read")

        headers = good_headers(**{"content-length": str(helper.MAX_BODY + 1)})
        self.assertEqual(self.core.handle("POST", "/run", headers, read).status, 413)
        self.assertEqual(self.bot.calls, [])

    def test_a_crash_in_the_bot_shows_safe_words_only(self):
        self.make(bot=FakeBot(error=RuntimeError("secret path /home/me/x")))
        self.run_it()
        self.core.wait(5)
        last = self.call("GET", "/result").body
        self.assertFalse(last["ok"])
        self.assertNotIn("secret", json.dumps(last))
        self.assertIn("terminal", last["problem"])
        self.assertEqual(self.run_it().status, 202)  # not stuck busy
        self.core.wait(5)

    def test_the_corner_stop_and_missing_packages_have_their_own_words(self):
        class FailSafeException(Exception):
            pass

        self.assertIn("corner", helper.safe_problem(FailSafeException("x")))
        self.assertIn("uv sync", helper.safe_problem(ImportError("x")))

    def test_the_bots_own_problem_text_is_passed_on(self):
        self.make(
            bot=FakeBot(result=streak_bot.Result(problem="No streak flame found"))
        )
        self.run_it()
        self.core.wait(5)
        self.assertEqual(
            self.call("GET", "/result").body["problem"], "No streak flame found"
        )


class StatusTests(CoreCase):
    def test_status_says_which_pictures_exist(self):
        self.make(images=make_images(["streak.png", "sticker.png"]))
        body = self.call("GET", "/status").body
        self.assertFalse(body["ready"])
        self.assertEqual(
            body["images"],
            {"streak.png": True, "sticker_button.png": False, "sticker.png": True},
        )
        self.assertIsNone(body["last"])

    def test_status_reports_the_helper_version(self):
        self.make()
        self.assertEqual(
            self.call("GET", "/status").body["version"], helper.HELPER_VERSION
        )

    def test_ready_when_everything_is_there(self):
        self.make()
        self.assertTrue(self.call("GET", "/status").body["ready"])

    def test_not_ready_without_the_gui_packages(self):
        self.make(gui=False)
        body = self.call("GET", "/status").body
        self.assertFalse(body["ready"])
        self.assertFalse(body["gui_installed"])


class SetupTests(TestCase):
    def test_a_short_token_is_refused(self):
        with self.assertRaises(ValueError):
            helper.HelperCore(token="x" * 5, site=SITE, images=".", run_bot=None)

    def test_site_origins_are_normalised_like_a_browser_sends_them(self):
        n = helper.normalise_origin
        self.assertEqual(n("https://Streaks.Example.com/"), SITE)
        self.assertEqual(n("https://streaks.example.com:443"), SITE)
        self.assertEqual(n("http://localhost:8000"), "http://localhost:8000")
        self.assertEqual(n("http://127.0.0.1:80"), "http://127.0.0.1")

    def test_bad_site_values_are_refused(self):
        for value in (
            "",
            "*",
            "streaks.example.com",
            "http://streaks.example.com",
            "https://streaks.example.com/settings",
            "https://user:pw@streaks.example.com",
            "ftp://streaks.example.com",
        ):
            with self.assertRaises(ValueError, msg=value):
                helper.normalise_origin(value)

    def test_the_token_is_created_once_with_mode_600(self):
        path = Path(tempfile.mkdtemp()) / "cfg" / "helper-token"
        token, created = helper.load_or_create_token(path)
        self.assertTrue(created)
        self.assertGreaterEqual(len(token), helper.TOKEN_MIN_LENGTH)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        again, created = helper.load_or_create_token(path)
        self.assertEqual((again, created), (token, False))

    def test_a_blank_token_file_is_replaced(self):
        path = Path(tempfile.mkdtemp()) / "helper-token"
        path.write_text("\n")
        token, created = helper.load_or_create_token(path)
        self.assertTrue(created)
        self.assertEqual(path.read_text().strip(), token)

    def test_config_dir_follows_the_platform(self):
        d = helper.config_dir
        self.assertEqual(d({"XDG_CONFIG_HOME": "/x"}, "linux"), Path("/x/streak-saver"))
        self.assertEqual(d({"APPDATA": "/a"}, "win32"), Path("/a/streak-saver"))
        self.assertEqual(d({}, "linux").name, "streak-saver")


class SocketTests(TestCase):
    """The real handler on a loopback port: headers, body cap, methods."""

    def setUp(self):
        self.bot = FakeBot()
        self.core = helper.HelperCore(
            token=TOKEN,
            site=SITE,
            images=make_images(),
            run_bot=self.bot,
            gui_installed=lambda: True,
        )
        self.server = helper.make_server(self.core, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, headers=None, body=None):
        headers = {
            "Origin": SITE,
            "Authorization": f"Bearer {TOKEN}",
            **(headers or {}),
        }
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response, data

    def test_it_listens_on_loopback_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_status_over_a_real_socket(self):
        response, data = self.request("GET", "/status")
        self.assertEqual(response.status, 200)
        self.assertTrue(json.loads(data)["ready"])
        self.assertEqual(response.getheader("Access-Control-Allow-Origin"), SITE)
        self.assertEqual(response.getheader("Cache-Control"), "no-store")

    def test_preflight_over_a_real_socket(self):
        response, data = self.request(
            "OPTIONS",
            "/run",
            {"Access-Control-Request-Method": "POST", "Authorization": ""},
        )
        self.assertEqual(response.status, 204)
        self.assertEqual(data, b"")
        self.assertEqual(
            response.getheader("Access-Control-Allow-Private-Network"), "true"
        )

    def test_a_forged_host_header_is_refused(self):
        response, data = self.request("GET", "/status", {"Host": "evil.example"})
        self.assertEqual((response.status, data), (403, b""))

    def test_a_missing_origin_is_refused(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(
            "GET", "/status", headers={"Authorization": f"Bearer {TOKEN}"}
        )
        response = connection.getresponse()
        self.assertEqual((response.status, response.read()), (403, b""))
        connection.close()

    def test_a_run_over_a_real_socket(self):
        body = json.dumps({"dry_run": True})
        response, _ = self.request("POST", "/run", body=body)
        self.assertEqual(response.status, 202)
        self.core.wait(5)
        self.assertEqual(self.bot.calls, [True])
        response, data = self.request("GET", "/result")
        self.assertEqual(json.loads(data)["sent"], 2)

    def test_an_oversized_body_is_refused(self):
        response, _ = self.request("POST", "/run", body="x" * (helper.MAX_BODY + 1))
        self.assertEqual(response.status, 413)
        self.assertEqual(self.bot.calls, [])


class CornerTests(TestCase):
    def test_corners_are_put_in_order_whichever_way_they_were_picked(self):
        self.assertEqual(helper.order_corners((50, 60), (10, 20)), (10, 20, 50, 60))
        self.assertEqual(helper.order_corners((10, 60), (50, 20)), (10, 20, 50, 60))

    def test_the_box_is_scaled_to_screenshot_pixels(self):
        self.assertEqual(
            helper.screenshot_box((10, 20, 50, 60), 2.0), (20, 40, 100, 120)
        )
        self.assertEqual(helper.screenshot_box((10, 20, 50, 60), 1.5), (15, 30, 75, 90))
        self.assertEqual(helper.screenshot_box((10, 20, 50, 60), 1), (10, 20, 50, 60))

    def test_size_checks(self):
        self.assertIsNone(helper.check_size((0, 0, 20, 20)))
        self.assertIn("same spot", helper.check_size((5, 5, 5, 5)))
        self.assertIn("same spot", helper.check_size((9, 9, 5, 5)))
        self.assertIn("too small", helper.check_size((0, 0, 7, 40)))
        self.assertIn("too big", helper.check_size((0, 0, 40, helper.MAX_SIDE + 1)))
        self.assertIsNone(helper.check_size((0, 0, helper.MIN_SIDE, helper.MAX_SIDE)))


class FakeImage:
    def __init__(self, size):
        self.size = size
        self.saved = []

    def crop(self, box):
        return FakeImage((box[2] - box[0], box[3] - box[1]))

    def save(self, path):
        Path(path).write_bytes(b"png")


class FakeGui:
    def __init__(self, positions):
        self.positions = list(positions)

    def position(self):
        return self.positions.pop(0)

    def screenshot(self):
        return FakeImage((4000, 3000))


class FakeScreenFor:
    def __init__(self, positions, scale=2.0):
        self.gui = FakeGui(positions)
        self.scale = scale


class WizardTests(TestCase):
    def run_wizard(self, positions, answers, folder=None):
        folder = folder or Path(tempfile.mkdtemp())
        answers = iter(answers)
        said = []
        code = helper.capture(
            folder,
            FakeScreenFor(positions),
            ask=lambda prompt: next(answers),
            say=said.append,
            sleep=lambda s: None,
        )
        return code, folder, said

    def test_it_cuts_and_saves_all_three_pictures(self):
        box = [(10, 10), (30, 30)]
        code, folder, _ = self.run_wizard(box * 3, [""] * 9)
        self.assertEqual(code, 0)
        self.assertEqual(streak_bot.missing_images(folder), [])
        self.assertFalse(list(folder.glob("*.part.png")))

    def test_redo_takes_the_corners_again(self):
        first = [(10, 10), (30, 30)]
        second = [(50, 50), (20, 20)]  # picked in the other order
        # picture 1: corners, redo, corners, keep; pictures 2 and 3: skipped
        answers = ["", "", "r", "", "", "", "", "", "s", "", "", "s"]
        positions = first + second + first + first
        code, folder, said = self.run_wizard(positions, answers)
        self.assertEqual(code, 1)
        self.assertTrue((folder / "streak.png").is_file())
        self.assertEqual(
            streak_bot.missing_images(folder), ["sticker_button.png", "sticker.png"]
        )
        self.assertTrue(any("40x40" in line for line in said))  # scaled by 2

    def test_a_bad_size_asks_again_without_saving(self):
        bad = [(10, 10), (10, 10)]
        good = [(10, 10), (30, 30)]
        code, folder, said = self.run_wizard(bad + good * 3, [""] * 11)
        self.assertEqual(code, 0)
        self.assertTrue(any("same spot" in line for line in said))

    def test_a_skipped_picture_leaves_an_existing_one_alone(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "streak.png").write_bytes(b"old")
        box = [(10, 10), (30, 30)]
        answers = ["", "", "s"] + [""] * 6
        code, folder, _ = self.run_wizard(box * 3, answers, folder)
        self.assertEqual((folder / "streak.png").read_bytes(), b"old")
        self.assertEqual(code, 1)


class PairingTests(CoreCase):
    def test_pair_gives_the_token_once_when_the_window_is_open(self):
        self.make()
        opened = [True]
        self.core.pair_claim = lambda: opened.pop() if opened else False
        headers = good_headers(authorization=None)
        first = self.call("GET", "/pair", headers)
        self.assertEqual((first.status, first.body), (200, {"token": TOKEN}))
        self.assertEqual(first.headers["Access-Control-Allow-Origin"], SITE)
        self.assertEqual(self.call("GET", "/pair", headers).status, 403)

    def test_pair_is_refused_when_no_window_was_opened(self):
        self.make()
        for claim in (None, lambda: False):
            self.core.pair_claim = claim
            response = self.call("GET", "/pair", good_headers(authorization=None))
            self.assertEqual((response.status, response.body), (403, None))

    def test_the_owner_can_allow_pairing_on_the_laptop(self):
        self.make()
        asked = []
        self.core.pair_approve = lambda: asked.append(1) or True
        headers = good_headers(authorization=None)
        first = self.call("GET", "/pair", headers)
        self.assertEqual((first.status, first.body), (200, {"token": TOKEN}))
        self.assertEqual(asked, [1])

    def test_a_refusal_gives_nothing_and_blocks_the_next_prompt_for_a_while(self):
        self.make()
        asked = []
        self.core.pair_approve = lambda: asked.append(1) or False
        headers = good_headers(authorization=None)
        self.assertEqual(self.call("GET", "/pair", headers).status, 403)
        self.assertEqual(self.call("GET", "/pair", headers).status, 403)
        self.assertEqual(asked, [1])  # the second try did not ask again
        self.core._approve_blocked_until = 0
        self.core.pair_approve = lambda: True
        self.assertEqual(self.call("GET", "/pair", headers).status, 200)

    def test_only_one_prompt_is_on_screen_at_a_time(self):
        self.make()
        inner = []

        def approve():
            inner.append(self.call("GET", "/pair", good_headers(authorization=None)))
            return True

        self.core.pair_approve = approve
        outer = self.call("GET", "/pair", good_headers(authorization=None))
        self.assertEqual(outer.status, 200)
        self.assertEqual(inner[0].status, 403)

    def test_an_open_window_needs_no_prompt(self):
        self.make()
        self.core.pair_claim = lambda: True
        self.core.pair_approve = lambda: self.fail("must not ask")
        self.assertEqual(
            self.call("GET", "/pair", good_headers(authorization=None)).status, 200
        )

    def test_a_forged_request_never_reaches_the_prompt(self):
        self.make()
        self.core.pair_approve = lambda: self.fail("must not ask")
        for headers in (
            good_headers(authorization=None, origin="https://evil.example"),
            good_headers(authorization=None, origin=None),
            good_headers(authorization=None, host="evil.example"),
        ):
            self.assertEqual(self.call("GET", "/pair", headers).status, 403)
        self.assertEqual(self.call("POST", "/pair", good_headers()).status, 405)

    def test_pair_still_needs_the_site_origin_and_a_loopback_host(self):
        self.make()
        self.core.pair_claim = lambda: self.fail("must not claim")
        for headers in (
            good_headers(authorization=None, origin="https://evil.example"),
            good_headers(authorization=None, origin=None),
            good_headers(authorization=None, host="evil.example"),
        ):
            self.assertEqual(self.call("GET", "/pair", headers).status, 403)

    def test_other_methods_on_pair_are_not_a_way_to_the_token(self):
        self.make()
        self.core.pair_claim = lambda: self.fail("must not claim")
        response = self.call("POST", "/pair", good_headers())
        self.assertEqual(response.status, 405)

    def test_the_window_opens_once_and_expires(self):
        path = Path(tempfile.mkdtemp()) / "cfg" / "helper-pair"
        self.assertFalse(helper.claim_pairing(path))
        helper.arm_pairing(path, now=1000)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertTrue(helper.claim_pairing(path, now=1000 + helper.PAIR_WINDOW))
        self.assertFalse(helper.claim_pairing(path, now=1001))  # used up
        helper.arm_pairing(path, now=1000)
        self.assertFalse(helper.claim_pairing(path, now=1000 + helper.PAIR_WINDOW + 1))
        self.assertFalse(path.exists())  # an expired window is cleared too

    def test_a_garbage_pair_file_is_not_a_window(self):
        path = Path(tempfile.mkdtemp()) / "helper-pair"
        path.write_text("not a number")
        self.assertFalse(helper.claim_pairing(path))


class FakeRun:
    def __init__(self):
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append(args)


class AutostartTests(TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.config = self.home / "cfg"
        self.run = FakeRun()
        self.root = Path("/projects/Streak Saver")

    def install(self, platform, environ=None, port=helper.DEFAULT_PORT):
        return helper.install_autostart(
            platform=platform,
            uv="/usr/local/bin/uv",
            root=self.root,
            port=port,
            config=self.config,
            environ=environ or {"PATH": "/usr/bin"},
            home=self.home,
            run=self.run,
        )

    def test_mac_gets_a_launch_agent_that_restarts_only_after_a_crash(self):
        import plistlib

        path = self.install("darwin")
        self.assertEqual(
            path, self.home / "Library/LaunchAgents/com.streaksaver.helper.plist"
        )
        data = plistlib.loads(path.read_bytes())
        self.assertEqual(
            data["ProgramArguments"],
            [
                "/usr/local/bin/uv",
                "run",
                "--group",
                "laptop",
                "python",
                "laptop/helper.py",
            ],
        )
        self.assertEqual(data["WorkingDirectory"], str(self.root))
        self.assertTrue(data["RunAtLoad"])
        self.assertEqual(data["KeepAlive"], {"SuccessfulExit": False})
        self.assertNotIn("token", path.read_text(errors="ignore").lower())
        verbs = [call[1] for call in self.run.calls]
        self.assertEqual(verbs, ["bootout", "bootstrap"])

    def test_a_custom_port_is_passed_to_the_service(self):
        import plistlib

        path = self.install("darwin", port=9000)
        args = plistlib.loads(path.read_bytes())["ProgramArguments"]
        self.assertEqual(args[-2:], ["--port", "9000"])

    def test_windows_gets_a_hidden_startup_script_and_starts_it_now(self):
        path = self.install("win32", {"APPDATA": str(self.home / "AppData")})
        self.assertEqual(path.name, "StreakSaverHelper.vbs")
        self.assertEqual(path.parent.name, "Startup")
        text = path.read_text()
        self.assertIn(", 0, False", text)
        self.assertIn('cd /d ""/projects/Streak Saver""', text)
        self.assertIn(
            '""/usr/local/bin/uv"" run --group laptop python laptop/helper.py', text
        )
        self.assertEqual(self.run.calls, [["wscript", str(path)]])

    def test_a_path_with_a_quote_is_refused_on_windows(self):
        self.root = Path('/projects/a"b')
        with self.assertRaises(ValueError):
            self.install("win32", {"APPDATA": str(self.home)})

    def test_other_systems_get_a_clear_refusal(self):
        with self.assertRaises(ValueError) as caught:
            self.install("linux")
        self.assertIn("Mac and Windows", str(caught.exception))
        self.assertEqual(self.run.calls, [])

    def test_uninstall_removes_the_file_and_stops_the_agent(self):
        path = self.install("darwin")
        self.run.calls.clear()
        removed = helper.remove_autostart(
            platform="darwin", environ={}, home=self.home, run=self.run
        )
        self.assertTrue(removed)
        self.assertFalse(path.exists())
        self.assertEqual(self.run.calls[0][1], "bootout")
        again = helper.remove_autostart(
            platform="darwin", environ={}, home=self.home, run=self.run
        )
        self.assertFalse(again)


class ReinstallTests(TestCase):
    def test_a_running_helper_is_asked_to_quit_with_the_token(self):
        core = helper.HelperCore(
            token=TOKEN, site=SITE, images=make_images(), run_bot=FakeBot()
        )
        quits = []
        core.on_quit = lambda: quits.append(1)
        server = helper.make_server(core, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with unittest_mock_sleep():
            self.assertTrue(helper.stop_running_helper(core.port, TOKEN, SITE))
        self.assertEqual(quits, [1])

    def test_nothing_listening_is_fine(self):
        with unittest_mock_sleep():
            self.assertFalse(helper.stop_running_helper(1, TOKEN, SITE))


class AskOwnerTests(TestCase):
    class Done:
        def __init__(self, code=0, out=""):
            self.returncode, self.stdout = code, out

    def ask(self, platform, result=None, site=SITE):
        calls = []

        def run(args, **kwargs):
            calls.append(args)
            if isinstance(result, Exception):
                raise result
            return result

        return helper.ask_owner(site, platform=platform, run=run), calls

    def test_mac_allow_is_yes_and_anything_else_is_no(self):
        yes, calls = self.ask(
            "darwin", self.Done(0, "button returned:Allow, gave up:false")
        )
        self.assertTrue(yes)
        script = calls[0][2]
        self.assertIn('default button "Don\'t allow"', script)
        self.assertIn(SITE, script)
        for result in (
            self.Done(0, "button returned:Don't allow"),
            self.Done(0, "button returned:, gave up:true"),
            self.Done(1, ""),
            OSError("no osascript"),
            subprocess.TimeoutExpired("osascript", 1),
        ):
            self.assertFalse(self.ask("darwin", result)[0])

    def test_the_prompt_text_cannot_be_broken_out_of(self):
        _, calls = self.ask("darwin", self.Done(), site='https://x.com" & quit "')
        self.assertNotIn('" & quit', calls[0][2])

    def test_other_systems_and_a_missing_windows_api_mean_no(self):
        self.assertEqual(
            self.ask("linux", self.Done(0, "button returned:Allow")), (False, [])
        )
        self.assertFalse(
            helper.ask_owner(SITE, platform="win32")
        )  # no ctypes.windll here


class ForeignProgram:
    """Something else on the port: answers every connection with non-HTTP text."""

    def __init__(self):
        import socket

        self.received = b""
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(2)
                try:
                    self.received += conn.recv(4096)
                    conn.sendall(b'{"ok": false, "error": "JSONDecodeError"}')
                except OSError:
                    pass

    def close(self):
        self.sock.close()


class ForeignPortTests(TestCase):
    def setUp(self):
        self.other = ForeignProgram()
        self.addCleanup(self.other.close)

    def test_another_program_is_not_mistaken_for_the_helper(self):
        self.assertTrue(helper.port_in_use(self.other.port))
        self.assertFalse(helper.helper_is_ours(self.other.port, SITE))

    def test_the_token_is_never_sent_to_another_program(self):
        with unittest_mock_sleep():
            self.assertFalse(helper.stop_running_helper(self.other.port, TOKEN, SITE))
        self.assertNotIn(b"Bearer", self.other.received)
        self.assertNotIn(TOKEN.encode(), self.other.received)

    def test_the_real_helper_is_recognised_and_a_closed_port_is_not(self):
        core = helper.HelperCore(
            token=TOKEN, site=SITE, images=make_images(), run_bot=FakeBot()
        )
        server = helper.make_server(core, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.assertTrue(helper.helper_is_ours(core.port, SITE))
        self.assertFalse(helper.helper_is_ours(core.port, "https://other.example"))
        self.assertFalse(helper.helper_is_ours(1, SITE))
        self.assertFalse(helper.port_in_use(1))

    def test_the_message_names_the_port_and_how_to_find_it(self):
        text = helper.port_message(18765)
        self.assertIn("18765", text)
        self.assertIn("netstat", text)


def unittest_mock_sleep():
    from unittest import mock

    return mock.patch.object(helper.time, "sleep", lambda s: None)
