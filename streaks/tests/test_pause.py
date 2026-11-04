"""Pause a chat: the toggle, the daily list, and a later read of the chats."""

from django.test import TestCase
from django.urls import reverse

from inbox.models import Conversation
from inbox.tests.helpers import PASSWORD, chat, make_account, seed
from streaks import services
from streaks.models import Schedule


class PauseTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.chats = [chat("@mia", 5), chat("@leo", 2)]
        seed(self.account, self.chats)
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

    def test_the_flag_survives_reading_the_chats_again(self):
        self.client.post(self.url)
        seed(self.account, self.chats)
        self.assertTrue(self.paused())

    def test_the_streaks_row_says_paused(self):
        self.assertContains(self.client.get(reverse("inbox:inbox")), "Not sent today")
        self.client.post(self.url)
        body = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertIn("Paused", body)

    def test_the_streaks_row_has_no_pause_button(self):
        body = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertNotIn(self.url, body)
