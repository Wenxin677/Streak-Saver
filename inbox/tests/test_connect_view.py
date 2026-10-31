import json
import logging
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from core import crypto
from inbox import checks
from inbox.adapters import TikTokError
from inbox.adapters.base import Connector
from inbox.adapters.fake import FakeConnector
from inbox.models import TikTokAccount
from inbox.tests.helpers import PASSWORD, chat, make_account
from inbox.tests.test_services import KEY, SESSION

SECRET = "SECRETSESSIONVALUE0123456789abcd"  # fake, 32 chars


def login(client, name):
    assert client.login(username=name, password=PASSWORD)


@override_settings(FIELD_ENCRYPTION_KEY=KEY)
class PasteConnectTests(TestCase):
    def setUp(self):
        self.account = make_account("cy", connected=False)
        self.url = reverse("inbox:connection")
        patcher = mock.patch.object(checks, "launcher", lambda account_id: None)
        patcher.start()
        self.addCleanup(patcher.stop)
        login(self.client, "cy")

    def stored(self):
        self.account.refresh_from_db()
        return self.account.session

    def test_login_required_and_post_only_actions(self):
        self.client.logout()
        for name in ("inbox:connection", "inbox:test_status"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
        response = self.client.post(reverse("inbox:test"))
        self.assertEqual(response.status_code, 302)
        login(self.client, "cy")
        self.assertEqual(self.client.get(reverse("inbox:test")).status_code, 405)

    def test_paste_connects_and_stores_it_encrypted(self):
        response = self.client.post(self.url, {"cookie": SECRET}, follow=True)
        self.assertContains(response, "TikTok connected")
        stored = self.stored()
        self.assertNotIn(SECRET, stored)
        state = json.loads(crypto.decrypt(stored))
        cookie = state["cookies"][0]
        self.assertEqual((cookie["name"], cookie["value"]), ("sessionid", SECRET))
        self.assertIsNotNone(self.account.connected_at)

    def test_the_pasted_value_never_comes_back_in_any_response(self):
        bodies = [
            self.client.post(self.url, {"cookie": SECRET + " bad value"}).content,
            self.client.post(self.url, {"cookie": SECRET}, follow=True).content,
            self.client.get(self.url).content,
            self.client.post(reverse("inbox:test"), follow=True).content,
        ]
        for body in bodies:
            self.assertNotIn(SECRET, body.decode())
        # Only the last four characters may be shown, as a hint.
        self.assertIn("ending …abcd", bodies[2].decode())

    def test_a_bad_paste_leaves_the_box_empty_and_stores_nothing(self):
        response = self.client.post(self.url, {"cookie": "nope " + SECRET})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No valid sessionid")
        self.assertNotContains(response, "nope")
        box = response.content.decode().split('name="cookie"')[1].split(">")[0]
        self.assertNotIn("value=", box)
        self.assertEqual(self.stored(), "")

    def test_nothing_is_logged(self):
        with self.assertLogs(level=logging.DEBUG) as logs:
            logging.getLogger("probe").debug("start")  # assertLogs needs one record
            self.client.post(self.url, {"cookie": SECRET})
            self.client.post(self.url, {"cookie": SECRET + " bad"})
        self.assertNotIn(SECRET, "\n".join(logs.output))

    def test_the_box_is_a_password_input_that_does_not_autofill(self):
        body = self.client.get(self.url).content.decode()
        self.assertIn('type="password"', body)
        self.assertIn('autocomplete="off"', body)
        self.assertIn('spellcheck="false"', body)

    def test_the_page_is_not_cached(self):
        self.assertIn("no-store", self.client.get(self.url)["Cache-Control"])

    def test_without_an_encryption_key_nothing_is_saved(self):
        with override_settings(FIELD_ENCRYPTION_KEY=""):
            response = self.client.post(self.url, {"cookie": SECRET}, follow=True)
        self.assertContains(response, "set up")
        self.assertEqual(self.stored(), "")

    def test_pasting_json_works_and_a_header_works(self):
        raw = json.dumps(
            {"cookies": [{"name": "sessionid", "domain": ".tiktok.com", "value": "s"}]}
        )
        self.assertContains(
            self.client.post(self.url, {"cookie": raw}, follow=True), "TikTok connected"
        )
        self.client.post(reverse("inbox:disconnect"))
        header = f"Cookie: sessionid={SECRET}; foo=bar"
        self.assertContains(
            self.client.post(self.url, {"cookie": header}, follow=True),
            "TikTok connected",
        )

    def test_the_old_file_upload_still_works(self):
        bad = SimpleUploadedFile("s.json", b"nope")
        self.assertContains(self.client.post(self.url, {"session": bad}), "isn")
        good = SimpleUploadedFile("s.json", json.dumps(SESSION).encode())
        response = self.client.post(self.url, {"session": good}, follow=True)
        self.assertContains(response, "TikTok connected")
        self.assertTrue(self.stored())

    def test_another_user_cannot_touch_your_account(self):
        other = make_account("dee", connected=True)
        other.session = "other-session"
        other.save()
        self.client.post(self.url, {"cookie": SECRET})
        self.client.post(reverse("inbox:disconnect"))
        self.client.post(reverse("inbox:test"))
        other.refresh_from_db()
        self.assertEqual(other.session, "other-session")
        self.assertEqual(TikTokAccount.objects.count(), 2)

    def test_replace_overwrites_the_session(self):
        self.client.post(self.url, {"cookie": SECRET})
        first = self.stored()
        self.client.post(self.url, {"cookie": SECRET[:-4] + "wxyz"})
        self.assertNotEqual(self.stored(), first)
        self.assertIn("ending …wxyz", self.client.get(self.url).content.decode())


class TestConnectionTests(TestCase):
    def setUp(self):
        self.account = make_account("cy")
        self.url = reverse("inbox:connection")
        self.launched = []
        patcher = mock.patch.object(checks, "launcher", self.launched.append)
        patcher.start()
        self.addCleanup(patcher.stop)
        cache.clear()
        login(self.client, "cy")

    def run_job(self, connector):
        checks.execute(self.launched.pop(), connector)

    def test_success_shows_counts(self):
        self.client.post(reverse("inbox:test"))
        self.assertEqual(len(self.launched), 1)
        body = self.client.get(reverse("inbox:test_status")).content.decode()
        self.assertIn("Checking", body)
        self.assertIn("hx-trigger", body)
        self.run_job(FakeConnector([chat("@mia", 5), chat("@sam"), chat("@leo", 2)]))
        body = self.client.get(reverse("inbox:test_status")).content.decode()
        self.assertIn("Connected: found 3 chats, 2 with a streak.", body)
        self.assertNotIn("hx-trigger", body)

    def test_pressing_twice_starts_one_job(self):
        self.client.post(reverse("inbox:test"))
        self.client.post(reverse("inbox:test"), HTTP_HX_REQUEST="true")
        self.assertEqual(len(self.launched), 1)

    def test_signed_out_shows_the_message_and_needs_reconnect(self):
        class SignedOut(Connector):
            def inbox(self):
                raise TikTokError("TikTok signed you out. Connect your account again.")

        self.client.post(reverse("inbox:test"))
        self.run_job(SignedOut())
        body = self.client.get(self.url).content.decode()
        self.assertIn("TikTok signed you out. Connect your account again.", body)
        self.assertIn("Needs reconnect", body)
        self.assertNotIn("Traceback", body)

    def test_other_failures_are_not_needs_reconnect(self):
        class Down(Connector):
            def inbox(self):
                raise TikTokError("The TikTok inbox didn't load.")

        self.client.post(reverse("inbox:test"))
        self.run_job(Down())
        body = self.client.get(self.url).content.decode()
        self.assertIn("didn", body)
        self.assertNotIn("Needs reconnect", body)

    def test_a_running_send_blocks_the_check(self):
        # A send holds the same per-account lock while it checks.
        cache.add(f"inbox-check:{self.account.pk}", True, 60)
        self.client.post(reverse("inbox:test"))
        self.run_job(FakeConnector([]))
        body = self.client.get(self.url).content.decode()
        self.assertIn("already running", body)
        self.assertFalse(checks.is_running(self.account))

    def test_htmx_press_returns_the_card(self):
        response = self.client.post(reverse("inbox:test"), HTTP_HX_REQUEST="true")
        self.assertContains(response, 'id="tiktok-card"')
        self.assertContains(response, "Checking")

    def test_not_connected_cannot_test(self):
        make_account("zed", connected=False)
        login(self.client, "zed")
        self.client.post(reverse("inbox:test"))
        self.assertEqual(self.launched, [])

    def test_the_page_shows_the_connected_state(self):
        body = self.client.get(self.url).content.decode()
        for text in ("Connected", "Test connection", "Replace", "Disconnect"):
            self.assertIn(text, body)
        make_account("zed", connected=False)
        login(self.client, "zed")
        body = self.client.get(self.url).content.decode()
        self.assertIn("Connect TikTok", body)
        self.assertNotIn("Test connection", body)
