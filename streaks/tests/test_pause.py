"""Pause a chat: the toggle, the daily list, Send now, and the check."""

from unittest import mock

from django.test import TestCase
from django.urls import reverse

from inbox import services as inbox_services
from inbox.adapters.fake import FakeConnector
from inbox.models import Conversation
from inbox.tests.helpers import PASSWORD, chat, make_account
from streaks import runs, services
from streaks.models import Schedule


class PauseTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.fake = FakeConnector([chat("@mia", 5), chat("@leo", 2)])
        inbox_services.check(self.account, connector=self.fake)
        self.account.conversations.update(keep_alive=True)
        self.mia = Conversation.objects.get(handle="@mia")
        self.url = reverse("streaks:toggle_pause", args=[self.mia.pk])
        self.client.login(username="ana", password=PASSWORD)

    def paused(self):
        self.mia.refresh_from_db()
        return self.mia.send_paused

    def test_toggle_pauses_and_resumes(self):
        self.assertRedirects(self.client.post(self.url), reverse("home"))
        self.assertTrue(self.paused())
        self.client.post(self.url)
        self.assertFalse(self.paused())

    def test_a_paused_chat_is_not_pending(self):
        day = services.local_now(Schedule(timezone="UTC")).date()
        self.client.post(self.url)
        handles = [c.handle for c in services.pending(self.account, day)]
        self.assertEqual(handles, ["@leo"])

    def test_send_now_skips_a_paused_chat(self):
        self.client.post(self.url)

        def launch_now(run_id):
            runs.execute(run_id, connector=self.fake, pause=lambda: None)

        with mock.patch.object(runs, "launcher", launch_now):
            self.client.post(reverse("streaks:send_now"))
        self.assertEqual([s[0] for s in self.fake.sent], ["@leo"])

    def test_another_users_chat_is_a_404(self):
        make_account("bob")
        self.client.logout()
        self.client.login(username="bob", password=PASSWORD)
        self.assertEqual(self.client.post(self.url).status_code, 404)
        self.assertFalse(self.paused())

    def test_get_is_refused_and_login_is_required(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(self.url).status_code, 302)
        self.assertFalse(self.paused())

    def test_the_flag_survives_a_check(self):
        self.client.post(self.url)
        inbox_services.check(self.account, connector=self.fake)
        self.assertTrue(self.paused())

    def test_the_streaks_row_says_paused(self):
        self.assertContains(self.client.get(reverse("inbox:inbox")), "Not sent today")
        self.client.post(self.url)
        body = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertIn("Paused", body)
        self.assertIn("Resume", body)
