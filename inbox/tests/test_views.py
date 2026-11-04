import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from inbox import services
from inbox.adapters.fake import FakeConnector
from inbox.tests.helpers import PASSWORD, chat, make_account
from inbox.tests.test_services import KEY, SESSION


class InboxViewTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        services.check(self.account, FakeConnector([chat("@mia", 5), chat("@sam")]))

    def test_login_required(self):
        for name in ("inbox:inbox", "inbox:connection"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertIn("/login/", response["Location"])

    def test_shows_own_chats_and_streaks(self):
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertIn("Mia", body)
        self.assertNotIn("Sam", body)
        other = self.client.get(reverse("inbox:inbox") + "?tab=other").content.decode()
        self.assertIn("Sam", other)
        self.assertNotIn("Mia", other)

    def test_the_all_tab_lists_every_chat_with_a_send_now_button(self):
        self.client.login(username="ana", password=PASSWORD)
        url = reverse("inbox:inbox") + "?tab=all"
        body = self.client.get(url).content.decode()
        self.assertIn("Mia", body)
        self.assertIn("Sam", body)
        # One Send now button for the page, not one per chat.
        self.assertEqual(body.count("data-send-all"), 1)
        self.assertNotIn("data-send-chat", body)

    def test_an_unknown_tab_shows_the_streaks(self):
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:inbox") + "?tab=zzz").content.decode()
        self.assertIn("Mia", body)
        self.assertNotIn("Sam", body)

    def test_send_now_lists_only_the_chats_not_sent_to_today(self):
        from streaks import services as streak_services
        from streaks.models import Send

        account = self.account
        schedule = streak_services.schedule_for(account)
        today = streak_services.local_now(schedule).date()
        mia = account.conversations.get(handle="@mia")
        self.client.login(username="ana", password=PASSWORD)
        url = reverse("inbox:inbox")
        self.assertEqual(self.client.get(url).context["send_handles"], ["@mia"])
        Send.objects.create(
            conversation=mia, day=today, status=Send.Status.SENT, streak_days=5
        )
        self.assertEqual(self.client.get(url).context["send_handles"], [])

    def test_another_users_chats_are_never_shown(self):
        make_account("bob")
        self.client.login(username="bob", password=PASSWORD)
        body = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertNotIn("Mia", body)

    @override_settings(FIELD_ENCRYPTION_KEY=KEY)
    def test_upload_connects_and_wrong_file_is_refused(self):
        make_account("cy", connected=False)
        self.client.login(username="cy", password=PASSWORD)
        url = reverse("inbox:connection")
        bad = SimpleUploadedFile("s.json", b"nope")
        self.assertContains(
            self.client.post(url, {"session": bad}, follow=True), "isn", status_code=200
        )
        good = SimpleUploadedFile("s.json", json.dumps(SESSION).encode())
        response = self.client.post(url, {"session": good}, follow=True)
        self.assertContains(response, "TikTok connected")

    def test_disconnect_needs_post(self):
        self.client.login(username="ana", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("inbox:disconnect")).status_code, 405)
        self.client.post(reverse("inbox:disconnect"))
        self.account.refresh_from_db()
        self.assertFalse(self.account.is_connected)


class ProfileCardTests(TestCase):
    def test_login_required(self):
        self.assertEqual(self.client.get(reverse("inbox:profile")).status_code, 302)

    def test_shows_only_own_numbers(self):
        account = make_account("ana")
        services.check(account, FakeConnector([chat("@mia", 5), chat("@sam")]))
        make_account("bob")
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:profile")).content.decode()
        self.assertIn("<dd>1</dd>", body)  # streaks
        self.assertIn("<dd>2</dd>", body)  # chats
        self.client.logout()
        self.client.login(username="bob", password=PASSWORD)
        body = self.client.get(reverse("inbox:profile")).content.decode()
        self.assertNotIn("<dd>2</dd>", body)

    def test_other_pages_do_not_run_the_profile_queries(self):
        make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        with CaptureQueriesContext(connection) as q:
            self.client.get(reverse("inbox:connection"))
        self.assertFalse(any("MAX(" in x["sql"] for x in q.captured_queries))
