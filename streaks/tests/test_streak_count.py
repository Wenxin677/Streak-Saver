"""A good send raises the chat's streak by one, once per day."""

from datetime import date, timedelta
from unittest import mock

from django.test import TestCase

from inbox import services as inbox_services
from inbox.tests.helpers import make_account
from streaks import services
from streaks.models import Send


def setup_chats(account):
    inbox_services.import_chats(
        account,
        [{"handle": h, "name": h, "preview": "hi"} for h in ("@a", "@b", "@c")],
    )
    for handle, days in (("@a", 5), ("@b", 9999)):
        chat = account.conversations.get(handle=handle)
        chat.streak_days = days
        chat.streak_manual = True
        chat.save()


class StreakCountTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)
        setup_chats(self.account)
        self.day = date(2026, 11, 4)

    def days(self, handle):
        return self.account.conversations.get(handle=handle).streak_days

    def test_a_sent_chat_goes_up_by_one(self):
        services.record_laptop_sends(self.account, self.day, ["@a"], [], [])
        self.assertEqual(self.days("@a"), 6)

    def test_an_emoji_send_counts_too(self):
        services.record_laptop_sends(self.account, self.day, [], ["@a"], [])
        self.assertEqual(self.days("@a"), 6)

    def test_a_failed_send_does_not_count(self):
        services.record_laptop_sends(self.account, self.day, [], [], ["@a"])
        self.assertEqual(self.days("@a"), 5)

    def test_sending_again_the_same_day_does_not_count_twice(self):
        services.record_laptop_sends(self.account, self.day, ["@a"], [], [])
        services.record_laptop_sends(self.account, self.day, ["@a"], [], [])
        services.record_laptop_sends(self.account, self.day, [], ["@a"], [])
        self.assertEqual(self.days("@a"), 6)

    def test_duplicate_reports_count_one_step(self):
        services.record_laptop_sends(self.account, self.day, ["@a", "@a"], [], [])
        services.record_laptop_sends(self.account, self.day, ["@a"], [], [])
        sends = Send.objects.filter(conversation__handle="@a", day=self.day)
        self.assertEqual(sends.exclude(status=Send.Status.FAILED).count(), 2)
        self.assertEqual(self.days("@a"), 6)

    def test_a_failure_midway_leaves_nothing_partial(self):
        real = Send.objects.create
        calls = []

        def flaky(**kwargs):
            calls.append(kwargs)
            if len(calls) == 2:
                raise RuntimeError("boom")
            return real(**kwargs)

        with mock.patch.object(Send.objects, "create", side_effect=flaky):
            with self.assertRaises(RuntimeError):
                services.record_laptop_sends(
                    self.account, self.day, ["@a", "@c"], [], []
                )
        self.assertEqual(Send.objects.count(), 0)
        self.assertEqual(self.days("@a"), 5)

    def test_a_failure_then_a_success_counts_once(self):
        services.record_laptop_sends(self.account, self.day, [], [], ["@a"])
        services.record_laptop_sends(self.account, self.day, ["@a"], [], [])
        self.assertEqual(self.days("@a"), 6)

    def test_the_next_day_counts_again(self):
        services.record_laptop_sends(self.account, self.day, ["@a"], [], [])
        services.record_laptop_sends(
            self.account, self.day + timedelta(days=1), ["@a"], [], []
        )
        self.assertEqual(self.days("@a"), 7)

    def test_a_chat_without_a_streak_does_not_start_one(self):
        services.record_laptop_sends(self.account, self.day, ["@c"], [], [])
        self.assertEqual(self.days("@c"), 0)

    def test_the_count_stops_at_the_top_number(self):
        services.record_laptop_sends(self.account, self.day, ["@b"], [], [])
        self.assertEqual(self.days("@b"), 9999)

    def test_the_log_keeps_the_count_the_chat_had_when_sent(self):
        services.record_laptop_sends(self.account, self.day, ["@a"], [], [])
        self.assertEqual(
            self.account.conversations.get(handle="@a").sends.get().streak_days, 5
        )

    def test_a_waiting_chat_is_cleared_and_counted(self):
        chat = self.account.conversations.get(handle="@a")
        chat.awaiting_reply = True
        chat.save()
        services.record_laptop_sends(self.account, self.day, ["@a"], [], [])
        chat.refresh_from_db()
        self.assertEqual((chat.streak_days, chat.awaiting_reply), (6, False))

    def test_a_later_read_of_tiktok_keeps_the_new_count(self):
        services.record_laptop_sends(self.account, self.day, ["@a"], [], [])
        inbox_services.import_chats(
            self.account, [{"handle": "@a", "name": "@a", "preview": "x"}]
        )
        self.assertEqual(self.days("@a"), 6)
