from django.test import TestCase
from django.urls import reverse

from inbox import services as inbox_services
from inbox.adapters.fake import FakeConnector
from inbox.tests.helpers import PASSWORD, chat, make_account
from streaks.models import Schedule


class StreakViewTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        inbox_services.check(
            self.account, FakeConnector([chat("@mia", 9), chat("@sam")])
        )

    def test_login_required(self):
        for name in ("home", "inbox:connection"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)

    def test_dashboard_counts_only_streak_chats(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["total"], 1)
        self.assertEqual(response.context["replied"], 0)
        self.assertEqual(response.context["waiting"], 1)
        self.assertEqual(response.context["other_chats"], 1)
        self.assertEqual([c.name for c in response.context["top_chats"]], ["Mia"])

    def test_dashboard_has_no_configuration_or_auto_reply(self):
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("home")).content.decode()
        self.assertNotIn("What to send", body)
        self.assertNotIn("Auto-reply", body)
        self.assertNotIn("Sends this week", body)
        self.assertIn("Top streaks", body)
        self.assertIn('id="send-panel"', body)

    def test_the_default_message_is_the_fire_emoji(self):
        self.client.login(username="ana", password=PASSWORD)
        self.client.get(reverse("home"))
        schedule = Schedule.objects.get(account=self.account)
        self.assertEqual((schedule.kind, schedule.text), ("emoji", "\U0001f525"))
