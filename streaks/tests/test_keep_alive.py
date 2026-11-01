"""Keep alive: the owner ticks the chats that get the daily message."""

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inbox import services as inbox_services
from inbox.adapters.fake import FakeConnector
from inbox.models import Conversation
from inbox.tests.helpers import PASSWORD, chat, make_account
from streaks import services
from streaks.models import Schedule


class KeepAliveTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.fake = FakeConnector([chat("@mia", 5), chat("@sam")])
        inbox_services.check(self.account, connector=self.fake)
        self.mia = Conversation.objects.get(handle="@mia")
        self.sam = Conversation.objects.get(handle="@sam")
        self.client.login(username="ana", password=PASSWORD)

    def day(self):
        return services.local_now(Schedule(timezone="UTC")).date()

    def kept(self, chat_):
        chat_.refresh_from_db()
        return chat_.keep_alive

    def test_nothing_is_ticked_at_first_so_nothing_is_pending(self):
        # Even a chat with a streak is not sent to until the owner ticks it.
        self.assertFalse(self.kept(self.mia))
        self.assertEqual(services.pending(self.account, self.day()), [])

    def test_toggle_ticks_and_unticks(self):
        url = reverse("streaks:toggle_keep", args=[self.sam.pk])
        self.assertRedirects(self.client.post(url), reverse("inbox:inbox"))
        self.assertTrue(self.kept(self.sam))
        self.assertEqual(
            [c.handle for c in services.pending(self.account, self.day())], ["@sam"]
        )
        self.client.post(url)
        self.assertFalse(self.kept(self.sam))

    def test_a_chat_without_a_streak_can_be_kept_and_is_sent_to(self):
        self.client.post(reverse("streaks:toggle_keep", args=[self.sam.pk]))
        handles = [c.handle for c in services.pending(self.account, self.day())]
        self.assertNotIn("@mia", handles)
        self.assertIn("@sam", handles)

    def test_the_flag_survives_a_check(self):
        self.client.post(reverse("streaks:toggle_keep", args=[self.sam.pk]))
        inbox_services.check(self.account, connector=self.fake)
        self.assertTrue(self.kept(self.sam))

    def test_a_paused_kept_chat_is_not_pending(self):
        self.client.post(reverse("streaks:toggle_keep", args=[self.sam.pk]))
        self.client.post(reverse("streaks:toggle_pause", args=[self.sam.pk]))
        self.assertEqual(services.pending(self.account, self.day()), [])

    def test_stale_check_means_not_pending(self):
        self.client.post(reverse("streaks:toggle_keep", args=[self.sam.pk]))
        later = timezone.now() + services.FRESH * 2
        self.assertEqual(services.pending(self.account, self.day(), later), [])

    def test_another_users_chat_is_a_404(self):
        make_account("bob")
        self.client.logout()
        self.client.login(username="bob", password=PASSWORD)
        url = reverse("streaks:toggle_keep", args=[self.sam.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertFalse(self.kept(self.sam))

    def test_get_is_refused_and_login_is_required(self):
        url = reverse("streaks:toggle_keep", args=[self.sam.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(self.kept(self.sam))

    def test_the_page_splits_kept_and_other_chats(self):
        self.client.post(reverse("streaks:toggle_keep", args=[self.sam.pk]))
        kept = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertIn("Sam", kept)
        self.assertNotIn("Mia", kept)
        other = self.client.get(reverse("inbox:inbox") + "?tab=other").content.decode()
        self.assertIn("Mia", other)
        self.assertIn("Keep alive", other)
