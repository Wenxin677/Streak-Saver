import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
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
