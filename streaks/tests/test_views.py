from django.test import TestCase, override_settings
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
        for name in ("home", "streaks:schedule"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)

    def test_home_lists_only_streak_chats(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.client.get(reverse("home"))
        body = response.content.decode()
        names = [row["chat"].name for row in response.context["rows"]]
        self.assertIn("Mia", body)
        self.assertIn("Mia", names)
        self.assertNotIn("Sam", names)

    # Intentional change: saving needs SCHEDULE_ENABLED, off by default now.
    @override_settings(SCHEDULE_ENABLED=True)
    def test_save_schedule(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.client.post(
            reverse("streaks:schedule"),
            {
                "enabled": "on",
                "send_time": "20:30",
                "timezone": "Asia/Phnom_Penh",
                "kind": "sticker",
                "text": "\U0001f525",
                "emoji_fallback": "on",
            },
        )
        self.assertRedirects(response, reverse("streaks:schedule"))
        schedule = Schedule.objects.get(account=self.account)
        self.assertTrue(schedule.enabled)
        self.assertEqual(schedule.send_time.strftime("%H:%M"), "20:30")
        self.assertEqual(schedule.timezone, "Asia/Phnom_Penh")

    @override_settings(SCHEDULE_ENABLED=True)
    def test_bad_time_zone_is_refused(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.client.post(
            reverse("streaks:schedule"),
            {
                "send_time": "20:30",
                "timezone": "Mars/Base",
                "kind": "sticker",
                "text": "x",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Schedule.objects.filter(timezone="Mars/Base").exists())
