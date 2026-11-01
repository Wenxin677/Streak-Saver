"""The time zone is set with the send settings, and days count in it."""

from datetime import date, datetime
from datetime import timezone as dt_timezone

from django.test import TestCase, override_settings
from django.urls import reverse

from inbox import services as inbox_services
from inbox.adapters.fake import FakeConnector
from inbox.tests.helpers import PASSWORD, chat, make_account
from streaks import services
from streaks.models import Schedule, Send

PHNOM_PENH = "Asia/Phnom_Penh"


def utc(day, hour, minute=0):
    return datetime(2026, 10, day, hour, minute, tzinfo=dt_timezone.utc)


class SendTimezoneTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.client.login(username="ana", password=PASSWORD)

    def save_settings(self, **extra):
        data = {"kind": "emoji", "text": "❤", "emoji_fallback": "on", **extra}
        return self.client.post(reverse("streaks:send_settings"), data)

    def schedule(self):
        return Schedule.objects.get(account=self.account)

    def test_home_shows_the_time_zone_select(self):
        body = self.client.get(reverse("home")).content.decode()
        self.assertIn("Your time zone", body)
        self.assertIn("data-detect-timezone", body)

    def test_send_settings_save_the_time_zone(self):
        response = self.save_settings(timezone=PHNOM_PENH)
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(self.schedule().timezone, PHNOM_PENH)

    def test_unknown_time_zone_is_refused(self):
        self.save_settings(timezone=PHNOM_PENH)
        self.save_settings(timezone="Mars/Olympus", text="\U0001f525")
        schedule = self.schedule()
        self.assertEqual(schedule.timezone, PHNOM_PENH)
        self.assertEqual(schedule.text, "❤")

    def test_local_now_uses_the_owner_zone(self):
        schedule = Schedule(account=self.account, timezone=PHNOM_PENH)
        late = services.local_now(schedule, utc(31, 23, 30))
        noon = services.local_now(schedule, utc(31, 12))
        self.assertEqual(late.date(), date(2026, 11, 1))
        self.assertEqual(noon.date(), date(2026, 10, 31))

    def test_chat_is_pending_again_next_local_morning(self):
        inbox_services.check(self.account, FakeConnector([chat("@mia", 9)]))
        schedule = Schedule.objects.create(account=self.account, timezone=PHNOM_PENH)
        mia = self.account.conversations.get(handle="@mia")
        mia.keep_alive = True
        mia.seen_at = utc(31, 13)
        mia.save()
        first = services.local_now(schedule, utc(31, 13)).date()
        Send.objects.create(
            conversation=mia, day=first, status=Send.Status.SENT, streak_days=9
        )
        self.assertEqual(services.pending(self.account, first, utc(31, 13)), [])
        next_day = services.local_now(schedule, utc(31, 23, 30)).date()
        self.assertNotEqual(first, next_day)
        mia.seen_at = utc(31, 23, 25)  # a fresh check, as before a real send
        mia.save()
        self.assertEqual(
            services.pending(self.account, next_day, utc(31, 23, 30)), [mia]
        )

    @override_settings(SCHEDULE_ENABLED=True)
    def test_schedule_form_still_saves(self):
        response = self.client.post(
            reverse("streaks:schedule"),
            {
                "enabled": "on",
                "send_time": "20:30",
                "timezone": PHNOM_PENH,
                "kind": "sticker",
                "text": "\U0001f525",
                "emoji_fallback": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        schedule = self.schedule()
        self.assertEqual(schedule.timezone, PHNOM_PENH)
        self.assertTrue(schedule.enabled)
